#!/usr/bin/env python3
"""/publish-demo: get a demo into the SG SE Solution Hub with one review and one click.

GitHub Copilot does the judgement (reading the demo, drafting the fields); the SE confirms once;
this script does every mechanical step, then opens the hub's submission form already filled in.
The SE checks the form and clicks Submit; the hub's automatic check and a panel member do the rest.

Where the code is             What submit does
  an org repository             links it as it is; makes the backup owner (and maintainers team) admins; adds topics
  a public personal repository  links it as it is
  a private personal repository pushes a one-off SNAPSHOT (current files, no history) to a new internal org
  or only on this laptop        repository <prefix>-<pod>-<name>; the SE's own repository is not touched
  a public personal repository  the same SNAPSHOT, so the files stay in the org if the SE leaves
  WITH decks or videos
  no code (a deck or video)     the same SNAPSHOT, holding just the files and a generated README

Decks and videos: files the SE names (media = [...] in the values file, or --media) and decks/videos found in
the folder are stored with the demo when they fit the limits in SUBMISSION-RULES.md (decks 20 MB, videos 50 MB,
3 files and 100 MB in total). Files the SE names go to hub-files/ under fixed names (deck.pptx, video.mp4), so
the hub's links keep working when they are replaced. hub-files/README.md tells everyone to replace them when the
demo changes in a major way; the hub's monthly check reminds the owner when they are getting old.

Install once (Copilot personal skills folder):  %USERPROFILE%\\.copilot\\skills\\publish-demo\\
Commands (run from the demo's folder; py on Windows, python3 elsewhere):
  py <skill>/publish.py setup  --alias <alias> --backup <alias> [--pod FSI] [--hub owner/repo] [--org org]
  py <skill>/publish.py plan   [folder or GitHub URL] [--media <deck or video file>]...
  py <skill>/publish.py submit [folder or GitHub URL] [--media <file>]... [--ack-warnings] [--snapshot] [--no-open]
  py <skill>/publish.py submit [folder] --update      (push newer files, decks and videos to the org copy made earlier)
  py <skill>/publish.py update (refresh this skill and the rules from the hub)
  py <skill>/publish.py audit  (maintainers: check every catalogue repository still opens and has 2+ admins)
Needs Python 3.11+, Git and the GitHub CLI (gh) signed in. Exit code 0 = done, 1 = stopped (reason printed).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import hashlib
import html
import tomllib
import urllib.parse
import webbrowser
import zipfile
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hubrules as hr  # noqa: E402  (same folder: the exact checks the hub runs)

CONFIG = Path(os.environ.get("SG_SE_HUB_CONFIG", Path.home() / ".sg-se-hub.toml"))
SUBMISSION_FILE = ".sg-se-hub-submission.toml"
SKILL_FILES = ["SKILL.md", "publish.py", "hubrules.py"]
DEFAULT_HUB = "DanLarceny/CentralRepo"   # only used before the rules file is cached; mcaps hub later
MB = 1024 * 1024
URL_LIMIT = 8000
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "bin", "obj", "__pycache__", "dist", "build",
             ".vs", ".idea", ".pytest_cache", ".mypy_cache", ".next", ".terraform"}
SKIP_FILES = {".DS_Store", "Thumbs.db", SUBMISSION_FILE}
DECK_EXT = {".pptx", ".ppt", ".potx", ".key", ".pdf"}
VIDEO_EXT = {".mp4", ".mov", ".avi", ".mkv", ".wmv", ".webm", ".m4v"}
MEDIA_EXT = DECK_EXT | VIDEO_EXT
HUB_FILES = "hub-files"                       # where decks and videos the SE names are stored, under fixed names
MANIFEST = f"{HUB_FILES}/hub-files.json"
README_NAMES = {"readme.md", "readme.txt", "readme"}
BLOCK_NAMES = re.compile(r"(^|\.)env$|\.(pem|pfx|p12)$", re.I)
SECRET_PATTERNS = [
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("storage account key", re.compile(r"AccountKey=[A-Za-z0-9+/=]{20,}")),
    ("SAS token", re.compile(r"[?&]sig=[A-Za-z0-9%+/=]{20,}")),
    ("API key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("GitHub token", re.compile(r"\b(ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})")),
    ("password", re.compile(r"(?i)\b(password|passwd|pwd|secret|api[_-]?key)\b\s*[:=]\s*[\"']?([^\s\"',;]{6,})")),
]
PLACEHOLDER = re.compile(r"(?i)^(<.*>|\$\{.*\}|\{\{.*\}\}|x{3,}|\*{3,}|your|changeme|placeholder|example|redacted|todo|none|null|os\.|process\.env|env\[|getenv)")
FRIENDLY_DOMAINS = {"microsoft.com", "contoso.com", "fabrikam.com", "example.com", "example.org",
                    "northwindtraders.com", "adventure-works.com", "woodgrovebank.com", "users.noreply.github.com"}
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
DATA_EXT = {".csv", ".xlsx", ".xls", ".parquet", ".db", ".sqlite", ".bak"}
_TEMP: list[str] = []


def say(msg: str = "") -> None:
    print(msg, flush=True)


def stop(msg: str) -> None:
    say(f"STOPPED: {msg}")
    for t in _TEMP:
        shutil.rmtree(t, ignore_errors=True)
    sys.exit(1)


def literal(value: str) -> str:
    """TOML literal string (single quotes) so Windows paths keep their backslashes."""
    if "'" in value:
        return json.dumps(value)
    return f"'{value}'"


# ---------- personal settings and the hub's rules ----------
def load_config() -> dict:
    if not CONFIG.exists():
        return {}
    with CONFIG.open("rb") as fh:
        return tomllib.load(fh)


def cmd_setup(a) -> None:
    cfg = load_config()
    for key, val in (("alias", a.alias), ("backup_alias", a.backup), ("default_pod", a.pod),
                     ("hub_repo", a.hub), ("snapshot_org", a.org)):
        if val:
            cfg[key] = val
    if not cfg.get("alias") or not cfg.get("backup_alias"):
        stop("setup needs --alias <your alias> and --backup <a colleague's alias>")
    cfg["github_handle"] = a.handle or cfg.get("github_handle") or f"{cfg['alias']}_microsoft"
    cfg["backup_github_handle"] = a.backup_handle or cfg.get("backup_github_handle") or f"{cfg['backup_alias']}_microsoft"
    if cfg["github_handle"].lower() == cfg["backup_github_handle"].lower():
        stop("your backup must be someone else")
    lines = ["# Your defaults for /publish-demo (SG SE Solution Hub). Personal: not shared with anyone."]
    lines += [f"{k} = {literal(str(v))}" for k, v in cfg.items()]
    CONFIG.write_text("\n".join(lines) + "\n", encoding="utf-8")
    say(f"Saved your defaults in {CONFIG}:")
    say(f"  owner {cfg['alias']} (GitHub {cfg['github_handle']}), backup {cfg['backup_alias']} "
        f"(GitHub {cfg['backup_github_handle']})" + (f", usual pod {cfg['default_pod']}" if cfg.get("default_pod") else ""))
    if cfg.get("hub_repo") or cfg.get("snapshot_org"):
        say(f"  test overrides: hub {cfg.get('hub_repo', '(rules default)')}, snapshot org {cfg.get('snapshot_org', '(rules default)')}")


def gh(*args: str, input_text: str | None = None, cwd: Path | None = None) -> tuple[int, str, str]:
    r = subprocess.run(["gh", *args], capture_output=True, text=True, input=input_text, cwd=cwd)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def gh_json(path: str):
    code, out, _ = gh("api", path)
    if code != 0:
        return None
    try:
        return json.loads(out) if out else {}
    except json.JSONDecodeError:
        return None


def gh_raw(repo: str, path: str) -> str | None:
    code, out, _ = gh("api", f"repos/{repo}/contents/{path}", "-H", "Accept: application/vnd.github.raw")
    return out if code == 0 else None


def need_gh() -> None:
    if not shutil.which("gh"):
        stop("the GitHub CLI is not installed. Install it once (winget install GitHub.cli), "
             "sign in with: gh auth login, then try again.")
    if gh("auth", "status")[0] != 0:
        stop("the GitHub CLI is not signed in. Run: gh auth login (choose GitHub.com), then try again.")


def rules_and_hub(cfg: dict, refresh: bool = True) -> tuple[dict, str, str, str]:
    """Rules from the hub (refreshing the cached copy), with the SE's test overrides applied."""
    cache = HERE / hr.RULES_FILE
    if not cache.exists():                  # first run after install: fetch it
        text = gh_raw(cfg.get("hub_repo") or DEFAULT_HUB, hr.RULES_FILE)
        if not text:
            stop(f"{hr.RULES_FILE} is not in the skill folder and the hub could not be reached; "
                 "copy it from the hub's root folder into the skill folder")
        cache.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
    rules = hr.load_rules(cache)
    hub = cfg.get("hub_repo") or rules["hub"]["repo"]
    note = "cached copy"
    if refresh:
        text = gh_raw(hub, hr.RULES_FILE)
        if text:
            try:
                rules = hr.parse_rules(text)
                cache.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
                note = f"latest from {hub}"
            except ValueError:
                note = "cached copy (the hub's copy could not be read)"
        else:
            note = f"cached copy ({hub} could not be reached)"
    rules["hub"]["repo"] = hub
    org = cfg.get("snapshot_org") or rules["hub"]["org"]
    return rules, hub, org, note


def hub_catalogue(rules: dict) -> tuple[list, str]:
    text = gh_raw(rules["hub"]["repo"], rules["hub"]["catalogue_path"])
    if text is None:
        return [], "catalogue could not be read (duplicate and project checks happen in the hub instead)"
    try:
        return json.loads(text), ""
    except json.JSONDecodeError:
        return [], "catalogue is not valid JSON"


# ---------- where the demo is ----------
def git(*args: str, cwd: Path, check: bool = True) -> str:
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {(r.stderr or r.stdout).strip()}")
    return r.stdout.strip()


def parse_repo(url: str):
    m = re.match(r"(?:https://github\.com/|git@github\.com:)([^/\s]+)/([^/\s]+?)(?:\.git)?/?$", (url or "").strip())
    return (m.group(1), m.group(2)) if m else None


def remote_of(p: Path) -> str:
    if not (p / ".git").exists():
        return ""
    r = subprocess.run(["git", "-C", str(p), "config", "--get", "remote.origin.url"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def resolve(source: str) -> dict:
    """kind: org, public (personal, public), private (personal, not public), laptop (no GitHub repository)."""
    info = {"source": source, "local": None, "owner": "", "repo": "", "kind": "laptop", "api": None, "scan_dir": None}
    if source.startswith(("https://", "git@")):
        parsed = parse_repo(source)
        if not parsed:
            stop(f"'{source}' is not a GitHub repository link")
        info["owner"], info["repo"] = parsed
    else:
        p = Path(source).resolve()
        if not p.is_dir():
            stop(f"folder not found: {source}")
        info["local"] = info["scan_dir"] = p
        parsed = parse_repo(remote_of(p))
        if parsed:
            info["owner"], info["repo"] = parsed
    if info["owner"]:
        api = gh_json(f"repos/{info['owner']}/{info['repo']}")
        if api is None:
            if not info["local"]:
                stop(f"cannot open github.com/{info['owner']}/{info['repo']} with your work GitHub account. If it is a "
                     "private repository on a personal GitHub.com account, clone it to this laptop with that account "
                     "and run this again on the folder (work accounts cannot read outside the enterprise).")
            info["owner"] = info["repo"] = ""          # remote not reachable: treat the folder as laptop code
            return info
        info["api"] = api
        info["owner"], info["repo"] = api["owner"]["login"], api["name"]
        if api["owner"].get("type") == "Organization":
            info["kind"] = "org"
        else:
            info["kind"] = "public" if api.get("visibility") == "public" else "private"
    if not info["local"]:                                 # link only: take a shallow copy so we can scan it
        tmp = tempfile.mkdtemp(prefix="sg-hub-scan-")
        _TEMP.append(tmp)
        r = subprocess.run(["git", "clone", "-q", "--depth", "1",
                            f"https://github.com/{info['owner']}/{info['repo']}.git", tmp], capture_output=True, text=True)
        if r.returncode != 0:
            stop(f"could not copy {info['owner']}/{info['repo']} to scan it: {(r.stderr or r.stdout).strip()}")
        info["scan_dir"] = Path(tmp)
    return info


# ---------- scan ----------
def is_text(p: Path) -> bool:
    try:
        with p.open("rb") as f:
            return b"\0" not in f.read(4096)
    except OSError:
        return False


def candidate_files(src: Path) -> list[str]:
    """Files that belong to the demo: tracked or new-but-not-ignored when it is a Git repository."""
    if (src / ".git").exists():
        out = git("ls-files", "--cached", "--others", "--exclude-standard", "-z", cwd=src, check=False)
        rels = [r for r in out.split("\0") if r]
    else:
        rels = []
        for dirpath, dirnames, filenames in os.walk(src):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            rels += [(Path(dirpath) / n).relative_to(src).as_posix() for n in filenames]
    keep = []
    for rel in sorted(set(rels)):
        parts = rel.split("/")
        if any(x in SKIP_DIRS for x in parts[:-1]) or parts[-1] in SKIP_FILES:
            continue
        if (src / rel).is_file():
            keep.append(rel)
    return keep


def scan(src: Path, rules: dict) -> dict:
    lim = rules["limits"].get("file_max_mb", 100) * MB
    s = {"files": [], "too_big": [], "media": [], "blocks": [], "warns": [], "bytes": 0, "hints": {}}
    hint_rx = {p: [h.lower() for h in v.get("hints", [])] for p, v in rules["products"].items()}
    for rel in candidate_files(src):
        p = src / rel
        size = p.stat().st_size
        if BLOCK_NAMES.search(p.name):
            s["blocks"].append(f"{rel}: secrets file (.env, .pem or .pfx); remove it or replace it with a sample")
            continue
        if size > lim:
            s["too_big"].append((rel, size))
            continue
        s["files"].append(rel)
        s["bytes"] += size
        if p.suffix.lower() in MEDIA_EXT:
            s["media"].append((rel, size))
            continue
        if p.suffix.lower() in DATA_EXT:
            s["warns"].append(f"{rel}: data file; confirm it holds only made-up sample data")
        if size > 2 * MB or not is_text(p):
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        low = text.lower() + "\n" + rel.lower()
        for prod, hints in hint_rx.items():
            if any(h in low for h in hints):
                s["hints"].setdefault(prod, []).append(rel)
        for n, line in enumerate(text.splitlines(), 1):
            for label, rx in SECRET_PATTERNS:
                m = rx.search(line)
                if m and not (label == "password" and PLACEHOLDER.match(m.group(2).strip("\"'"))):
                    s["blocks"].append(f"{rel} line {n}: looks like a {label}")
            for m in EMAIL.finditer(line):
                dom = m.group(1).lower()
                if not any(dom == d or dom.endswith("." + d) for d in FRIENDLY_DOMAINS):
                    s["warns"].append(f"{rel} line {n}: email address outside Microsoft ({m.group(0)})")
    return s


def contributors_hint(src: Path) -> list[str]:
    if not (src / ".git").exists():
        return []
    out = git("shortlog", "-sne", "HEAD", cwd=src, check=False)
    return [ln.strip() for ln in out.splitlines()[:6]]


# ---------- decks and videos ----------
def media_kind(name: str) -> str:
    ext = Path(name).suffix.lower()
    return "deck" if ext in DECK_EXT else "video" if ext in VIDEO_EXT else ""


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def deck_text(p: Path) -> tuple[list[str], list[str]]:
    """(lines of slide and speaker-note text, notes about the file). Only .pptx/.potx can be read without installs."""
    if p.suffix.lower() not in (".pptx", ".potx"):
        return [], [f"{p.name}: the agent cannot read this file type; the SE checks it by eye"]
    try:
        z = zipfile.ZipFile(p)
    except zipfile.BadZipFile:
        return [], [f"{p.name}: could not be opened as a PowerPoint file"]
    def num(n: str) -> int:
        m = re.search(r"(\d+)\.xml$", n)
        return int(m.group(1)) if m else 0
    lines, notes = [], []
    with z:
        names = z.namelist()
        for part, label in (("ppt/slides/slide", "slide"), ("ppt/notesSlides/notesSlide", "notes")):
            for n in sorted((x for x in names if x.startswith(part) and x.endswith(".xml")), key=num):
                xml = z.read(n).decode("utf-8", errors="ignore")
                text = " ".join(html.unescape(t).strip() for t in re.findall(r"<a:t>([^<]*)</a:t>", xml) if t.strip())
                if text:
                    lines.append(f"{label} {num(n)}: {text}")
        embedded = [x.rsplit("/", 1)[-1] for x in names if x.startswith("ppt/media/") and media_kind(x) == "video"]
        if embedded:
            notes.append(f"{p.name}: has an embedded video ({', '.join(embedded)}); it counts towards the deck's size")
    return lines, notes


def review_media(info: dict, s: dict, extra: list[str], rules: dict, store: bool) -> dict:
    """Decide which decks and videos the hub stores with the demo, and check them.
    store=True: everything found goes into the hub's copy (snapshot). store=False (org repository linked as it is):
    files already in the repository are only linked; files the SE names are copied into hub-files/ in the folder."""
    lim = rules["limits"]
    caps = {"deck": lim.get("deck_max_mb", 20) * MB, "video": lim.get("video_max_mb", 50) * MB}
    r = {"stored": [], "linked": [], "too_big": [], "errors": [], "blocks": [], "warns": [], "text": {}, "notes": []}
    seen: dict[str, dict] = {}
    counter = {"deck": 0, "video": 0}
    for raw in extra:                                         # files the SE named: fixed names in hub-files/
        src = Path(raw).expanduser()
        if not src.is_file():
            r["errors"].append(f"deck or video not found: {raw}")
            continue
        k = media_kind(src.name)
        if not k:
            r["errors"].append(f"{src.name} is not a deck or video ({', '.join(sorted(MEDIA_EXT))})")
            continue
        counter[k] += 1
        rel = f"{HUB_FILES}/{k}{'' if counter[k] == 1 else '-' + str(counter[k])}{src.suffix.lower()}"
        seen[rel] = {"rel": rel, "src": src, "kind": k, "bytes": src.stat().st_size, "source": src.name, "named": True}
    for rel, size in s["media"]:                              # decks and videos already in the folder
        if rel in seen:
            continue
        item = {"rel": rel, "src": info["scan_dir"] / rel, "kind": media_kind(rel), "bytes": size,
                "source": Path(rel).name, "named": False}
        if store:
            seen[rel] = item
        elif item["bytes"] <= caps[item["kind"]]:
            r["linked"].append(item)
    for rel, size in s["too_big"]:
        if media_kind(rel) and (store or rel in seen):
            r["too_big"].append({"rel": rel, "kind": media_kind(rel), "bytes": size})
    for item in seen.values():
        if item["bytes"] > caps[item["kind"]]:
            r["too_big"].append(item)
        else:
            r["stored"].append(item)
    total = sum(i["bytes"] for i in r["stored"])
    if len(r["stored"]) > lim.get("max_media_files", 3):
        r["errors"].append(f"{len(r['stored'])} decks and videos to store; the limit is {lim.get('max_media_files', 3)}. "
                           "Keep the main deck and demo video and link the rest (SharePoint or Stream).")
    if total > lim.get("media_total_mb", 100) * MB:
        r["errors"].append(f"decks and videos come to {total / MB:.0f} MB; the limit is {lim.get('media_total_mb', 100)} MB in total. "
                           "Trim them or link the biggest one.")
    for item in r["stored"] + r["linked"]:
        if item["kind"] != "deck":
            continue
        lines, notes = deck_text(item["src"])
        r["notes"] += notes
        if lines:
            r["text"][item["rel"]] = lines
        for ln in lines:
            for label, rx in SECRET_PATTERNS:
                m = rx.search(ln)
                if m and not (label == "password" and PLACEHOLDER.match(m.group(2).strip("\"'"))):
                    r["blocks"].append(f"{item['source']} {ln.split(':', 1)[0]}: looks like a {label}")
            for m in EMAIL.finditer(ln):
                dom = m.group(1).lower()
                if not any(dom == d or dom.endswith("." + d) for d in FRIENDLY_DOMAINS):
                    r["warns"].append(f"{item['source']} {ln.split(':', 1)[0]}: email address outside Microsoft ({m.group(0)})")
    if r["stored"] or r["linked"]:
        r["warns"].append("decks and videos (" + ", ".join(i["source"] for i in r["stored"] + r["linked"]) + "): no customer "
                          "names, logos, data or screenshots of customer systems. Videos and PDFs cannot be read by the agent.")
    return r


def media_url(owner: str, repo: str, branch: str, rel: str) -> str:
    return f"https://github.com/{owner}/{repo}/blob/{branch}/{urllib.parse.quote(rel)}"


def fill_media_fields(raw: dict, items: list[dict], owner: str, repo: str, branch: str) -> list[str]:
    """Point Presentation Deck and Demo Video at the stored files (only if the SE left them blank); extras go to Other Links."""
    done, extra = [], []
    for item in items:
        url = media_url(owner, repo, branch, item["rel"])
        fid = "presentation" if item["kind"] == "deck" else "video"
        if not raw.get(fid):
            raw[fid] = url
            done.append(f"{'Presentation Deck' if fid == 'presentation' else 'Demo Video'} -> {item['rel']}")
        elif url != raw.get(fid):
            extra.append(url)
    if extra:
        have = str(raw.get("other-links") or "")
        add = [u for u in extra if u not in have]
        if add:
            raw["other-links"] = "\n".join([x for x in [have.strip(), *add] if x])
            done.append("Other Links -> " + ", ".join(Path(urllib.parse.unquote(u)).name for u in add))
    return done


def media_note(e: dict, items: list[dict], months: int) -> str:
    rows = "\n".join(f"| `{i['rel']}` | {i['kind']} | {i['bytes'] / MB:.1f} MB | {i.get('stored_on', date.today().isoformat())} "
                     f"| {i['source']} |" for i in items)
    return (f"# Decks and videos: {e.get('demo-name', '')}\n\n"
            "Stable copies of the deck and demo video, stored with the demo for the SG SE Solution Hub so they stay "
            "available if the owner moves on.\n\n"
            "| File | Type | Size | Stored on | From |\n|---|---|---|---|---|\n" + rows + "\n\n"
            "**Keep these current.** If the demo changes in a major way (a new flow, new products or a new architecture), "
            "replace them: open the demo in VS Code and run `/publish-demo` again to update it "
            "(`publish.py submit --update`). Keep the same file type so the hub's links keep working.\n\n"
            f"The hub checks once a month and reminds the owner when these files are more than {months} months old.\n\n"
            f"Owner: @{e.get('owner', '')}. Backup owner: @{e.get('backup-owner', '')}.\n")


def write_media(work: Path, items: list[dict], e: dict, rules: dict, old: dict | None = None) -> list[str]:
    """Copy the decks and videos into work, keep each 'stored on' date unless the file changed, write the note.
    Returns change lines (CHANGED / NEW / UNCHANGED / REMOVED) compared with the previous copy."""
    old_files = {f["path"]: f for f in (old or {}).get("files", [])}
    changes, manifest = [], []
    for item in items:
        dst = work / item["rel"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        digest = sha256(item["src"])
        prev = old_files.pop(item["rel"], None)
        if prev and prev.get("sha256") == digest:
            item["stored_on"] = prev.get("stored_on", date.today().isoformat())
            changes.append(f"UNCHANGED {item['rel']} (stored {item['stored_on']})")
        else:
            item["stored_on"] = date.today().isoformat()
            changes.append(f"{'CHANGED' if prev else 'NEW'} {item['rel']}"
                           + (f" (replaces the copy from {prev.get('stored_on', '?')})" if prev else ""))
        if item["src"].resolve() != dst.resolve():
            shutil.copy2(item["src"], dst)
        manifest.append({"path": item["rel"], "kind": item["kind"], "bytes": item["bytes"], "sha256": digest,
                         "stored_on": item["stored_on"], "source": item["source"]})
    for path in old_files:
        changes.append(f"REMOVED {path}: if the hub links to it, that link now breaks")
    if items:
        (work / HUB_FILES).mkdir(parents=True, exist_ok=True)
        (work / MANIFEST).write_text(json.dumps({"files": manifest}, indent=2) + "\n", encoding="utf-8")
        (work / HUB_FILES / "README.md").write_text(
            media_note(e, items, rules["limits"].get("stale_after_months", 6)), encoding="utf-8")
    return changes


def read_manifest(root: Path) -> dict:
    p = root / MANIFEST
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    except json.JSONDecodeError:
        return {}


def has_code(s: dict) -> bool:
    media = {r for r, _ in s["media"]}
    return any(r not in media and not r.startswith(HUB_FILES + "/") and Path(r).name.lower() not in README_NAMES
               | {".gitignore", ".gitattributes", "license", "license.md"} for r in s["files"])


def tell_reminder(rules: dict, e: dict) -> str:
    """After files are replaced, answer the hub's open reminder for this demo (if any) so the monthly check resets."""
    label = rules["hub"].get("stale_label", "stale-files")
    issues = gh_json(f"repos/{rules['hub']['repo']}/issues?labels={label}&state=open&per_page=100")
    marker = f"hub-stale:{hr.slug(e.get('demo-name', ''))}"
    for it in issues if isinstance(issues, list) else []:
        if marker in (it.get("body") or ""):
            code, _, _ = gh("api", "-X", "POST", f"repos/{rules['hub']['repo']}/issues/{it['number']}/comments",
                            "-f", f"body=updated: the decks and videos were replaced on {date.today().isoformat()} with /publish-demo.")
            return f"told the hub's reminder #{it['number']} that the files are updated" if code == 0 else \
                f"could not reply on reminder #{it['number']}; reply 'updated' on it yourself"
    return ""


def snapshot_org_problem(org: str) -> str:
    """'' if snapshots can be created in org; else what to do. Personal accounts only work for their own owner (test mode)."""
    if (gh_json(f"users/{org}") or {}).get("type") != "User":
        return ""
    me = (gh_json("user") or {}).get("login", "")
    if me and me.lower() == org.lower():
        return ""
    return (f"snapshots are set to go to {org}, which is someone else's personal GitHub account, so you cannot create "
            f"repositories there. For testing, send them to your own account: run setup --org {me or '<your GitHub username>'} "
            "(the copy is then public, so use test files only). In mcaps this goes away: snapshots go to the org.")


def needs_snapshot(info: dict, force: bool, media: bool = False) -> bool:
    return force or info["kind"] in ("private", "laptop") or (info["kind"] == "public" and media) or (
        info["kind"] == "org" and (info["api"] or {}).get("visibility") == "private")


def snapshot_name(rules: dict, pod: str, name: str) -> str:
    return f"{rules['hub']['demo_repo_prefix']}-{hr.slug(pod)}-{hr.slug(name)}"[:100]


# ---------- plan ----------
def cmd_plan(a) -> None:
    cfg = load_config()
    need_gh()
    rules, hub, org, note = rules_and_hub(cfg)
    info = resolve(a.source)
    s = scan(info["scan_dir"], rules)
    extra = list(a.media or [])
    vf = Path(info["local"] or Path.cwd()) / SUBMISSION_FILE
    if not extra and vf.is_file():                       # files named in an earlier run
        try:
            extra = [str((vf.parent / Path(x).expanduser()).resolve()) for x in split_media(tomllib.loads(vf.read_text(encoding="utf-8")).get("media"))]
        except (tomllib.TOMLDecodeError, OSError):
            extra = []
    has_media = bool(extra or s["media"])
    store = needs_snapshot(info, False, has_media)
    mr = review_media(info, s, extra, rules, store)
    catalogue, cat_note = hub_catalogue(rules)
    k, api = info["kind"], info["api"] or {}
    say(f"SOURCE: {a.source}")
    say(f"RULES: {note}; hub {hub}")
    if k == "org":
        say(f"WHERE IT LIVES: org repository {info['owner']}/{info['repo']} ({api.get('visibility')})"
            + ("  ARCHIVED: unarchive it first" if api.get("archived") else ""))
        if api.get("visibility") == "private":
            say(f"  it is PRIVATE, so others cannot open it: submit will push a snapshot to a new internal repository in {org}, "
                "unless you make this one internal yourself and run plan again")
        else:
            say("  submit links it as it is, makes your backup owner an admin and adds hub topics")
    elif k == "public" and has_media:
        say(f"WHERE IT LIVES: PUBLIC repository on {info['owner']}'s own account, WITH decks or videos. Submit pushes a "
            f"SNAPSHOT (code plus decks and videos) to a new internal repository in {org}, so they stay if you leave. "
            "Your repository is not changed.")
    elif k == "public":
        say(f"WHERE IT LIVES: PUBLIC repository on {info['owner']}'s own account. Submit links it as it is; "
            "it stays yours, so keep it there (moving or deleting it breaks the hub link).")
    elif k == "private":
        say(f"WHERE IT LIVES: PRIVATE repository on {info['owner']}'s own account. Submit pushes a one-off SNAPSHOT "
            f"(current files, no history) to a new internal repository in {org}. Your repository and its collaborators are not changed.")
    else:
        say(f"WHERE IT LIVES: only on this laptop. Submit pushes a SNAPSHOT to a new internal repository in {org}.")
    say(f"FILES: {len(s['files'])} ({s['bytes'] / MB:.1f} MB)"
        + (f", of which media: {', '.join(r for r, _ in s['media'])}" if s["media"] else ""))
    big_other = [(r, z) for r, z in s["too_big"] if not media_kind(r)]
    if big_other:
        say(f"LEFT OUT (over {rules['limits'].get('file_max_mb', 100)} MB, GitHub's limit): "
            + ", ".join(f"{r} ({z / MB:.0f} MB)" for r, z in big_other))
    lim = rules["limits"]
    say(f"DECKS AND VIDEOS (limits: decks {lim.get('deck_max_mb', 20)} MB, videos {lim.get('video_max_mb', 50)} MB, "
        f"at most {lim.get('max_media_files', 3)} files and {lim.get('media_total_mb', 100)} MB stored per demo):"
        + ("" if (mr["stored"] or mr["linked"] or mr["too_big"] or mr["errors"]) else
           " none found. Ask the SE for a deck or demo video: a file path (stored with the demo) or a SharePoint/Stream link"))
    for i in mr["stored"]:
        where = f"{i['rel']}  <- {i['src']}" if i["named"] else i["rel"]
        say(f"  STORE  {where} ({i['bytes'] / MB:.1f} MB, {i['kind']})")
    for i in mr["linked"]:
        say(f"  LINK   {i['rel']} ({i['bytes'] / MB:.1f} MB, {i['kind']}; already in the org repository)")
    for i in mr["too_big"]:
        cap = lim.get("deck_max_mb", 20) if i["kind"] == "deck" else lim.get("video_max_mb", 50)
        say(f"  TOO BIG {i['rel']} ({i['bytes'] / MB:.0f} MB; {i['kind']} limit {cap} MB): trim it, "
            "or ask the SE for a SharePoint or Stream link instead")
    if mr["stored"]:
        say(f"  TOTAL  {sum(i['bytes'] for i in mr['stored']) / MB:.1f} MB in {len(mr['stored'])} file(s). "
            "Submit fills Presentation Deck and Demo Video with links to them unless the SE gave links")
        if not store:
            say(f"  the files the SE named are copied into {HUB_FILES}/ in this folder; the SE commits and pushes them")
    for n in mr["notes"]:
        say(f"  NOTE   {n}")
    for t in mr["errors"]:
        say(f"  MUST FIX {t}")
    if mr["text"]:
        say("DECK TEXT (read it for customer names, customer data or anything confidential; list what you find under SE TO CONFIRM):")
        for rel, lines in mr["text"].items():
            for ln in lines[:40]:
                say(f"  {Path(rel).name} {ln[:240]}")
            if len(lines) > 40:
                say(f"  {Path(rel).name} ... {len(lines) - 40} more slides or notes")
    if not has_code(s) and not s["blocks"]:
        say("NO CODE FOUND: treat this as a deck or video submission (Asset Type Deck or Video); "
            "submit stores the files with a generated README in an org repository")
    say("PRODUCT HINTS FROM THE CODE:" + ("" if s["hints"] else " none found; decide from the README"))
    for prod, files in sorted(s["hints"].items(), key=lambda kv: -len(kv[1])):
        say(f"  {prod} [{rules['products'][prod]['area']}]: {len(files)} file(s), e.g. {', '.join(files[:3])}")
    blocks, warns = s["blocks"] + mr["blocks"] + mr["errors"], s["warns"] + mr["warns"]
    say("MUST FIX BEFORE SUBMITTING:" + ("" if blocks else " none"))
    for b in blocks:
        say(f"  {b}")
    say("SE TO CONFIRM:" + ("" if warns else " none"))
    for w in warns:
        say(f"  {w}")
    readme = next((info["scan_dir"] / n for n in ("README.md", "readme.md", "README.MD", "Readme.md")
                   if (info["scan_dir"] / n).is_file()), None)
    if readme and not info["local"]:
        say("README (first 40 lines):")
        for ln in readme.read_text(encoding="utf-8", errors="ignore").splitlines()[:40]:
            say(f"  | {ln}")
    who = contributors_hint(info["scan_dir"])
    if who:
        say("PEOPLE IN THE GIT HISTORY (possible contributors): " + "; ".join(who))
    say("EXISTING PROJECTS:" + (f" ({cat_note})" if cat_note else ""))
    projects: dict = {}
    for d in catalogue:
        if d.get("project"):
            projects.setdefault(d["project"], []).append(d)
    for pname, ds in sorted(projects.items()):
        say(f"  {pname} (owner {ds[0].get('owner', '?')}, {len(ds)} repository/ies)")
    if not projects and not cat_note:
        say("  none yet")
    say("YOUR DEFAULTS:")
    if not cfg.get("alias"):
        say("  none saved yet: run the setup command once (see the skill)")
    else:
        say(f"  owner {cfg['github_handle']}, backup {cfg['backup_github_handle']}, usual pod {cfg.get('default_pod', 'not set')}")
    say("ALLOWED VALUES (SUBMISSION-RULES.md):")
    for pod, inds in rules["pods"].items():
        say(f"  {pod} industries: {', '.join(inds)}, or {rules['tagging']['cross_industry']}")
    say(f"  products (1 to {rules['limits']['max_products']}): " + "; ".join(rules["products"]))
    say(f"  asset types: {', '.join(rules['tagging']['asset_types'])}")
    say(f"  solution areas (worked out from products, never typed): {', '.join(rules['tagging']['solution_areas'])}")
    longs = [f["label"] for f in rules["fields"] if f.get("kind") == "long" and f["id"] != "other-links"]
    say(f"  limits: {rules['limits']['text_max_words']} words or fewer each for {', '.join(longs)}")
    guess = (info["repo"] or (info["local"].name if info["local"] else "")).replace("-", " ").replace("_", " ")
    say(f"NAME GUESS: {guess}")
    if store and snapshot_org_problem(org):
        say(f"SNAPSHOT PROBLEM (tell the SE exactly this, do not ask them for an organization): {snapshot_org_problem(org)}")
    if store:
        say(f"SNAPSHOT REPOSITORY WILL BE: {org}/{rules['hub']['demo_repo_prefix']}-<pod>-<demo name>, "
            f"e.g. {org}/{snapshot_name(rules, cfg.get('default_pod', 'pod'), guess or 'name')}")
    say(f"WRITE THE CONFIRMED VALUES TO: {Path(info['local'] or Path.cwd()) / SUBMISSION_FILE}")


# ---------- submit ----------
def split_media(value) -> list[str]:
    if not value:
        return []
    return [str(x).strip() for x in (value if isinstance(value, list) else [value]) if str(x).strip()]


def load_values(path: Path, cfg: dict, rules: dict) -> dict:
    if not path.exists():
        stop(f"the submission values file was not found: {path}")
    with path.open("rb") as fh:
        raw = tomllib.load(fh)
    raw["_media"] = [str((path.parent / Path(x).expanduser()).resolve()) for x in split_media(raw.pop("media", None))]
    unknown = [k for k in raw if k not in rules["_by_id"] and k != "_media"]
    if unknown:
        stop(f"unknown field(s) in {path.name}: {', '.join(unknown)}. Field ids: {', '.join(rules['_by_id'])}")
    raw.setdefault("owner", cfg.get("github_handle", ""))
    raw.setdefault("backup-owner", cfg.get("backup_github_handle", ""))
    raw.setdefault("pod", cfg.get("default_pod", ""))
    return raw


def protect(org: str, name: str, e: dict, rules: dict) -> list[str]:
    notes = []
    code, _, err = gh("api", "-X", "PUT", f"repos/{org}/{name}/collaborators/{e['backup-owner']}", "-f", "permission=admin")
    notes.append(f"backup owner @{e['backup-owner']} is admin" if code == 0 else f"COULD NOT make @{e['backup-owner']} admin ({err})")
    team = rules["hub"].get("maintainers_team")
    if team:
        code, _, err = gh("api", "-X", "PUT", f"orgs/{org}/teams/{team}/repos/{org}/{name}", "-f", "permission=admin")
        notes.append(f"team {team} is admin" if code == 0 else f"COULD NOT add team {team} ({err})")
    current = (gh_json(f"repos/{org}/{name}") or {}).get("topics", [])
    topics = sorted(set(current) | {"sg-se-hub", hr.slug(e.get("pod", ""))} | {hr.slug(p) for p in e.get("products", [])}
                    | {hr.slug(i) for i in e.get("industries", [])} - {""})[:20]
    code, _, err = gh("api", "-X", "PUT", f"repos/{org}/{name}/topics", "--input", "-", input_text=json.dumps({"names": topics}))
    notes.append("topics: " + ", ".join(topics) if code == 0 else f"COULD NOT set topics ({err})")
    return notes


def push_snapshot(src: Path, files: list[str], org: str, name: str, e: dict, update: bool,
                  media: list[dict] | None = None, rules: dict | None = None) -> tuple[str, list[str]]:
    url = f"https://github.com/{org}/{name}"
    work = Path(tempfile.mkdtemp(prefix="sg-hub-snap-"))
    _TEMP.append(str(work))
    media = media or []
    old = {}
    if update:
        r = subprocess.run(["git", "clone", "-q", url + ".git", str(work)], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"could not open {org}/{name} to update it: {(r.stderr or r.stdout).strip()}")
        old = read_manifest(work)
        for f in git("ls-files", "-z", cwd=work).split("\0"):
            if f:
                (work / f).unlink(missing_ok=True)
    else:
        git("init", "-q", "-b", "main", cwd=work)
    skip = {i["rel"] for i in media} | {MANIFEST, f"{HUB_FILES}/README.md"}
    for rel in files:
        if rel in skip:
            continue
        dst = work / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src / rel, dst)
    changes = write_media(work, media, e, rules or {"limits": {}}, old) if (media or old) else []
    if not any(Path(f).name.lower() in README_NAMES for f in files if "/" not in f):
        listing = "\n".join(f"- [{i['source']}]({urllib.parse.quote(i['rel'])})" for i in media)
        (work / "README.md").write_text(
            f"# {e['demo-name']}\n\n{e.get('description', '')}\n\n" + (f"## Files\n\n{listing}\n\n" if listing else "")
            + f"Owner: @{e['owner']}. Backup owner: @{e['backup-owner']}.\n", encoding="utf-8")
    (work / "HUB-SNAPSHOT.md").write_text(
        f"# Snapshot for the SG SE Solution Hub\n\nThis repository is a snapshot of **{e['demo-name']}** taken on "
        f"{date.today().isoformat()} by @{e['owner']}. The owner keeps working in their own repository; "
        f"ask them (or the backup owner @{e['backup-owner']}) for a newer version.\n"
        + (f"\nThe deck and demo video are in `{HUB_FILES}/`. If the demo changes in a major way, they should be "
           f"replaced as well: see `{HUB_FILES}/README.md`.\n" if media else ""), encoding="utf-8")
    git("add", "-A", cwd=work)
    if not git("diff", "--cached", "--name-only", cwd=work):
        return "unchanged", changes
    git("commit", "-q", "-m", f"{'Update' if update else 'Snapshot'}: {e['demo-name']} ({date.today().isoformat()})", cwd=work)
    if not update:
        personal = (gh_json(f"users/{org}") or {}).get("type") == "User"     # testing on a personal account
        if personal:
            say(f"TEST MODE: {org} is a personal account, which cannot hold internal repositories, so the copy is PUBLIC. "
                "Use test files only.")
        code, _, err = gh("repo", "create", f"{org}/{name}", "--public" if personal else "--internal",
                          "--description", (e.get("description") or e["demo-name"])[:350])
        if code != 0:
            raise RuntimeError(f"could not create {org}/{name}: {err}")
    git("push", "-q", url + ".git", "HEAD:main", cwd=work)
    return "pushed", changes


def cmd_submit(a) -> None:
    cfg = load_config()
    if not cfg.get("alias"):
        stop("your defaults are not set yet; run the setup command first")
    need_gh()
    rules, hub, org, _ = rules_and_hub(cfg)
    info = resolve(a.source)
    vfile = Path(a.values) if a.values else Path(info["local"] or Path.cwd()) / SUBMISSION_FILE
    raw = load_values(vfile, cfg, rules)
    if info["local"] and (info["local"] / ".git" / "info").is_dir():      # keep the values file out of the SE's own Git
        excl = info["local"] / ".git" / "info" / "exclude"
        if SUBMISSION_FILE not in (excl.read_text(encoding="utf-8", errors="ignore") if excl.exists() else ""):
            with excl.open("a", encoding="utf-8") as fh:
                fh.write(f"\n{SUBMISSION_FILE}\n")
    s = scan(info["scan_dir"], rules)
    extra = raw.pop("_media", []) + [str(Path(m).expanduser().resolve()) for m in (a.media or [])]
    snap = needs_snapshot(info, a.snapshot or a.update, bool(extra or s["media"]))
    mr = review_media(info, s, extra, rules, snap)
    if s["blocks"] or mr["blocks"]:
        stop("possible secrets found, nothing was changed:\n  " + "\n  ".join(s["blocks"] + mr["blocks"]))
    if mr["errors"]:
        stop("the decks and videos need changing first, nothing was changed:\n  " + "\n  ".join(mr["errors"]))
    warns = s["warns"] + mr["warns"]
    if warns and not a.ack_warnings:
        stop("these need the SE's confirmation first (then run again with --ack-warnings):\n  " + "\n  ".join(warns))
    if (info["api"] or {}).get("archived"):
        stop("that repository is archived; unarchive it or submit a different one")
    if not has_code(s) and mr["stored"] and not raw.get("asset-type"):
        raw["asset-type"] = "Deck" if any(i["kind"] == "deck" for i in mr["stored"]) else "Video"

    e0 = hr.normalise(raw, rules, cfg["github_handle"])
    if not e0.get("pod"):
        stop("no pod given and no usual pod saved; add pod to the values or run setup with --pod")
    filled: list[str] = []
    if snap:
        problem = snapshot_org_problem(org)
        if problem:
            stop(problem)
        name = snapshot_name(rules, e0["pod"], e0.get("demo-name", "") or "demo")
        exists = gh_json(f"repos/{org}/{name}") is not None
        if a.update:
            if not exists:
                stop(f"{org}/{name} does not exist yet, so there is nothing to update; run submit without --update first")
            result, changes = push_snapshot(info["scan_dir"], s["files"], org, name, e0, True, mr["stored"], rules)
            say(f"SNAPSHOT {'UPDATED' if result == 'pushed' else 'ALREADY UP TO DATE'}: https://github.com/{org}/{name}")
            for c in changes:
                say(f"  {c}")
            if any(c.startswith(("CHANGED", "NEW")) for c in changes):
                told = tell_reminder(rules, e0)
                if told:
                    say(f"  {told}")
            elif mr["stored"]:
                say("  The decks and videos are unchanged. If the demo changed in a major way, replace them first.")
            say("The hub already links to it, so there is no form to submit.")
            return
        if exists:
            stop(f"{org}/{name} already exists. If it is your earlier snapshot, run submit again with --update; "
                 "otherwise change the demo name.")
        raw["repository"] = f"https://github.com/{org}/{name}"
        filled = fill_media_fields(raw, mr["stored"], org, name, "main")
    else:
        raw["repository"] = f"https://github.com/{info['owner']}/{info['repo']}"
        if mr["stored"] or mr["linked"]:
            branch = (info["api"] or {}).get("default_branch") or "main"
            if mr["stored"]:
                if not info["local"]:
                    stop("to add decks or videos to an org repository, clone it and run this on the folder")
                changes = write_media(info["local"], mr["stored"], e0, rules, read_manifest(info["local"]))
                for c in changes:
                    say(f"  {c}")
            missing = []
            for i in mr["stored"] + mr["linked"] + ([{"rel": MANIFEST, "src": info["local"] / MANIFEST}] if mr["stored"] else []):
                remote = gh_json(f"repos/{info['owner']}/{info['repo']}/contents/{urllib.parse.quote(i['rel'])}?ref={branch}")
                local = subprocess.run(["git", "hash-object", str(i["src"])], capture_output=True, text=True).stdout.strip()
                if not isinstance(remote, dict) or remote.get("sha") != local:
                    missing.append(i["rel"])
            if missing:
                stop(f"these are not in {info['owner']}/{info['repo']} on {branch} yet: {', '.join(missing)}. "
                     f"Commit and push them, then run submit again:\n  git add {HUB_FILES}\n"
                     f"  git commit -m \"Add the deck and demo video for the SG SE Solution Hub\"\n  git push")
            filled = fill_media_fields(raw, mr["stored"] + mr["linked"], info["owner"], info["repo"], branch)

    # Same checks the hub runs, before anything is created
    catalogue, cat_note = hub_catalogue(rules)
    e = hr.normalise(raw, rules, cfg["github_handle"])
    res = hr.check(e, rules, catalogue)
    if res["errors"]:
        stop("the values do not pass the hub's rules, nothing was changed:\n  " + "\n  ".join(e_.replace("**", "") for e_ in res["errors"]))

    if snap:
        say(f"Pushing a snapshot of {len(s['files'])} files to {org}/{name} (internal)...")
        push_snapshot(info["scan_dir"], s["files"], org, name, e, False, mr["stored"], rules)
    target = parse_repo(e["repository"])
    say(f"DEMO REPOSITORY: {e['repository']}")
    if info["kind"] != "public" or snap:
        for n in protect(target[0], target[1], e, rules):
            say(f"  {n}")
    for f in filled:
        say(f"FILLED: {f}")
    if mr["stored"]:
        say(f"STORED: {len(mr['stored'])} deck(s)/video(s) in {HUB_FILES}/ or beside the code. {HUB_FILES}/README.md says to replace "
            f"them when the demo changes in a major way; the hub reminds the owner after "
            f"{rules['limits'].get('stale_after_months', 6)} months.")
    left = [r for r, _ in s["too_big"] if not media_kind(r)] + [i["rel"] for i in mr["too_big"]]
    if left:
        say("LEFT OUT (too big; trim them, or add SharePoint or Stream links in Other Links): " + ", ".join(left))

    values = {f["id"]: e.get(f["id"]) for f in rules["fields"]}
    url = hr.prefill_url(values, rules)
    dropped = []
    for fid in ("deployment-instructions", "prerequisites", "other-links", "business-impact",
                "use-case", "contributors", "tags", "description"):
        if len(url) <= URL_LIMIT:
            break
        values[fid] = ""
        dropped.append(rules["_by_id"][fid]["label"])
        url = hr.prefill_url(values, rules)
    for w in res["warnings"] + res["notes"] + ([cat_note] if cat_note else []):
        say(f"NOTE: {re.sub(r'[*]', '', w)}")
    say("FORM READY: open this link, check the fields and click Submit:")
    say(url)
    if dropped:
        say(f"  (the link was too long, so these were left blank; paste them from {vfile.name}: {', '.join(dropped)})")
    if not a.no_open:
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001
            pass
    say("NEXT: the hub's automatic check comments within a minute; a panel member then approves it.")
    for t in _TEMP:
        shutil.rmtree(t, ignore_errors=True)


# ---------- update and audit ----------
def cmd_update(a) -> None:
    cfg = load_config()
    need_gh()
    rules, hub, _, note = rules_and_hub(cfg)
    got = []
    for f in SKILL_FILES:
        text = gh_raw(hub, f".github/skills/publish-demo/{f}")
        if text:
            (HERE / f).write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
            got.append(f)
    say(f"Rules: {note}. Skill files refreshed from {hub}: {', '.join(got) or 'none (could not reach the hub)'}")


def cmd_audit(a) -> None:
    cfg = load_config()
    need_gh()
    rules, _, _, _ = rules_and_hub(cfg)
    catalogue, note = hub_catalogue(rules)
    if note:
        stop(note)
    problems = 0
    for d in catalogue:
        parsed = parse_repo(d.get("repositoryUrl", ""))
        api = gh_json(f"repos/{parsed[0]}/{parsed[1]}") if parsed else None
        if api is None:
            say(f"BROKEN  {d.get('name')}: {d.get('repositoryUrl')} cannot be opened")
            problems += 1
            continue
        issues = []
        if api.get("archived"):
            issues.append("archived")
        if api.get("visibility") == "private":
            issues.append("private")
        if api["owner"].get("type") == "Organization":
            admins = gh_json(f"repos/{api['full_name']}/collaborators?permission=admin&per_page=100")
            if isinstance(admins, list) and len(admins) < 2:
                issues.append(f"only {len(admins)} admin")
        if f"https://github.com/{api['full_name']}".lower() != d.get("repositoryUrl", "").lower():
            issues.append(f"moved to {api['full_name']}")
        problems += bool(issues)
        say(f"{'CHECK ' if issues else 'OK    '}  {d.get('name')}: {', '.join(issues) or 'fine'}")
    sys.exit(1 if problems else 0)


def main() -> None:
    ap = argparse.ArgumentParser(description="Get a demo into the SG SE Solution Hub.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup")
    for opt in ("--alias", "--backup", "--pod", "--handle", "--backup-handle", "--hub", "--org"):
        s.add_argument(opt)
    p = sub.add_parser("plan")
    p.add_argument("source", nargs="?", default=".")
    u = sub.add_parser("submit")
    u.add_argument("source", nargs="?", default=".")
    u.add_argument("--values", help=f"values file (default: {SUBMISSION_FILE} in the demo folder)")
    u.add_argument("--ack-warnings", action="store_true")
    u.add_argument("--snapshot", action="store_true", help="push a snapshot even if the repository could be linked")
    u.add_argument("--update", action="store_true", help="push a newer snapshot to the org copy made earlier")
    u.add_argument("--no-open", action="store_true", help="print the form link without opening the browser")
    for sp in (p, u):
        sp.add_argument("--media", action="append", help="a deck or video file to store with the demo (repeatable)")
    sub.add_parser("update")
    sub.add_parser("audit")
    a = ap.parse_args()
    try:
        {"setup": cmd_setup, "plan": cmd_plan, "submit": cmd_submit, "update": cmd_update, "audit": cmd_audit}[a.cmd](a)
    except RuntimeError as e:
        stop(str(e))


if __name__ == "__main__":
    main()

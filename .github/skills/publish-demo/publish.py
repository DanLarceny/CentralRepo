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

Install once (Copilot personal skills folder):  %USERPROFILE%\\.copilot\\skills\\publish-demo\\
Commands (run from the demo's folder; py on Windows, python3 elsewhere):
  py <skill>/publish.py setup  --alias <alias> --backup <alias> [--pod FSI] [--hub owner/repo] [--org org]
  py <skill>/publish.py plan   [folder or GitHub URL]
  py <skill>/publish.py submit [folder or GitHub URL] [--ack-warnings] [--snapshot] [--no-open]
  py <skill>/publish.py submit [folder] --update      (push a newer snapshot to the org copy made earlier)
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
import tomllib
import webbrowser
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hubrules as hr  # noqa: E402  (same folder: the exact checks the hub runs)

CONFIG = Path(os.environ.get("SG_SE_HUB_CONFIG", Path.home() / ".sg-se-hub.toml"))
SUBMISSION_FILE = ".sg-se-hub-submission.toml"
SKILL_FILES = ["SKILL.md", "publish.py", "hubrules.py"]
DEFAULT_HUB = "mcaps-microsoft/sg-se-solution-hub"   # only used before the rules file is cached; TO CONFIRM
MB = 1024 * 1024
URL_LIMIT = 8000
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "bin", "obj", "__pycache__", "dist", "build",
             ".vs", ".idea", ".pytest_cache", ".mypy_cache", ".next", ".terraform"}
SKIP_FILES = {".DS_Store", "Thumbs.db", SUBMISSION_FILE}
MEDIA_EXT = {".mp4", ".mov", ".avi", ".mkv", ".wmv", ".webm", ".m4v", ".pptx", ".ppt", ".potx", ".key", ".pdf"}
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
    lim = rules["limits"]["video_max_mb"] * MB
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


def needs_snapshot(info: dict, force: bool) -> bool:
    return force or info["kind"] in ("private", "laptop") or (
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
    if s["too_big"]:
        say(f"LEFT OUT (over {rules['limits']['video_max_mb']} MB; link them instead): "
            + ", ".join(f"{r} ({z / MB:.0f} MB)" for r, z in s["too_big"]))
    say("PRODUCT HINTS FROM THE CODE:" + ("" if s["hints"] else " none found; decide from the README"))
    for prod, files in sorted(s["hints"].items(), key=lambda kv: -len(kv[1])):
        say(f"  {prod} [{rules['products'][prod]['area']}]: {len(files)} file(s), e.g. {', '.join(files[:3])}")
    say("MUST FIX BEFORE SUBMITTING:" + ("" if s["blocks"] else " none"))
    for b in s["blocks"]:
        say(f"  {b}")
    say("SE TO CONFIRM:" + ("" if s["warns"] else " none"))
    for w in s["warns"]:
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
    if needs_snapshot(info, False):
        say(f"SNAPSHOT REPOSITORY WILL BE: {org}/{rules['hub']['demo_repo_prefix']}-<pod>-<demo name>, "
            f"e.g. {org}/{snapshot_name(rules, cfg.get('default_pod', 'pod'), guess or 'name')}")
    say(f"WRITE THE CONFIRMED VALUES TO: {Path(info['local'] or Path.cwd()) / SUBMISSION_FILE}")


# ---------- submit ----------
def load_values(path: Path, cfg: dict, rules: dict) -> dict:
    if not path.exists():
        stop(f"the submission values file was not found: {path}")
    with path.open("rb") as fh:
        raw = tomllib.load(fh)
    unknown = [k for k in raw if k not in rules["_by_id"]]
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


def push_snapshot(src: Path, files: list[str], org: str, name: str, e: dict, update: bool) -> str:
    url = f"https://github.com/{org}/{name}"
    work = Path(tempfile.mkdtemp(prefix="sg-hub-snap-"))
    _TEMP.append(str(work))
    if update:
        r = subprocess.run(["git", "clone", "-q", url + ".git", str(work)], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"could not open {org}/{name} to update it: {(r.stderr or r.stdout).strip()}")
        for old in git("ls-files", "-z", cwd=work).split("\0"):
            if old:
                (work / old).unlink(missing_ok=True)
    else:
        git("init", "-q", "-b", "main", cwd=work)
    for rel in files:
        dst = work / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src / rel, dst)
    (work / "HUB-SNAPSHOT.md").write_text(
        f"# Snapshot for the SG SE Solution Hub\n\nThis repository is a snapshot of **{e['demo-name']}** taken on "
        f"{date.today().isoformat()} by @{e['owner']}. The owner keeps working in their own repository; "
        f"ask them (or the backup owner @{e['backup-owner']}) for a newer version.\n", encoding="utf-8")
    git("add", "-A", cwd=work)
    if not git("diff", "--cached", "--name-only", cwd=work):
        return "unchanged"
    git("commit", "-q", "-m", f"{'Update' if update else 'Snapshot'}: {e['demo-name']} ({date.today().isoformat()})", cwd=work)
    if not update:
        code, _, err = gh("repo", "create", f"{org}/{name}", "--internal", "--description", (e.get("description") or e["demo-name"])[:350])
        if code != 0:
            raise RuntimeError(f"could not create {org}/{name}: {err}")
    git("push", "-q", url + ".git", "HEAD:main", cwd=work)
    return "pushed"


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
    if s["blocks"]:
        stop("possible secrets found, nothing was changed:\n  " + "\n  ".join(s["blocks"]))
    if s["warns"] and not a.ack_warnings:
        stop("these need the SE's confirmation first (then run again with --ack-warnings):\n  " + "\n  ".join(s["warns"]))
    if (info["api"] or {}).get("archived"):
        stop("that repository is archived; unarchive it or submit a different one")

    snap = needs_snapshot(info, a.snapshot or a.update)
    e0 = hr.normalise(raw, rules, cfg["github_handle"])
    if not e0.get("pod"):
        stop("no pod given and no usual pod saved; add pod to the values or run setup with --pod")
    if snap:
        name = snapshot_name(rules, e0["pod"], e0.get("demo-name", "") or "demo")
        exists = gh_json(f"repos/{org}/{name}") is not None
        if a.update:
            if not exists:
                stop(f"{org}/{name} does not exist yet, so there is nothing to update; run submit without --update first")
            result = push_snapshot(info["scan_dir"], s["files"], org, name, e0, update=True)
            say(f"SNAPSHOT {'UPDATED' if result == 'pushed' else 'ALREADY UP TO DATE'}: https://github.com/{org}/{name}")
            say("The hub already links to it, so there is no form to submit.")
            return
        if exists:
            stop(f"{org}/{name} already exists. If it is your earlier snapshot, run submit again with --update; "
                 "otherwise change the demo name.")
        raw["repository"] = f"https://github.com/{org}/{name}"
    else:
        raw["repository"] = f"https://github.com/{info['owner']}/{info['repo']}"

    # Same checks the hub runs, before anything is created
    catalogue, cat_note = hub_catalogue(rules)
    e = hr.normalise(raw, rules, cfg["github_handle"])
    res = hr.check(e, rules, catalogue)
    if res["errors"]:
        stop("the values do not pass the hub's rules, nothing was changed:\n  " + "\n  ".join(e_.replace("**", "") for e_ in res["errors"]))

    if snap:
        say(f"Pushing a snapshot of {len(s['files'])} files to {org}/{name} (internal)...")
        push_snapshot(info["scan_dir"], s["files"], org, name, e, update=False)
    target = parse_repo(e["repository"])
    say(f"DEMO REPOSITORY: {e['repository']}")
    if info["kind"] != "public" or snap:
        for n in protect(target[0], target[1], e, rules):
            say(f"  {n}")
    if s["too_big"]:
        say("LEFT OUT (too big for GitHub; add links in Other Links): " + ", ".join(r for r, _ in s["too_big"]))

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
    sub.add_parser("update")
    sub.add_parser("audit")
    a = ap.parse_args()
    try:
        {"setup": cmd_setup, "plan": cmd_plan, "submit": cmd_submit, "update": cmd_update, "audit": cmd_audit}[a.cmd](a)
    except RuntimeError as e:
        stop(str(e))


if __name__ == "__main__":
    main()

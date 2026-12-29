#!/usr/bin/env python3
"""Shared rules engine for the SG SE Solution Hub.

One module, used in two places, so the same checks run everywhere:
  * on the SE's laptop, by publish.py (the /publish-demo agent), before the form is opened
  * in GitHub Actions, on every submission (check) and again when the approved label is added (approve)

All rules come from SUBMISSION-RULES.md (the toml block between the rules:start / rules:end markers).

Actions commands (run from the hub repository root):
  python3 .github/skills/publish-demo/hubrules.py check   --event "$GITHUB_EVENT_PATH"
  python3 .github/skills/publish-demo/hubrules.py approve --event "$GITHUB_EVENT_PATH"
  python3 .github/skills/publish-demo/hubrules.py stale                (monthly: remind owners about old decks/videos)
  python3 .github/skills/publish-demo/hubrules.py stale-reply --event "$GITHUB_EVENT_PATH"   (a reply on a reminder)
Needs Python 3.11+ and nothing else. In Actions it talks to GitHub with GITHUB_TOKEN.
Set HUB_FAKE_API=<file.json> to record GitHub calls to a file instead (used by the tests).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
RULES_FILE = "SUBMISSION-RULES.md"
RULES_BLOCK = re.compile(r"<!--\s*rules:start\s*-->\s*```toml\s*\n(.*?)```", re.S)
REPO_URL = re.compile(r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")
MARKER = "<!-- sg-se-hub-check -->"
STORED_FILE = re.compile(r"^https://github\.com/[^/\s]+/[^/\s]+/blob/\S+$")
PERSONAL_ONEDRIVE = re.compile(r"https://[a-z0-9-]+-my\.sharepoint\.com/|https://onedrive\.live\.com/|https://1drv\.ms/", re.I)
ESCALATED = "<!-- hub-stale-escalated -->"
EDIT = "Edit demo"
CLEAR = "[clear]"
OWNERSHIP_LABEL = "Ownership Confirmation"
OWNERSHIP_TEXT = "I have confirmed the demo owner, backup owner and any listed contributors."
ENTRY_FIELDS = {
    "demo-name": ("name",), "project": ("project",), "description": ("description",),
    "repository": ("repositoryUrl", "repositoryUrls"), "backup-owner": ("backupOwner",),
    "use-case": ("businessUseCase", "useCase"), "business-impact": ("businessImpact",),
    "pod": ("pod",), "industries": ("industries",), "products": ("productsAndServices", "products"),
    "scenarios": ("scenarios",), "asset-type": ("assetType",), "tags": ("tags",),
    "video": ("videoUrl",), "presentation": ("deckUrl",), "deployment-url": ("deploymentUrl",),
    "deployment-instructions": ("deploymentInstructions",), "prerequisites": ("prerequisites",),
    "other-links": ("otherLinks",), "contributors": ("contributors",), "owner": ("owner",),
}


# ---------- rules ----------
def parse_rules(text: str) -> dict:
    m = RULES_BLOCK.search(text)
    if not m:
        raise ValueError(f"{RULES_FILE} has no rules block (```toml between rules:start and rules:end)")
    rules = tomllib.loads(m.group(1))
    rules["_by_id"] = {f["id"]: f for f in rules["fields"]}
    return rules


def find_rules(start: Path | None = None) -> Path:
    """The hub's own copy when run inside the hub; else the copy cached next to this file."""
    for d in [Path(start or Path.cwd()).resolve(), *Path(start or Path.cwd()).resolve().parents]:
        if (d / RULES_FILE).is_file():
            return d / RULES_FILE
    if (HERE / RULES_FILE).is_file():
        return HERE / RULES_FILE
    raise FileNotFoundError(f"{RULES_FILE} not found")


def load_rules(path: Path | None = None) -> dict:
    return parse_rules(Path(path or find_rules()).read_text(encoding="utf-8"))


# ---------- small helpers ----------
def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def word_count(text: str) -> int:
    return len(re.findall(r"\S+", text or ""))


def split_list(value) -> list[str]:
    if isinstance(value, list):
        items = value
    else:
        items = re.split(r"[,;\n]+", value or "")
    out: list[str] = []
    for it in items:
        it = re.sub(r"^\s*[-*]\s+", "", str(it)).strip()
        if it and it.lower() not in (x.lower() for x in out):
            out.append(it)
    return out


def split_lines(value) -> list[str]:
    """One item per line (commas allowed inside an item), e.g. prerequisites."""
    items = value if isinstance(value, list) else (value or "").splitlines()
    out: list[str] = []
    for it in items:
        it = re.sub(r"^\s*[-*]\s+", "", str(it)).strip()
        if it and it not in out:
            out.append(it)
    return out


def norm_repo(url: str) -> str:
    m = REPO_URL.match((url or "").strip())
    return f"https://github.com/{m.group(1)}/{m.group(2)}" if m else (url or "").strip()


def _key(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def canonical(value: str, allowed) -> str | None:
    """Match ignoring case, spaces and punctuation: 'azure ai search' and 'AzureAISearch' both match."""
    k = _key(value)
    for a in allowed:
        if _key(a) == k:
            return a
    return None


def suggest(value: str, allowed) -> str:
    """' Did you mean X?' for a near miss, else ''."""
    import difflib
    keys = {_key(a): a for a in allowed}
    m = difflib.get_close_matches(_key(value), list(keys), n=1, cutoff=0.6)
    return f" Did you mean **{keys[m[0]]}**?" if m else ""


# ---------- the form's issue body ----------
def parse_issue_body(body: str, rules: dict) -> dict:
    """GitHub renders an issue form as '### <Label>' headings followed by the answer."""
    labels = {f["label"] for f in rules["fields"]} | {OWNERSHIP_LABEL}
    heading = r"^###[ \t]+(" + "|".join(re.escape(label) for label in sorted(labels)) + r")[ \t]*$"
    parts = re.split(heading, (body or "").replace("\r\n", "\n"), flags=re.M)
    by_label = {}
    for i in range(1, len(parts) - 1, 2):
        if parts[i] in by_label:
            raise ValueError(f"Duplicate **{parts[i]}** section in the issue body.")
        val = parts[i + 1].strip()
        by_label[parts[i]] = "" if val == "_No response_" else val
    values = {f["id"]: by_label.get(f["label"], "") for f in rules["fields"]}
    values["ownership-confirmation"] = by_label.get(OWNERSHIP_LABEL, "")
    return values


def render_issue_body(values: dict, rules: dict) -> str:
    """The body GitHub would produce for these values (used by tests and previews)."""
    out = []
    for f in rules["fields"]:
        if f.get("form") is False:
            continue
        v = values.get(f["id"], "")
        if isinstance(v, list):
            v = ("\n" if f.get("kind") == "lines" else ", ").join(v)
        out.append(f"### {f['label']}\n\n{v.strip() if v and v.strip() else '_No response_'}\n")
    if values.get("ownership-confirmation"):
        out.append(f"### {OWNERSHIP_LABEL}\n\n{values['ownership-confirmation']}\n")
    return "\n".join(out)


def normalise(raw: dict, rules: dict, author: str = "", *, defaults: bool = True) -> dict:
    e: dict = {}
    for f in rules["fields"]:
        v = raw.get(f["id"]) or ""
        kind = f.get("kind", "text")
        if kind == "list":
            e[f["id"]] = split_list(v)
        elif kind == "lines":
            e[f["id"]] = split_lines(v)
        elif kind == "users":
            e[f["id"]] = [x.lstrip("@") for x in split_list(v)]
        elif kind == "user":
            e[f["id"]] = (v if isinstance(v, str) else "").strip().lstrip("@")
        else:
            e[f["id"]] = (v if isinstance(v, str) else ", ".join(v)).strip()
    if defaults and e.get("submission-type", "").casefold() != EDIT.casefold():
        if not e.get("owner"):
            e["owner"] = author.lstrip("@")
        if not e.get("asset-type"):
            e["asset-type"] = rules["tagging"]["default_asset_type"]
    if e.get("repository"):
        e["repository"] = norm_repo(e["repository"])
    return e


def entry_strings(value) -> list[str]:
    items = value if isinstance(value, list) else [value]
    return [item.strip() for item in items if isinstance(item, str) and item.strip()]


def generated_tags(e: dict) -> list[str]:
    return split_list([*e.get("products", []), *e.get("industries", []), e.get("pod", ""),
                       e.get("project", ""), *e.get("scenarios", [])])


def from_entry(demo: dict, rules: dict) -> dict:
    values = {}
    for fid, keys in ENTRY_FIELDS.items():
        items = next((items for key in keys if (items := entry_strings(demo.get(key)))), [])
        kind = rules["_by_id"][fid].get("kind")
        if fid == "repository":
            values[fid] = next(iter(items), "")
        elif kind == "user":
            values[fid] = items[0] if len(items) == 1 else ""
        elif kind in {"list", "lines", "users"}:
            values[fid] = ("\n" if kind == "lines" else ", ").join(items)
        else:
            values[fid] = ("\n" if fid == "other-links" else " ").join(items)
    e = normalise(values, rules, defaults=False)
    auto = {tag.casefold() for tag in generated_tags(e)}
    e["tags"] = [tag for tag in e["tags"] if tag.casefold() not in auto]
    return e


def resolve_target(e: dict, catalogue: list) -> tuple[int | None, str | None]:
    operation, target = e.get("submission-type", "").casefold(), e.get("original-catalog-id", "")
    if operation in {"", "new demo"}:
        return None, "Select **Edit demo** to use an Original Catalog ID." if target else None
    if operation != EDIT.casefold():
        return None, "**Submission Type** must be New demo or Edit demo."
    if not target:
        return None, "**Original Catalog ID** is required for an edit."
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", target):
        return None, "**Original Catalog ID** must be the unchanged ID from the catalogue."
    matches = [i for i, demo in enumerate(catalogue) if isinstance(demo, dict) and demo.get("id") == target]
    if len(matches) != 1 or catalogue[matches[0]].get("sample") is True:
        return None, "**Original Catalog ID** must identify exactly one real demo (not a fictional sample)."
    return matches[0], None


# ---------- the checks ----------
def check(e: dict, rules: dict, catalogue: list, phase: str = "approve") -> dict:
    """Returns {'errors': [...], 'warnings': [...], 'notes': [...], 'derived': {...}} and canonicalises e in place."""
    errors, warnings, notes = [], [], []
    lim, tag = rules["limits"], rules["tagging"]
    target, problem = resolve_target(e, catalogue)
    changed, cleared = set(), set()
    if problem:
        errors.append(problem)
    if target is not None:
        original = from_entry(catalogue[target], rules)
        notes.append(f"Updates catalog entry `{catalogue[target]['id']}` after panel approval.")
        for fid in ENTRY_FIELDS:
            value = e.get(fid)
            if value in (CLEAR, [CLEAR]):
                field = rules["_by_id"][fid]
                if field.get("approve") or fid == "owner":
                    errors.append(f"**{field['label']}** cannot be cleared.")
                cleared.add(fid)
                e[fid] = [] if isinstance(value, list) else ""
            elif not value:
                e[fid] = original[fid]
            if e[fid] != original[fid]:
                changed.add(fid)
    for f in rules["fields"]:
        needed = f.get("approve") if phase == "approve" else f.get("submit")
        if needed and not e.get(f["id"]):
            errors.append(f"**{f['label']}** is missing.")

    for f in rules["fields"]:
        if f.get("kind") == "long" and f["id"] != "other-links":
            n = word_count(e.get(f["id"], ""))
            if n > lim["text_max_words"]:
                errors.append(f"**{f['label']}** is {n} words; the limit is {lim['text_max_words']}.")
    if "\n\n" in e.get("use-case", "").strip():
        warnings.append("**Business Use Case** should be one paragraph.")

    if e.get("repository") and not REPO_URL.match(e["repository"]):
        errors.append("**GitHub Repository** must look like https://github.com/owner/repository.")
    for fid in ("video", "presentation", "deployment-url"):
        if e.get(fid) and not e[fid].startswith("https://"):
            errors.append(f"**{rules['_by_id'][fid]['label']}** must be an https:// link.")
    for fid in ("video", "presentation", "other-links"):
        if PERSONAL_ONEDRIVE.search(e.get(fid, "") or ""):
            warnings.append(f"**{rules['_by_id'][fid]['label']}** is a personal OneDrive link, which stops working when "
                            "you leave. Use a team site, or let /publish-demo store the file with the demo.")

    pod = e.get("pod", "")
    if pod:
        c = canonical(pod, rules["pods"])
        if c is None:
            errors.append(f"**Pod** '{pod}' is not one of: {', '.join(rules['pods'])}." + suggest(pod, rules["pods"]))
            pod = ""                      # unknown pod: check industries against every pod instead
        else:
            e["pod"] = pod = c
    inds = []
    for ind in e.get("industries", []):
        allowed = (rules["pods"].get(pod, []) if pod else sum(rules["pods"].values(), [])) + [tag["cross_industry"]]
        c = canonical(ind, allowed)
        if c is None:
            errors.append(f"**Industries** '{ind}' is not allowed"
                          + (f" for {pod}; use {', '.join(allowed)}." if pod else ".") + suggest(ind, allowed))
        else:
            inds.append(c)
    if inds:
        e["industries"] = inds

    prods, areas = [], []
    for p in e.get("products", []):
        c = canonical(p, rules["products"])
        if c is None:
            errors.append(f"**Products** '{p}' is not in the product list; pick from the list, "
                          "or ask the panel to add it to SUBMISSION-RULES.md." + suggest(p, rules["products"]))
        else:
            prods.append(c)
            a = rules["products"][c]["area"]
            if a not in tag.get("solution_areas", [a]):
                errors.append(f"SUBMISSION-RULES.md maps **{c}** to '{a}', which is not in tagging.solution_areas; "
                              "a maintainer needs to fix the rules file.")
            if a not in areas:
                areas.append(a)
    if prods:
        e["products"] = prods
    if len(prods) > lim["max_products"]:
        errors.append(f"**Products** lists {len(prods)}; the limit is {lim['max_products']} (keep the main ones).")
    given = e.get("solution-area", "")
    if areas and given and canonical(given, areas) is None:
        warnings.append(f"**Solution Area** '{given}' was replaced by '{', '.join(areas)}', worked out from the products.")
    if areas:
        e["solution-area"] = areas[0]

    at = canonical(e.get("asset-type") or tag["default_asset_type"], tag["asset_types"])
    if at is None:
        errors.append(f"**Asset Type** '{e.get('asset-type')}' is not one of: {', '.join(tag['asset_types'])}."
                      + suggest(e.get("asset-type", ""), tag["asset_types"]))
    else:
        e["asset-type"] = at

    if not e.get("owner"):
        errors.append("**Demo Owner** is missing.")
    if e.get("owner") and e.get("backup-owner") and e["owner"].lower() == e["backup-owner"].lower():
        errors.append("**Backup Owner** must be a different person from the Demo Owner.")

    name_id = slug(e.get("demo-name", ""))
    if e.get("demo-name") and not name_id:
        errors.append("**Demo Name** must include at least one letter A–Z or digit.")
    for index, d in enumerate(catalogue):
        if index == target or not isinstance(d, dict):
            continue
        if name_id and (name_id == d.get("id") or name_id == slug(str(d.get("name") or ""))):
            errors.append(f"A demo called '{d.get('name')}' is already in the catalogue; choose another name.")
        known = {norm_repo(u).lower() for u in entry_strings(d.get("repositoryUrl")) + entry_strings(d.get("repositoryUrls"))}
        if e.get("repository") and e["repository"].lower() in known:
            errors.append(f"This repository is already in the catalogue as '{d.get('name')}'.")

    proj = e.get("project", "")
    if proj:
        existing = {d["project"]: d for d in catalogue if isinstance(d, dict) and entry_strings(d.get("project"))
                    and isinstance(d["project"], str)}
        c = canonical(proj, existing)
        if c:
            e["project"] = c
            notes.append(f"Joins the existing project **{c}** (owner {existing[c].get('owner', '?')}).")
        else:
            notes.append(f"Starts a new project **{proj}**; {e.get('owner') or 'the submitter'} owns it.")
    return {"errors": errors, "warnings": warnings, "notes": notes,
            "derived": {"id": catalogue[target]["id"] if target is not None else name_id, "solution_areas": areas,
                        "target": target, "changed": changed, "cleared": cleared}}


def to_entry(e: dict, res: dict, issue: int | None = None, approver: str = "") -> dict:
    """Catalogue entry. Brendan's original keys first (older pages read them), then the agreed names
    (Ai Ying's page names where both sides had the field, ours where only we had it)."""
    search_tags = split_list([*generated_tags(e), *e.get("tags", [])])
    return {
        # Brendan's original keys
        "id": res["derived"]["id"],
        "name": e["demo-name"],
        "description": e.get("description", ""),
        "solutionArea": e.get("solution-area", ""),
        "repositoryUrl": e["repository"],
        "videoUrl": e.get("video", ""),
        "tags": search_tags,
        "owner": e.get("owner", ""),
        # names shared with Ai Ying's page
        "solutionAreas": res["derived"]["solution_areas"],
        "productsAndServices": e.get("products", []),
        "scenarios": e.get("scenarios", []),
        "businessUseCase": e.get("use-case", ""),
        "businessImpact": e.get("business-impact", ""),
        "repositoryUrls": [e["repository"]],
        "deckUrl": e.get("presentation", ""),
        "deploymentUrl": e.get("deployment-url", ""),
        "deploymentInstructions": e.get("deployment-instructions", ""),
        "prerequisites": e.get("prerequisites", []),
        "contributors": e.get("contributors", []),
        # ours only
        "pod": e.get("pod", ""),
        "industries": e.get("industries", []),
        "project": e.get("project", ""),
        "assetType": e.get("asset-type", ""),
        "backupOwner": e.get("backup-owner", ""),
        "otherLinks": e.get("other-links", ""),
        "submission": {"issue": issue, "approvedBy": approver, "approvedOn": date.today().isoformat()},
    }


def update_entry(original: dict, entry: dict, e: dict, res: dict) -> dict:
    changed, cleared = res["derived"]["changed"], res["derived"]["cleared"]
    updated = original.copy()
    for fid in changed:
        key, *aliases = ENTRY_FIELDS[fid]
        updated[key] = "" if fid == "asset-type" and fid in cleared else entry[key]
        if fid == "repository":
            previous = entry_strings(original.get("repositoryUrl")) or entry_strings(original.get("repositoryUrls"))
            excluded = {norm_repo(u).casefold() for u in [*previous[:1], e["repository"]]}
            additional = entry_strings(original.get("repositoryUrls")) + entry_strings(original.get("repositoryUrl"))[1:]
            updated["repositoryUrls"] = [e["repository"], *dict.fromkeys(
                url for url in additional if norm_repo(url).casefold() not in excluded)]
        else:
            for alias in aliases:
                if alias in original:
                    updated[alias] = updated[key]
    if "products" in changed:
        for key in ("solutionArea", "solutionAreas"):
            updated[key] = entry[key]
    if changed.intersection({"products", "industries", "pod", "project", "scenarios", "tags"}):
        updated["tags"] = entry["tags"]
    if updated != original:
        updated["submission"] = {**(original.get("submission") or {}), "lastUpdate": entry["submission"]}
    return updated


def prefill_url(values: dict, rules: dict) -> str:
    """Link that opens the hub's form with these values already filled in."""
    title = "Demo Update" if (values.get("submission-type") or "").casefold() == EDIT.casefold() else "Demo Submission"
    q = [("template", rules["hub"]["form_template"]), ("title", f"{title}: {values.get('demo-name', '')}")]
    for f in rules["fields"]:
        if f.get("form") is False:
            continue
        v = values.get(f["id"])
        if isinstance(v, list):
            v = ("\n" if f.get("kind") == "lines" else ", ").join(v)
        if v:
            q.append((f["id"], str(v)))
    return f"https://github.com/{rules['hub']['repo']}/issues/new?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)


def report(res: dict, phase: str) -> str:
    ok = not res["errors"]
    head = ("✅ **Ready for a panel member to review.**" if ok
            else "❌ **Needs changes before it can be approved.** Edit the issue (… menu → Edit) and the check runs again.")
    lines = [MARKER, f"### Automatic check ({phase})", head, ""]
    for title, items in (("Must fix", res["errors"]), ("Please check", res["warnings"]), ("Notes", res["notes"])):
        if items:
            lines += [f"**{title}**", *[f"- {x}" for x in items], ""]
    lines.append("_Rules: SUBMISSION-RULES.md. This check runs again when the approved label is added._")
    return "\n".join(lines)


# ---------- GitHub (Actions only) ----------
def api(method: str, path: str, data=None):
    fake = os.environ.get("HUB_FAKE_API")
    if fake:
        log = json.loads(Path(fake).read_text()) if Path(fake).exists() else {"calls": [], "responses": {}}
        log["calls"].append({"method": method, "path": path, "data": data})
        Path(fake).write_text(json.dumps(log, indent=1))
        return log.get("responses", {}).get(f"{method} {path}", [] if method == "GET" else {})
    req = urllib.request.Request(f"https://api.github.com/{path}", method=method,
                                 data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                                          "Accept": "application/vnd.github+json",
                                          "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with urllib.request.urlopen(req) as r:
            body = r.read()
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as err:
        if err.code == 404 and method == "DELETE":
            return {}
        raise


def upsert_comment(repo: str, number: int, body: str) -> None:
    comments = api("GET", f"repos/{repo}/issues/{number}/comments?per_page=100") or []
    mine = [c for c in comments if MARKER in (c.get("body") or "") and (c.get("user") or {}).get("type") == "Bot"]
    if mine:
        api("PATCH", f"repos/{repo}/issues/comments/{mine[-1]['id']}", {"body": body})
    else:
        api("POST", f"repos/{repo}/issues/{number}/comments", {"body": body})


def set_label(repo: str, number: int, add: str | None, remove: list[str]) -> None:
    for r in remove:
        api("DELETE", f"repos/{repo}/issues/{number}/labels/{urllib.parse.quote(r)}")
    if add:
        api("POST", f"repos/{repo}/issues/{number}/labels", {"labels": [add]})


def load_catalogue(rules: dict, root: Path) -> list:
    p = root / rules["hub"]["catalogue_path"]
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def output(**kv) -> None:
    gh_out = os.environ.get("GITHUB_OUTPUT")
    for k, v in kv.items():
        print(f"{k}={v}")
        if gh_out:
            with open(gh_out, "a", encoding="utf-8") as fh:
                fh.write(f"{k}={v}\n")


def issue_values(issue: dict, rules: dict) -> tuple[dict, list[str]]:
    try:
        raw = parse_issue_body(issue.get("body", ""), rules)
    except ValueError as error:
        return {}, [str(error)]
    e = normalise(raw, rules, issue["user"]["login"])
    confirmed = raw["ownership-confirmation"] in {f"- [x] {OWNERSHIP_TEXT}", f"- [X] {OWNERSHIP_TEXT}"}
    if e.get("submission-type", "").casefold() == EDIT.casefold() and not confirmed:
        return e, ["**Ownership Confirmation** must be checked for an edit."]
    return e, []


def validate_issue(e: dict, body_errors: list[str], rules: dict, catalogue: list,
                   issue: int, approver: str = "") -> tuple[dict, dict | None]:
    if body_errors:
        return {"errors": body_errors, "warnings": [], "notes": []}, None
    res = check(e, rules, catalogue)
    if res["errors"]:
        return res, None
    entry = to_entry(e, res, issue, approver)
    target = res["derived"]["target"]
    if target is not None:
        entry = update_entry(catalogue[target], entry, e, res)
        if entry == catalogue[target]:
            res["errors"].append("This edit does not change the catalog entry.")
            return res, None
    return res, entry


def cmd_check(a) -> int:
    event = json.loads(Path(a.event).read_text(encoding="utf-8"))
    issue, repo = event["issue"], os.environ.get("GITHUB_REPOSITORY", a.repo)
    rules, root = load_rules(Path(a.root) / RULES_FILE), Path(a.root)
    h = rules["hub"]
    if h["submission_label"] not in [l["name"] for l in issue.get("labels", [])]:
        print("not a submission; nothing to check")
        return 0
    e, body_errors = issue_values(issue, rules)
    res, _ = validate_issue(e, body_errors, rules, load_catalogue(rules, root), issue["number"])
    upsert_comment(repo, issue["number"], report(res, "on submission"))
    ok = not res["errors"]
    set_label(repo, issue["number"], h["ready_label"] if ok else h["changes_label"],
              [h["changes_label"] if ok else h["ready_label"]])
    output(ok=str(ok).lower())
    return 0


def cmd_approve(a) -> int:
    event = json.loads(Path(a.event).read_text(encoding="utf-8"))
    issue, repo = event["issue"], os.environ.get("GITHUB_REPOSITORY", a.repo)
    rules, root = load_rules(Path(a.root) / RULES_FILE), Path(a.root)
    h, appr = rules["hub"], rules["approval"]
    sender = event["sender"]["login"]
    if (event.get("label") or {}).get("name") != h["approved_label"] or issue.get("state") != "open" or \
            h["submission_label"] not in [label["name"] for label in issue.get("labels", [])]:
        output(ok="false")
        return 0
    approvers = [x.lower() for x in appr["approvers"]]
    e, body_errors = issue_values(issue, rules)
    catalogue = load_catalogue(rules, root)
    target, _ = resolve_target(e, catalogue)
    owners = {issue["user"]["login"].lower(), e.get("owner", "").lower()}
    if target is not None:
        owners.update(owner.lstrip("@").lower() for owner in entry_strings(catalogue[target].get("owner")))
    refuse = None
    if sender.lower() not in approvers:
        refuse = f"@{sender} is not on the approval panel, so the approved label was removed. Approvers: " \
                 + ", ".join(f"@{x}" for x in appr["approvers"])
    elif not appr.get("allow_self_approval") and sender.lower() in owners:
        refuse = f"@{sender} submitted or owns this demo and cannot approve it; another panel member needs to."
    if refuse:
        set_label(repo, issue["number"], None, [h["approved_label"]])
        api("POST", f"repos/{repo}/issues/{issue['number']}/comments", {"body": f"### Approval refused\n{refuse}"})
        output(ok="false")
        return 0
    res, entry = validate_issue(e, body_errors, rules, catalogue, issue["number"], sender)
    if entry is None:
        set_label(repo, issue["number"], h["changes_label"], [h["approved_label"], h["ready_label"]])
        upsert_comment(repo, issue["number"], report(res, "at approval"))
        output(ok="false")
        return 0
    if target is None:
        catalogue.append(entry)
    else:
        catalogue[target] = entry
    p = root / h["catalogue_path"]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(catalogue, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    output(ok="true", id=entry["id"], operation="update" if target is not None else "add")
    return 0


# ---------- monthly reminder about stored decks and videos ----------
def stored_files(d: dict) -> list[str]:
    """Links to decks and videos stored on GitHub with the demo (SharePoint and Stream links are not checked)."""
    other = d.get("otherLinks", "")
    other = other if isinstance(other, list) else re.split(r"\s+", other or "")
    out = []
    for u in [d.get("deckUrl", ""), d.get("videoUrl", ""), *other]:
        if u and STORED_FILE.match(u) and u not in out:
            out.append(u)
    return out


def months_between(start: str, end: date) -> int:
    try:
        s = date.fromisoformat(start[:10])
    except ValueError:
        return 0
    return (end.year - s.year) * 12 + end.month - s.month - (end.day < s.day)


def reminder_issues(repo: str, label: str) -> list:
    items = api("GET", f"repos/{repo}/issues?labels={urllib.parse.quote(label)}&state=all&per_page=100") or []
    return [i for i in items if "pull_request" not in i]


def demo_of(issue: dict) -> str:
    m = re.search(r"hub-stale:([a-z0-9-]+)", issue.get("body") or "")
    return m.group(1) if m else ""


def reminder_body(d: dict, files: list[str], months: int, since: str) -> str:
    who = " ".join(f"@{x}" for x in (d.get("owner"), d.get("backupOwner")) if x)
    listing = "\n".join(f"- {u}" for u in files)
    return (f"<!-- hub-stale:{d.get('id', '')} -->\n{who}: the deck and demo video stored with **{d.get('name', '')}** "
            f"were last confirmed on {since[:10]}, more than {months} months ago.\n\n{listing}\n\n"
            "**Are they still current?**\n"
            "- If yes, reply **still current** and this closes.\n"
            "- If the demo has changed in a major way (a new flow, new products or a new architecture), open it in VS Code, "
            "run `/publish-demo` to update it (`publish.py submit --update`). The agent replaces the files, keeps the "
            "links working and replies **updated** here for you.\n\n"
            "If nobody replies within a month, the approval panel is asked to step in "
            "(for example, if the owner has moved on).")


def cmd_stale(a) -> int:
    repo = os.environ.get("GITHUB_REPOSITORY", a.repo)
    rules, root = load_rules(Path(a.root) / RULES_FILE), Path(a.root)
    label = rules["hub"].get("stale_label", "stale-files")
    months = rules["limits"].get("stale_after_months", 6)
    today = date.fromisoformat(a.today) if a.today else date.today()
    reminders = reminder_issues(repo, label)
    opened, escalated, ok = [], [], 0
    for d in load_catalogue(rules, root):
        files = [] if not isinstance(d, dict) or d.get("sample") else stored_files(d)
        if not files:
            continue
        mine = [i for i in reminders if demo_of(i) == d.get("id")]
        still_open = [i for i in mine if i.get("state") == "open"]
        if still_open:
            it = still_open[0]
            if months_between(it.get("created_at", ""), today) >= 1:
                comments = api("GET", f"repos/{repo}/issues/{it['number']}/comments?per_page=100") or []
                if not any(ESCALATED in (c.get("body") or "") for c in comments):
                    panel = " ".join(f"@{x}" for x in rules["approval"]["approvers"])
                    api("POST", f"repos/{repo}/issues/{it['number']}/comments", {"body": (
                        f"{ESCALATED}\nNo reply from the owner or backup owner in a month. {panel}: please check whether "
                        f"**{d.get('name', '')}** is still current, and reply **still current**, update it, or ask a "
                        "colleague to take it over.")})
                    escalated.append(f"#{it['number']} {d.get('name', '')}")
            continue
        confirmed = [(d.get("submission") or {}).get("approvedOn", "")] + [
            (i.get("closed_at") or "")[:10] for i in mine if i.get("state") == "closed"]
        since = max(c for c in confirmed if c) if any(confirmed) else ""
        if since and months_between(since, today) < months:
            ok += 1
            continue
        new = api("POST", f"repos/{repo}/issues", {"title": f"Check the stored deck and video: {d.get('name', '')}",
                                                    "body": reminder_body(d, files, months, since or "an unknown date"),
                                                    "labels": [label]})
        opened.append(f"#{(new or {}).get('number', '?')} {d.get('name', '')}")
    print(f"stored files up to date: {ok}; reminders opened: {len(opened)} {opened}; escalated: {len(escalated)} {escalated}")
    output(opened=len(opened), escalated=len(escalated))
    return 0


def cmd_stale_reply(a) -> int:
    event = json.loads(Path(a.event).read_text(encoding="utf-8"))
    issue, repo = event["issue"], os.environ.get("GITHUB_REPOSITORY", a.repo)
    rules, root = load_rules(Path(a.root) / RULES_FILE), Path(a.root)
    label = rules["hub"].get("stale_label", "stale-files")
    if issue.get("state") != "open" or label not in [l["name"] for l in issue.get("labels", [])]:
        return 0
    who = (event.get("comment") or {}).get("user", {}).get("login", "")
    text = ((event.get("comment") or {}).get("body") or "").lower()
    did = "updated" if re.search(r"\bupdated\b", text) else "still current" if "still current" in text else ""
    if not did:
        return 0
    d = next((x for x in load_catalogue(rules, root) if isinstance(x, dict) and x.get("id") == demo_of(issue)), {})
    allowed = {x.lower() for x in [d.get("owner", ""), d.get("backupOwner", ""), *rules["approval"]["approvers"]] if x}
    if who.lower() not in allowed:
        api("POST", f"repos/{repo}/issues/{issue['number']}/comments", {"body": (
            f"Thanks @{who}. Only the owner, the backup owner or an approver can confirm this, so it stays open.")})
        return 0
    months = rules["limits"].get("stale_after_months", 6)
    api("POST", f"repos/{repo}/issues/{issue['number']}/comments", {"body": (
        f"Confirmed as **{did}** by @{who} on {date.today().isoformat()}. The next reminder comes in {months} months.")})
    api("PATCH", f"repos/{repo}/issues/{issue['number']}", {"state": "closed", "state_reason": "completed"})
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="SG SE Solution Hub rules engine")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "approve", "stale-reply"):
        s = sub.add_parser(name)
        s.add_argument("--event", required=True)
        s.add_argument("--root", default=".")
        s.add_argument("--repo", default="")
    s = sub.add_parser("stale")
    s.add_argument("--root", default=".")
    s.add_argument("--repo", default="")
    s.add_argument("--today", default="", help="pretend today is this date (YYYY-MM-DD), for testing")
    a = ap.parse_args()
    return {"check": cmd_check, "approve": cmd_approve, "stale": cmd_stale, "stale-reply": cmd_stale_reply}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())

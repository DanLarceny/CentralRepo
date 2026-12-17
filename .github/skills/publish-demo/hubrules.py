#!/usr/bin/env python3
"""Shared rules engine for the SG SE Solution Hub.

One module, used in two places, so the same checks run everywhere:
  * on the SE's laptop, by publish.py (the /publish-demo agent), before the form is opened
  * in GitHub Actions, on every submission (check) and again when the approved label is added (approve)

All rules come from SUBMISSION-RULES.md (the toml block between the rules:start / rules:end markers).

Actions commands (run from the hub repository root):
  python3 .github/skills/publish-demo/hubrules.py check   --event "$GITHUB_EVENT_PATH"
  python3 .github/skills/publish-demo/hubrules.py approve --event "$GITHUB_EVENT_PATH"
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
    parts = re.split(r"^###\s+(.+?)\s*$", (body or "").replace("\r\n", "\n"), flags=re.M)
    by_label = {}
    for i in range(1, len(parts) - 1, 2):
        val = parts[i + 1].strip()
        by_label[parts[i].strip()] = "" if val == "_No response_" else val
    return {f["id"]: by_label.get(f["label"], "") for f in rules["fields"]}


def render_issue_body(values: dict, rules: dict) -> str:
    """The body GitHub would produce for these values (used by tests and previews)."""
    out = []
    for f in rules["fields"]:
        v = values.get(f["id"], "")
        if isinstance(v, list):
            v = ("\n" if f.get("kind") == "lines" else ", ").join(v)
        out.append(f"### {f['label']}\n\n{v.strip() if v and v.strip() else '_No response_'}\n")
    return "\n".join(out)


def normalise(raw: dict, rules: dict, author: str = "") -> dict:
    e: dict = {}
    for f in rules["fields"]:
        v = raw.get(f["id"], "")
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
    if not e.get("owner"):
        e["owner"] = author.lstrip("@")
    if not e.get("asset-type"):
        e["asset-type"] = rules["tagging"]["default_asset_type"]
    if e.get("repository"):
        e["repository"] = norm_repo(e["repository"])
    return e


# ---------- the checks ----------
def check(e: dict, rules: dict, catalogue: list, phase: str = "approve") -> dict:
    """Returns {'errors': [...], 'warnings': [...], 'notes': [...], 'derived': {...}} and canonicalises e in place."""
    errors, warnings, notes = [], [], []
    lim, tag = rules["limits"], rules["tagging"]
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

    at = canonical(e.get("asset-type", ""), tag["asset_types"])
    if at is None:
        errors.append(f"**Asset Type** '{e.get('asset-type')}' is not one of: {', '.join(tag['asset_types'])}."
                      + suggest(e.get("asset-type", ""), tag["asset_types"]))
    else:
        e["asset-type"] = at

    if not e.get("owner"):
        errors.append("**Demo Owner** is missing.")
    if e.get("owner") and e.get("backup-owner") and e["owner"].lower() == e["backup-owner"].lower():
        errors.append("**Backup Owner** must be a different person from the Demo Owner.")

    demo_id = slug(e.get("demo-name", ""))
    for d in catalogue:
        if demo_id and d.get("id") == demo_id:
            errors.append(f"A demo called '{d.get('name')}' is already in the catalogue; choose another name.")
        known = {norm_repo(u).lower() for u in [d.get("repositoryUrl", ""), *d.get("repositoryUrls", [])] if u}
        if e.get("repository") and e["repository"].lower() in known:
            errors.append(f"This repository is already in the catalogue as '{d.get('name')}'.")

    proj = e.get("project", "")
    if proj:
        existing = {d.get("project", ""): d for d in catalogue if d.get("project")}
        c = canonical(proj, existing)
        if c:
            e["project"] = c
            notes.append(f"Joins the existing project **{c}** (owner {existing[c].get('owner', '?')}).")
        else:
            notes.append(f"Starts a new project **{proj}**; {e.get('owner') or 'the submitter'} owns it.")
    return {"errors": errors, "warnings": warnings, "notes": notes,
            "derived": {"id": demo_id, "solution_areas": areas}}


def to_entry(e: dict, res: dict, issue: int | None = None, approver: str = "") -> dict:
    """Catalogue entry. Brendan's original keys first (older pages read them), then the agreed names
    (Ai Ying's page names where both sides had the field, ours where only we had it)."""
    search_tags = split_list([*e.get("products", []), *e.get("industries", []), e.get("pod", ""),
                              e.get("project", ""), *e.get("scenarios", []), *e.get("tags", [])])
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


def prefill_url(values: dict, rules: dict) -> str:
    """Link that opens the hub's form with these values already filled in."""
    q = [("template", rules["hub"]["form_template"]), ("title", f"Demo Submission: {values.get('demo-name', '')}")]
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


def cmd_check(a) -> int:
    event = json.loads(Path(a.event).read_text(encoding="utf-8"))
    issue, repo = event["issue"], os.environ.get("GITHUB_REPOSITORY", a.repo)
    rules, root = load_rules(Path(a.root) / RULES_FILE), Path(a.root)
    h = rules["hub"]
    if h["submission_label"] not in [l["name"] for l in issue.get("labels", [])]:
        print("not a submission; nothing to check")
        return 0
    e = normalise(parse_issue_body(issue.get("body", ""), rules), rules, issue["user"]["login"])
    res = check(e, rules, load_catalogue(rules, root))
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
    if (event.get("label") or {}).get("name") != h["approved_label"]:
        output(ok="false")
        return 0
    approvers = [x.lower() for x in appr["approvers"]]
    e = normalise(parse_issue_body(issue.get("body", ""), rules), rules, issue["user"]["login"])
    refuse = None
    if sender.lower() not in approvers:
        refuse = f"@{sender} is not on the approval panel, so the approved label was removed. Approvers: " \
                 + ", ".join(f"@{x}" for x in appr["approvers"])
    elif not appr.get("allow_self_approval") and sender.lower() in {issue["user"]["login"].lower(), e.get("owner", "").lower()}:
        refuse = f"@{sender} submitted or owns this demo and cannot approve it; another panel member needs to."
    if refuse:
        set_label(repo, issue["number"], None, [h["approved_label"]])
        api("POST", f"repos/{repo}/issues/{issue['number']}/comments", {"body": f"### Approval refused\n{refuse}"})
        output(ok="false")
        return 0
    catalogue = load_catalogue(rules, root)
    res = check(e, rules, catalogue)
    if res["errors"]:
        set_label(repo, issue["number"], h["changes_label"], [h["approved_label"], h["ready_label"]])
        upsert_comment(repo, issue["number"], report(res, "at approval"))
        output(ok="false")
        return 0
    entry = to_entry(e, res, issue["number"], sender)
    catalogue.append(entry)
    p = root / h["catalogue_path"]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(catalogue, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    output(ok="true", id=entry["id"], name=entry["name"].replace("\n", " "))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="SG SE Solution Hub rules engine")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "approve"):
        s = sub.add_parser(name)
        s.add_argument("--event", required=True)
        s.add_argument("--root", default=".")
        s.add_argument("--repo", default="")
    a = ap.parse_args()
    return {"check": cmd_check, "approve": cmd_approve}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())

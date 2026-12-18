---
name: publish-demo
description: Prepare and submit a demo, solution accelerator, deck or video to the SG SE Solution Hub. Reads the code, drafts every field of the hub's submission form, checks for secrets, makes an org copy of private or laptop code, then opens the form already filled in. Use when an SE says publish, submit, share or add my demo to the hub.
argument-hint: "[demo folder or GitHub link; default: this folder]"
---

# Publish a demo to the SG SE Solution Hub

Goal: **one review table, one reply, one command, one click.** Do not ask questions one at a time.
The rules (allowed values, word limits, required fields) are in [SUBMISSION-RULES.md](./SUBMISSION-RULES.md);
the script refreshes that file from the hub every run, so always use the values the plan prints.

Run the script with `py` on Windows (`python3` elsewhere), using this skill's folder:
`py "$HOME/.copilot/skills/publish-demo/publish.py" <command>`

The first time, tell the SE once: *"When VS Code asks to run the publish script, choose **Always Allow** for this
command so it doesn't ask again."* Never use bypass or autopilot modes.

## 1. Defaults (first time only)

If the plan says no defaults are saved, ask ONE question: their alias, a backup colleague's alias, and their usual pod
(FSI, GLC or Central Government). Then run `setup --alias <a> --backup <b> --pod <pod>`.

## 2. Plan

Run `plan <source>`, where source is the folder the SE named, a GitHub link, or `.` for the open folder.
Read its output, then read the README, the dependency files and the main code yourself.

**Decks and videos.** If the plan's DECKS AND VIDEOS section says none were found, ask this one question
before drafting the table: *"Do you have a deck or demo video to include? Give me the file path and I'll store it with the demo (decks up to
20 MB, videos up to 50 MB), or paste a SharePoint or Stream link."* Then run `plan <source> --media "<path>"` (repeat
`--media` for each file) so the sizes are checked and the slide text is read. Links go straight into row 13.
Read every DECK TEXT line: list any customer names, customer data or confidential numbers you see under SE TO CONFIRM.
If the plan says NO CODE FOUND (the SE only has a deck or video), ask them to make a new empty folder for it and run from
there; never run on Downloads or Desktop.

## 3. Draft and confirm in ONE message

Show one numbered table and nothing else above it except a one-line summary of where the code lives and what will happen
(the plan's WHERE IT LIVES line, in plain words):

| # | Field | Proposed value |
|---|---|---|
| 1 | Demo Name | ... |
| 2 | Project | an EXISTING PROJECTS name if this is part of one, else a new name |
| 3 | Solution Summary | what the demo does and what someone sees when they run it, **50 words or fewer** (see "Writing rows 3 to 5") |
| 4 | Business Use Case | optional: customer problem and outcome, **50 words or fewer**, no customer names |
| 5 | Business Impact | optional: always leave blank and ask the SE (see "Writing rows 3 to 5") |
| 6 | Pod | the SE's usual pod unless the code clearly says otherwise |
| 7 | Industries | from that pod's list, or Cross-industry |
| 8 | Products | 1 to 5, from the PRODUCT HINTS plus your own reading; say which files point to each. Solution Area is worked out from these, so never ask for it |
| 9 | Business Scenarios | 1 to 3 short scenario tags, e.g. claims triage, knowledge search |
| 10 | Asset Type | usually Demo |
| 11 | Demo Owner / Backup Owner | from YOUR DEFAULTS |
| 12 | Deployment | Deployment Guide URL (the README section, e.g. `...#deployment`), Deployment Instructions (**50 words or fewer**) and Prerequisites (one per line), only from what the README says; blank if it says nothing |
| 13 | Deck, video, links and contributors | STORE lines: say "stored with the demo, link filled in automatically"; otherwise SharePoint/Stream links the SE gave or the README has. TOO BIG lines: ask for a link. Contributors from PEOPLE IN THE GIT HISTORY if it is a team project |

Count the words in rows 3, 4 and 12 yourself before showing them.

**Writing rows 3 to 5.** These appear on the hub page, so write them for an SE deciding whether to reuse the demo:
- Row 3 is what the demo does: the flow or screens, what goes in and what comes out, and the main products doing
  the work. Row 4 is the customer's problem and the outcome, in business words. Present tense, plain words, no marketing.
- Never review, rate or critique the code in either row (no "only contains", "does not yet", "basic", "well built").
  If the code looks incomplete or is only a starter, say so as an SE TO CONFIRM line under the table, not in the summary.
- If you cannot tell what the demo does from the code and README, leave row 3 blank and ask the SE for one sentence.
- Bad: "The repository currently contains a short README and SDK imports only."
  Good: "Classifies an incoming insurance claim, drafts a summary for the handler and routes it to the right queue, using Foundry for reasoning and Azure AI Search over past claims."
- Row 5: never write a business impact yourself and never invent a metric. Show it blank and add an SE TO CONFIRM
  line: "Any real result to add as Business Impact (optional, 50 words or fewer)?"

Under the table, list every line from
MUST FIX (these block submission: the SE must fix them first) and SE TO CONFIRM (replying yes confirms them).
End with exactly: **"Reply yes to submit, or reply with changes (e.g. `5 GLC, 7 Fabric`)."**

If the SE replies with changes, apply them and show only the changed rows, with the same closing line.

## 4. Submit

When the SE replies yes, write the values file named in the plan's last line, using the field ids from
SUBMISSION-RULES.md as keys, for example:

```toml
demo-name = "Multi-cloud SRE agent"
project = "Multi-cloud SRE"
description = "..."
use-case = "..."
pod = "FSI"
industries = ["Banking"]
products = ["Foundry", "AKS"]
scenarios = ["Incident triage"]
asset-type = "Demo"
deployment-url = "https://github.com/.../#deployment"
deployment-instructions = "..."
prerequisites = ["Azure subscription with Foundry access", "Python 3.11"]
video = "https://..."
presentation = "https://..."
other-links = "https://..."
contributors = ["colleague_microsoft"]
media = ['C:\Users\alias\Downloads\pitch.pptx', 'demo\walkthrough.mp4']   # files to store; leave video/presentation out for these
```

Use single quotes for Windows paths. Leave `presentation` and `video` out when the files are in `media`: the script
fills them with links to the stored copies.

Then run ONE command: `submit <source>` (add `--ack-warnings` only if the SE confirmed SE TO CONFIRM lines).
The script checks the same rules the hub checks, makes the org copy if needed, and opens the pre-filled form.
Tell the SE: **"The form is open in your browser with everything filled in. Check it, tick the ownership box at the bottom and click Submit. The hub's
check will comment within a minute, then a panel member approves it."**
If the script STOPPED, explain the reason in plain words and what to change; never work around a secrets block.
If the plan shows SNAPSHOT PROBLEM, or the script stops because snapshots point at someone else's personal account,
never ask the SE which organization to use: tell them the exact `setup --org <their username>` command the script printed
(a public test copy in their own account), run it once they agree, then submit again.

## Updating later

At the next good checkpoint of a snapshot demo, run `submit <source> --update`: it pushes newer files to the
same org copy, and the hub link keeps working. It replaces stored decks and videos too, says which ones CHANGED,
keeps the same links, and replies **updated** on the hub's reminder if there is one. For linked org repositories the
SE commits and pushes changes themselves, then replies **updated** on the reminder.

When you store decks or videos, tell the SE once: *"They're stored with the demo, with a note in hub-files/README.md.
If the demo changes in a major way, run /publish-demo again to update them. The hub sends you a reminder if they're
more than 6 months old."*

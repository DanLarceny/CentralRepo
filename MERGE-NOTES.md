# Merge notes: publish agent + Brendan's CentralRepo (v4.4)

For Brendan, Jana and Alvin. Delete this file once the hub is live in mcaps-microsoft.

## The plan

1. **Now:** this pull request into Brendan's CentralRepo, so his repo has the combined version (his form, approval
   label and page, plus the agent and the checks).
2. **Next:** the same files move to the hub repository in mcaps-microsoft, through a pull request opened there with a
   work account. Work (EMU) accounts cannot submit to repositories outside the enterprise, so SEs can only use the hub
   once it is in mcaps.

## What this pull request changes

| File | New or changed | What it does |
|---|---|---|
| `index.html` | changed | Renamed to SG SE Solution Hub. Filters for pod, industry (follows the pod), product, solution area and type, built from the catalogue. Cards lead with the solution summary; the business use case and impact sit under "Business story". Owner, backup owner, scenarios, and deck, deployment, video and extra links shown. A "Submit a demo" button. Filters saved in the address so a view can be shared. Only http(s) links are shown. Older entries still display. |
| `.github/ISSUE_TEMPLATE/submit-demo.yml` | replaces Brendan's | 21 text fields from the rulebook, including Ai Ying's (scenarios, business impact, deck, deployment guide and steps, prerequisites), plus her ownership tick box. Only the first 5 fields and the tick are needed to submit. Text fields so the agent can fill them in (a link cannot pre-select a dropdown). Allowed values are in each field's hint. Solution area is not asked: it is worked out from the products. |
| `SUBMISSION-RULES.md` | new | The single rulebook: fields, word limits, pods, industries, products, approvers, hub settings. Prose for people, a toml block for the tools. |
| `.github/workflows/check-submission.yml` | new | Checks every submission and edit; one checklist comment kept up to date; labels `ready-for-review` or `needs-changes`. Spelling and capitals don't need to be exact, and near misses get a "did you mean" suggestion. |
| `.github/workflows/add-approved-demo.yml` | replaces Brendan's | His approval flow, plus: only listed approvers count, no approving your own, rules re-checked at approval, falls back to a pull request if `main` is protected. |
| `.github/skills/publish-demo/` | new | The `/publish-demo` agent for VS Code: reads the code, drafts every field, checks for secrets, makes an org copy of private or laptop code, opens the form filled in. `hubrules.py` is the rules engine used by both the agent and the workflows. |
| `.github/agentic-drafts/*.md` | new, inactive | Drafts of an AI check and weekly upkeep, for Jana. GitHub does not run them. |
| `README.md` | replaces Brendan's | How to browse, two ways to submit, install steps, how it works, credits. |

**Catalogue:** `catalog/demos.json` is not changed by this pull request. New entries keep Brendan's keys
(`id, name, description, solutionArea, repositoryUrl, videoUrl, tags, owner`), add Ai Ying's names where both
designs had the field (`solutionAreas, productsAndServices, scenarios, businessUseCase, businessImpact,
repositoryUrls, deckUrl, deploymentUrl, deploymentInstructions, prerequisites, contributors`) and ours where only
we had it (`pod, industries, project, assetType, backupOwner, otherLinks, submission`).

## Decided with Ai Ying (17 December)

| Topic | Decision |
|---|---|
| Dropdowns or agent pre-fill | Agent pre-fill. Every field is text, because a link cannot pre-select a dropdown. Hints list the allowed values and spelling is forgiven. |
| Pods | Three: FSI, GLC, Central Government. No Public Sector. |
| Solution areas | Ai Ying's seven (Data and AI, Apps and AI, Security, Modern Work, Azure, Developer, Other), **Alvin to make the final call**. Never typed: each product maps to one area in the rules file (draft mapping below). |
| Her extra fields | All kept, as agreed between Khairul and Ai Ying. Business Scenarios needed before approval; the rest optional. |
| Word limits | 50 words or fewer for every text field: Solution Summary, Business Use Case, Business Impact, Deployment Instructions. |
| Solution Summary | Same field as Description (catalogue key `description`). Needed to submit. |
| Business Use Case, Business Impact | Optional. The agent drafts the use case but never writes the impact or invents a metric. |
| Backup Owner | Stays required until the team discusses it again. |
| Catalogue names | Hers where both had the field; ours where only we had it. Pod is `pod` (not `industry`), and `industries` is the sub-list (Banking, Insurance...). |
| Hub name | **SG SE Solution Hub** everywhere (page title, form, README, bot comments). Not "SG STU Community". |
| Order | This pull request first; then Ai Ying's page on top (see below). |

Draft product to solution area mapping (one line each in the rules file, easy to change): Data and AI = Foundry,
Azure AI Search, Fabric, Azure SQL, Cosmos DB. Apps and AI = Copilot Studio, Dynamics 365, Power Platform, AKS,
Azure Functions, App Service. Security = Sentinel, Defender, Entra, Purview. Modern Work = Microsoft 365 Copilot.
Developer = GitHub Copilot. Azure and Other have no products yet.

## For the page redesign (Ai Ying)

Her page (`index.html`, `app.js`, `styles.css`) replaces ours once this is merged. What it needs to change:

1. **Drop her changes to `submit-demo.yml` and `add-approved-demo.yml`.** Her fields are now in the rules file,
   form, check and approval here, so those two files come from this pull request.
2. **Pod colour:** read `pod` instead of `industry`, and remove Public Sector (three pods: FSI, GLC, Central
   Government). `industries` is the sub-list (Banking, Insurance...) and can be an extra filter.
3. **Be forgiving when loading.** Don't stop the whole catalogue for one entry: show a missing or unknown pod,
   solution area or field as "Not specified". Older entries only have Brendan's eight keys.
4. **Keep reading her names** (unchanged): `solutionAreas, productsAndServices, scenarios, businessUseCase,
   businessImpact, repositoryUrls, deckUrl, deploymentUrl, deploymentInstructions, prerequisites, contributors`.
   Fall back to `products` and `useCase` for entries written before this change.
5. **Show ours too:** `backupOwner` next to the owner, `project` (several repositories can share one), `assetType`
   (Demo, Solution accelerator, Deck, Video, Document) as a filter, and `otherLinks`.
6. **Keep** her `escapeHTML` and `safeURL`, building filter options from the catalogue, and a Submit button that
   opens `https://github.com/<owner>/<repo>/issues/new?template=submit-demo.yml`.
7. **Name:** use **SG SE Solution Hub** in the page title, header and text, instead of "SG STU Community".
8. **README:** merge her local preview and catalogue field notes into this README, keeping the SG SE Solution Hub title.

No other file needs to change for the redesign: the form, workflows, agent and rules don't read the page.

## Settings to change after merging (in `SUBMISSION-RULES.md`, rules block)

| Setting | In this pull request | For Brendan's repo | For mcaps |
|---|---|---|---|
| `repo` | `mcaps-microsoft/sg-se-solution-hub` | `DanLarceny/CentralRepo` | the final hub name |
| `org` | `mcaps-microsoft` | `DanLarceny` (snapshots won't work on a personal account) | `mcaps-microsoft` |
| `approvers` | placeholders, so every approval is refused | testers' personal handles | the SE leads and SE manager |
| `allow_self_approval` | `false` | `true` only if testing alone | Alvin to decide |

Repository settings: Issues on; Actions → General → Workflow permissions **Read and write** and **Allow GitHub
Actions to create and approve pull requests**; Pages from `main`, root; labels `demo-submission`, `approved`,
`ready-for-review`, `needs-changes`.

## Tested so far (personal copy, khaiprograms/CentralRepo, December 2026)

| Test | Result |
|---|---|
| Form by hand, 5 fields only | Passed: checklist comment, `needs-changes` |
| Edit the submission to complete it | Passed: comment updated, `ready-for-review` |
| A submission that breaks the rules | Passed: errors listed, near misses suggested |
| Approve | Passed: entry added to the catalogue, issue closed, card on the page |
| `/publish-demo` on a public repository | Passed: form opened filled in, submitted, approved |
| Dropdown fields filled in by link | Not possible: GitHub only fills text fields from a link, so every field stays text |
| Ai Ying's fields added (v4.4), simulated end to end | Passed on a local copy: agent fills every field, check, approval rules and catalogue entry with the agreed names; page shows old and new entries. Not yet run on GitHub. |

**Not tested yet** (needs an organisation in our enterprise): snapshots of private or laptop code into internal
repositories, giving the leads team admin on each demo, refusing self-approval with two real approvers, work accounts.

## Mentor test (in mcaps, before 8 January)

| # | Run | Expect |
|---|---|---|
| 1 | Submit by hand, 5 fields only | Checklist comment; `needs-changes`. Edit to finish it: `ready-for-review`. |
| 2 | `/publish-demo` on a laptop folder | New `sgse-<pod>-<name>` internal repo with one commit; form opens filled in; `ready-for-review`. |
| 3 | `/publish-demo` on a private repo | Snapshot repo created; your own repo and its collaborators unchanged. |
| 4 | Approve your own submission | Label removed, "Approval refused" comment. |
| 5 | A panel member approves | Entry added, issue closed, card appears and is found by the pod and product filters. |

Record for each: minutes taken, replies and clicks, anything that stopped, and whether every field arrived in the form.

## Known limits and choices to confirm

1. **AI edits do not re-trigger the check.** Fields filled in by the AI check are checked again at approval.
2. **Self-approval is off.** One setting; Alvin to decide.
3. **Approvers are a list of handles** in the rulebook, changed through a reviewed pull request.
4. **Snapshots have no history**, by design. The SE pushes a newer one with `submit --update`.
5. **Pre-filled links** are capped at 8,000 characters; long optional fields are dropped first and the SE pastes them.
6. **Repos on a personal GitHub account:** public ones can be linked; private ones are cloned to the laptop and submitted as laptop code.

## Questions for Jana

1. The hub's final name in mcaps-microsoft.
2. Are Actions, Pages and "Allow GitHub Actions to create pull requests" allowed there?
3. Can the Actions bot bypass protection on `main`, so approvals don't need a second pull request approval?
4. Can SEs create internal repositories in mcaps themselves (the snapshot step needs it)?
5. For the AI drafts: is org-billed Copilot allowed, and what access lets a workflow read the submitted repositories?

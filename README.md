# SG SE Solution Hub

Demos, solution accelerators, decks and videos built by Singapore SEs, in one searchable place.
The code stays in each demo's own repository; this hub holds the catalogue, the search page and the rules.

**Browse:** the hub page (GitHub Pages for this repository). Search, or filter by pod, industry, product, solution area and type. Filtered views can be shared as links, for example `?pod=FSI&product=Foundry`.

## Submit something

| Your situation | What to do | Effort |
|---|---|---|
| The code is already in an org repository, or a public one | **New issue → Submit a demo or solution.** Fill in the first five fields: name, project, solution summary (50 words or fewer), repository link, backup owner. Tick the ownership box at the bottom. | 2 minutes |
| You use VS Code with GitHub Copilot, or the code is private or only on your laptop | Run **`/publish-demo`** in Copilot Chat in your demo's folder. It reads the code, drafts everything, makes an org copy if needed and opens the form already filled in. You check one table and click Submit. | 5 minutes |

Then: the automatic check comments within a minute (ready for review, or what to fix). A panel member approves it,
and it appears on the hub page.

All the rules (fields, word limits, allowed tags, where code must live) are in [SUBMISSION-RULES.md](SUBMISSION-RULES.md).

### Install /publish-demo once (Windows, PowerShell)

Needs Git, Python 3.11+ and the GitHub CLI (`winget install GitHub.cli`, then `gh auth login` with your work account).

```powershell
gh repo clone DanLarceny/CentralRepo "$env:TEMP\sg-se-hub" -- --depth 1
New-Item -ItemType Directory -Force "$HOME\.copilot\skills" | Out-Null
Copy-Item -Recurse -Force "$env:TEMP\sg-se-hub\.github\skills\publish-demo" "$HOME\.copilot\skills\"
Copy-Item -Force "$env:TEMP\sg-se-hub\SUBMISSION-RULES.md" "$HOME\.copilot\skills\publish-demo\"
```

Open your demo's folder in VS Code, start a new Copilot Chat in Agent mode and type `/publish-demo`.
To get the newest version later, ask Copilot to run the skill's `update` command.

## How it works

1. **Submit:** the form (by hand, or pre-filled by `/publish-demo`).
2. **Automatic check:** `.github/workflows/check-submission.yml` runs the rules in SUBMISSION-RULES.md and labels the submission `ready-for-review` or `needs-changes`.
3. **Approve:** a panel member adds the `approved` label. `.github/workflows/add-approved-demo.yml` checks they are on the panel (and not the owner), re-runs the rules, and adds the entry to `catalog/demos.json`.
4. **Browse:** `index.html` reads `catalog/demos.json` and builds the filters from what is in it, so new products or industries appear without editing the page.

The same rules engine (`.github/skills/publish-demo/hubrules.py`) runs on the SE's laptop and in GitHub, so a submission
that passes locally passes in the hub.

## Contributing to the hub itself

Changes to the page, the workflows or the rules go through a pull request approved by the panel
(the SE leads), with the SE manager as final authority.

## Local page preview

The redesigned page uses `index.html`, `styles.css`, `theme.js` and `app.js`, with no build step
or runtime dependencies. From the repository folder, run:

```powershell
python -m http.server 8000 --bind 127.0.0.1
```

Open http://127.0.0.1:8000/. Opening `index.html` directly with `file://`
cannot fetch the catalogue.

The page keeps its Singapore skyline banner, collapsible left filter rail,
right demo-assistant preview and illustrated demo cards, with blue/purple accents
throughout both themes and a soft grey banner in light mode.
The assistant is a UI preview, not a connected AI service; messages stay in page
memory. Filters and search are saved in the address, including multiple selected
values, so a view can be shared.

The sun/moon button in the navigation switches between light and dark mode. Light
mode is the default; the choice is saved in this browser when local storage is
available, and restored before the page is painted.
Cards keep the same illustrated header, hover animation and content layout in both
themes; switching modes changes their palette, not their features.

Dropdown choices open as floating menus; long lists scroll independently without
expanding the filter rail. Active selections and catalogue notices appear above the
results. The rails and card grid adapt to narrower screens.

The banner uses an inline SVG Marina Bay Sands-inspired skyline with subtle
animated lights and bay reflections. The pause button stops the motion;
reduced-motion preferences show a still illustration. Light mode keeps a white
page, near-white banner and side panels, and light pod-coloured card headers.
Cards show compact summaries, an owner and backup owner, pod and resource indicators.
Open **View details** for the complete summary, project metadata, product list,
business story, ownership information and resource links.

## Catalogue fields used by the page

The approval workflow and [SUBMISSION-RULES.md](SUBMISSION-RULES.md) own the submission
schema; the page only reads `catalog/demos.json`.

| Fields | Page behaviour |
|---|---|
| `name`, `description`, `owner` | Card title, solution summary and primary owner |
| `pod` | Pod filter and card colour: FSI blue, Central Government red, GLC yellow |
| `industries` | Industry filter; choices follow the selected pods |
| `solutionAreas`, `solutionArea` | Area badges and filters; the list takes precedence, with the older single value as a fallback |
| `productsAndServices`, `products`, `tags` | Product/topic filter and search; `products` is the fallback for older entries |
| `scenarios` | Business scenario filter and search |
| `businessUseCase`, `useCase`, `businessImpact` | Business story in project details and search; `useCase` is the older fallback |
| `backupOwner`, `project`, `assetType` | Ownership and project details; asset type is also filterable |
| `repositoryUrls`, `repositoryUrl`, `videoUrl`, `deckUrl`, `deploymentUrl` | HTTP(S)-only resource links |
| `deploymentInstructions`, `prerequisites`, `contributors` | Project details |
| `otherLinks` | Additional HTTP(S) resource URLs separated by whitespace, or an array of URLs |
| `submission.approvedOn` | Most recently approved entries appear first in catalogue order |
| `sample` | Identifies fictional preview entries and placeholder resource links |

Filter options come from catalogue entries. Selections match any value within a
category, all selected categories together, and all selected resource types. Search
matches every word across project information. The page accepts the original eight-field
entries and newer entries together. Missing or unknown pods, solution areas and asset
types show **Not specified**, with neutral card colours for unknown pods. Incomplete
objects do not stop the collection; invalid non-object entries are skipped with a
visible notice and a browser-console warning.

The three original catalogue entries are unchanged. Seven additional entries are
explicitly marked as fictional samples, with `example.com` placeholder resources.
Their pod assignments are illustrative; real entries are never classified by inference.

## Credits

Built in 2026 by the Singapore SE interns Ai Ying How, Brendan Tan, Tron Ng and Khairul Nizam, with Jana Lee, Alvin Tai and Prakash Sawant.

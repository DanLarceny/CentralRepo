# SG SE Solution Hub

Demos, solution accelerators, decks and videos built by Singapore SEs, in one searchable place.
The code stays in each demo's own repository; this hub holds the catalogue, the search page and the rules.

**Browse:** the hub page (GitHub Pages for this repository). Search, or filter by pod, industry, product, solution area and type. Filtered views can be shared as links, for example `?pod=FSI&product=Foundry`.

## Submit something

| Your situation | What to do | Effort |
|---|---|---|
| The code is already in an org repository, or a public one | On the hub, select **Share a demo**, fill in the five required details and review. Select **Continue to GitHub**, verify the prefill, tick ownership confirmation and submit. You can also use **New issue → Submit or edit a demo** on GitHub. | 2 minutes |
| You need to correct an existing demo | Select **Edit demo** on its card, review the prefilled values, then continue to GitHub and submit a suggested update. The original entry remains published until approval. | 2 minutes |
| You use VS Code with GitHub Copilot, or the code is private or only on your laptop | Run **`/publish-demo`** in Copilot Chat in your demo's folder. It drafts the submission, asks for separate confirmation before any copy or upload, and opens the prefilled GitHub form for you to review and submit. | 5 minutes |

Then: the automatic check comments within a minute (ready for review, or what to fix). A panel member approves it,
and it appears on the hub page.

The website suggests existing projects and scenarios from real catalog entries; you can also enter new ones.
Use the pickers for Pod, Asset Type, Industries and up to five Products. If a saved industry is not
available for the selected Pod, it stays visible until you remove or replace it. Cross-industry is always available.

All the rules (fields, word limits, allowed tags, where code must live) are in [SUBMISSION-RULES.md](SUBMISSION-RULES.md).

### Install /publish-demo once (Windows, PowerShell)

Needs Git, Python 3.11+ and the GitHub CLI (`winget install GitHub.cli`, then `gh auth login` with your work account).

1. Once the release is available, go to this repository's **Releases** section and download `publish-demo-v4.6.zip` from the **v4.6** release's **Assets**. Do not download GitHub's auto-generated **Source code** archive.
2. Create `$HOME\.copilot\skills\` if it doesn't exist, then extract the ZIP's top-level `publish-demo` folder into it. Check that `SKILL.md` is at `$HOME\.copilot\skills\publish-demo\SKILL.md`. Don't nest another folder between `skills` and `publish-demo`, or extract into an existing `publish-demo` folder and end up with `publish-demo\publish-demo`.

The v4.6 bundle is for the pilot: its bundled rules point to the pilot hub (`DanLarceny/CentralRepo`), not a production hub.

To refresh later, download the latest `publish-demo` release bundle and extract it to the same `skills` directory, replacing the bundled files. Keep your saved defaults (`$HOME\.sg-se-hub.toml` by default); they are stored separately and do not need to be reset.

### Run /publish-demo and review

1. Open your own demo folder in VS Code, start a new Copilot Chat in Agent mode and type `/publish-demo`.
2. Before any copy or upload, review what will be copied, the exact destination and who can see it. Give separate confirmation only if those details are right.
3. In the prefilled GitHub form, review and edit the fields, tick the ownership box and click **Submit** yourself.

## How it works

1. **Submit:** the GitHub form (filled by hand or prefilled by the website or `/publish-demo`).
2. **Automatic check:** `.github/workflows/check-submission.yml` runs the rules in SUBMISSION-RULES.md and labels the submission `ready-for-review` or `needs-changes`.
3. **Approve:** a panel member adds the `approved` label. `.github/workflows/add-approved-demo.yml` verifies the approver against the panel and self-approval policy, re-runs the rules, and adds or updates the entry in `catalog/demos.json`. Edits use the original ID, not the proposed name.
4. **Browse:** `index.html` reads `catalog/demos.json` and builds the filters from what is in it, so new products or industries appear without editing the page.

The same rules engine (`.github/skills/publish-demo/hubrules.py`) runs on the SE's laptop and in GitHub, so a submission
that passes locally passes in the hub.

### Hosting the form on a fork

The website uses the project repository on `https://<owner>.github.io/<repository>/`. On localhost or
a custom domain it uses the `hub-submission-repository` meta tag in `index.html` (currently
`gnnnort/CentralRepo`). It displays the destination before handing off to GitHub. It does not poll the
GitHub API, authenticate, upload files or update the catalog. Verify the prefill in GitHub before submitting.

The updated issue template and workflows must be on the target repository's default branch for the
handoff to work end to end. Enable issues and Actions and create `demo-submission`, `approved`,
`ready-for-review` and `needs-changes` there. Publishing the website requires enabling Pages. A
protected `main` also requires allowing the workflow to open its fallback pull request. Review the
copied panel list and test-only self-approval setting in `SUBMISSION-RULES.md` before going live:
this feature does not change them. The `/publish-demo` skill still uses its existing hub configuration,
independently of the website's destination.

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

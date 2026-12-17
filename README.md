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
gh repo clone mcaps-microsoft/sg-se-solution-hub "$env:TEMP\sg-se-hub" -- --depth 1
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

## Credits

Built in 2026 by the Singapore SE interns Ai Ying How, Brendan Tan, Tron Ng and Khairul Nizam, with Jana Lee, Alvin Tai and Prakash Sawant.

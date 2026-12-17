# Submission rules: SG SE Solution Hub

This one file holds every rule for putting a demo, solution accelerator, deck or video into the hub.
Everything reads it: the submission form, the `/publish-demo` agent in VS Code, the automatic check
on each submission and (once approved) the AI check. To change a rule, edit this file in a pull request
that a panel member approves. The tool-readable part is the block at the end; the prose above it says
the same thing in plain words.

## If you are using Copilot without the publish-demo skill

Open your demo's folder in VS Code, attach this file to Copilot Chat in Agent mode and type:
*"Follow SUBMISSION-RULES.md to prepare my hub submission."* Copilot should then:

1. Read the README, the dependency files (requirements.txt, package.json, *.csproj, bicep/terraform) and the main code.
2. Draft every field in the table below, using only the allowed values in the rules block.
3. Show the draft as one numbered table and ask once: "Reply yes, or reply with changes (e.g. `5 Fabric`)".
4. Check the code for secrets, customer names and customer data, and list anything it finds.
5. Build the pre-filled form link described under "Pre-filled form link" and give it to you to open and submit.

The skill does the same thing, plus a scripted secrets scan and the one-off copy into the org, so prefer it when you can.

## What every submission needs

| Field | Needed to submit | Needed before approval | Usually filled by |
|---|---|---|---|
| Demo Name | yes | yes | SE (agent suggests) |
| Project | yes | yes | SE: reuse an existing project's exact name to group with it |
| Business Use Case | yes | yes | SE (agent drafts), **50 words or fewer**, one paragraph |
| GitHub Repository | yes | yes | agent or SE |
| Backup Owner | yes | yes | SE: a colleague who can look after it if you move on |
| Description | no | yes | agent: what the demo shows, 80 words or fewer |
| Pod | no | yes | agent from your saved defaults: FSI, GLC or Central Government |
| Industries | no | yes | agent: from the pod's list, or Cross-industry |
| Products | no | yes | agent from the code: 1 to 5 from the product list |
| Solution Area | no | no | worked out from the products; anything typed here is replaced |
| Asset Type, Tags, Demo Video, Other Links, Contributors, Demo Owner | no | no | optional; Demo Owner defaults to whoever submits |

## Writing rules

- **Business use case:** the customer problem and the outcome, in 50 words or fewer, no customer names.
- **Description:** what the demo does and what someone will see when they run it, in 80 words or fewer. Describe it; don't review it.
- No customer names, logos, data or screenshots of customer systems. Use made-up sample data.
- No secrets: keys, connection strings, tokens, passwords or .env files.

## Where the code must live

| Your code is... | What happens |
|---|---|
| in an org repository in the hub's org | linked as it is; the backup owner (and maintainers team, once it exists) become admins |
| in a **public** repository on your own account | linked as it is; you are responsible for keeping it there |
| in a **private** personal repository, or only on your laptop | a one-off **snapshot** of the current files is pushed to a new internal org repository named `<prefix>-<pod>-<name>`. Your own repository is not changed, so customer collaborators keep their access. Run the agent again at your next good checkpoint to push a newer snapshot. |

The snapshot is a single commit of the current files, with no history, so old commits that once held a key are not copied.

**Videos and decks:** keep each file under 100 MB if it goes in the repository (trim it, it does not need to be high resolution), or paste a link.
A link to your own OneDrive or SharePoint works but breaks if you leave, so prefer a team site link when one exists.

## Projects: several SEs, one solution

Every submission names a **Project**. If your repository is one part of a bigger solution (for example a
case-management solution built by three SEs), use the project's exact existing name. The agent lists the
existing projects for you. The first person to submit a project owns it; others add themselves as Contributors.

## Approval

A panel member checks the submission and adds the **approved** label. Only the people listed as approvers
in the rules block can approve; anyone else's label is removed. You cannot approve your own submission
unless the rules block allows it. The automatic check runs again at approval, so nothing that fails the
rules gets into the catalogue.

## Pre-filled form link

`https://github.com/<hub repo>/issues/new?template=submit-demo.yml&title=Demo%20Submission:%20<name>`
followed by `&<field id>=<value>` for each field, URL-encoded. Field ids are in the rules block.

## Rules block (read by the tools)

<!-- rules:start -->
```toml
[hub]
repo = "mcaps-microsoft/sg-se-solution-hub"   # TO CONFIRM: final org and name (Jana); for testing use the test hub's owner/name
org = "mcaps-microsoft"                       # where snapshots of private and laptop code are created
demo_repo_prefix = "sgse"
maintainers_team = ""                         # e.g. "sg-se-hub-maintainers" once the team exists; made admin on every org demo repo
catalogue_path = "catalog/demos.json"
form_template = "submit-demo.yml"
submission_label = "demo-submission"
approved_label = "approved"
ready_label = "ready-for-review"
changes_label = "needs-changes"

[approval]
# TO CONFIRM: the SE leads' GitHub handles (Alvin, Adarsh, Akash, Vincent) and the SE manager. EMU handles look like alias_microsoft.
# Until real handles are added, every approval is refused. For a test copy, put the testers' handles here.
approvers = ["alvin-handle", "adarsh-handle", "akash-handle", "vincent-handle", "se-manager-handle"]
allow_self_approval = false

[limits]
use_case_max_words = 50
description_max_words = 80
max_products = 5
video_max_mb = 100

[tagging]
cross_industry = "Cross-industry"
asset_types = ["Demo", "Solution accelerator", "Deck", "Video", "Document"]
default_asset_type = "Demo"

# Form fields, in form order. "submit" = the form refuses to submit without it.
# "approve" = the check refuses approval without it. kind: text, long, url, list, user, users, choice.
[[fields]]
id = "demo-name"
label = "Demo Name"
kind = "text"
submit = true
approve = true
[[fields]]
id = "project"
label = "Project"
kind = "text"
submit = true
approve = true
[[fields]]
id = "use-case"
label = "Business Use Case"
kind = "long"
submit = true
approve = true
[[fields]]
id = "repository"
label = "GitHub Repository"
kind = "url"
submit = true
approve = true
[[fields]]
id = "backup-owner"
label = "Backup Owner"
kind = "user"
submit = true
approve = true
[[fields]]
id = "description"
label = "Description"
kind = "long"
submit = false
approve = true
[[fields]]
id = "pod"
label = "Pod"
kind = "choice"
submit = false
approve = true
[[fields]]
id = "industries"
label = "Industries"
kind = "list"
submit = false
approve = true
[[fields]]
id = "products"
label = "Products"
kind = "list"
submit = false
approve = true
[[fields]]
id = "solution-area"
label = "Solution Area"
kind = "text"
submit = false
approve = false
form = false                  # not asked on the form: worked out from the products
[[fields]]
id = "asset-type"
label = "Asset Type"
kind = "choice"
submit = false
approve = false
[[fields]]
id = "tags"
label = "Tags"
kind = "list"
submit = false
approve = false
[[fields]]
id = "video"
label = "Demo Video"
kind = "url"
submit = false
approve = false
[[fields]]
id = "other-links"
label = "Other Links"
kind = "long"
submit = false
approve = false
[[fields]]
id = "contributors"
label = "Contributors"
kind = "users"
submit = false
approve = false
[[fields]]
id = "owner"
label = "Demo Owner"
kind = "user"
submit = false
approve = false

# Industries each pod may use (DRAFT until the pod leads confirm). Any pod may also use tagging.cross_industry.
[pods]
FSI = ["Banking", "Insurance", "Capital markets"]
GLC = ["Transport", "Energy and utilities", "Telco and media", "Healthcare"]
"Central Government" = ["Health", "Education", "Defence", "Other agencies"]

# Each product has ONE solution area. "hints" are words in code or config that suggest the product;
# the agent shows them as evidence, the SE confirms. Add a product here in a pull request.
[products."Microsoft 365 Copilot"]
area = "AI Business Solutions"
hints = ["microsoft 365 copilot", "m365 copilot", "declarativeagent", "teamsapp.yml"]
[products."Copilot Studio"]
area = "AI Business Solutions"
hints = ["copilot studio", ".mcs.yml", "powervirtualagents"]
[products."Dynamics 365"]
area = "AI Business Solutions"
hints = ["dynamics 365", "crm.dynamics.com", "dataverse"]
[products."Power Platform"]
area = "AI Business Solutions"
hints = ["power apps", "power automate", ".msapp", "powerplatform"]
[products."GitHub Copilot"]
area = "AI Business Solutions"
hints = ["copilot-instructions.md", ".github/skills", "github copilot"]
[products."Foundry"]
area = "Cloud and AI Platforms"
hints = ["foundry", "azure-ai-projects", "azure.ai.projects", "azure.ai.inference", "azure-ai-inference", "azureopenai", "openai.azure.com", "ai foundry"]
[products."Azure AI Search"]
area = "Cloud and AI Platforms"
hints = ["azure-search-documents", "search.windows.net", "searchclient", "ai search"]
[products."Fabric"]
area = "Cloud and AI Platforms"
hints = ["fabric", "lakehouse", "onelake", "powerbi", ".pbix"]
[products."AKS"]
area = "Cloud and AI Platforms"
hints = ["kubectl", "managedclusters", "aks", "helm"]
[products."Azure Functions"]
area = "Cloud and AI Platforms"
hints = ["azure-functions", "host.json", "azure.functions", "func start"]
[products."App Service"]
area = "Cloud and AI Platforms"
hints = ["azurewebsites.net", "microsoft.web/sites", "az webapp"]
[products."Azure SQL"]
area = "Cloud and AI Platforms"
hints = ["database.windows.net", "pyodbc", "microsoft.sql/servers"]
[products."Cosmos DB"]
area = "Cloud and AI Platforms"
hints = ["azure-cosmos", "documents.azure.com", "cosmosclient"]
[products."Sentinel"]
area = "Security"
hints = ["sentinel", "securityinsights", ".kql"]
[products."Defender"]
area = "Security"
hints = ["defender", "microsoft.security/"]
[products."Entra"]
area = "Security"
hints = ["msal", "entra id", "login.microsoftonline.com"]
[products."Purview"]
area = "Security"
hints = ["purview", "microsoft.purview"]
```
<!-- rules:end -->

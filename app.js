"use strict";

const demoContainer = document.getElementById("demos");
const searchInput = document.getElementById("search");
const sortSelect = document.getElementById("sort");
const resultCount = document.getElementById("result-count");
const clearFiltersButton = document.getElementById("clear-filters");
const areaContainer = document.getElementById("area-filters");
const metadataContainer = document.getElementById("metadata-filters");
const resourceContainer = document.getElementById("resource-filters");
const activeFilterContainer = document.getElementById("active-filters");
const projectDialog = document.getElementById("project-dialog");
const catalogNotice = document.getElementById("catalog-notice");
const discoveryPanel = document.getElementById("discovery");
const filterToggle = document.getElementById("toggle-filters");
const chatPanel = document.getElementById("chat-panel");
const chatToggle = document.getElementById("toggle-chat");
const chatForm = document.getElementById("chat-form");
const chatInput = document.getElementById("chat-input");
const chatMessages = document.getElementById("chat-messages");
const chatScroll = document.getElementById("chat-scroll");
const chatSuggestions = document.getElementById("chat-suggestions");
const missingValue = "Not specified";
const solutionAreas = ["Data and AI", "Apps and AI", "Security", "Modern Work", "Azure", "Developer", "Other"];
const assetTypes = ["Demo", "Solution accelerator", "Deck", "Video", "Document"];
const filters = [
  { key: "pod", label: "Pod", values: demo => [demo.pod] },
  { key: "industries", label: "Industry", values: demo => demo.industries },
  { key: "products", label: "Products", values: demo => demo.products },
  { key: "assetType", label: "Asset type", values: demo => [demo.assetType] },
  { key: "scenarios", label: "Scenarios", values: demo => demo.scenarios },
  { key: "owner", label: "Owner", values: demo => [demo.owner] }
];
const resources = [
  { key: "repository", label: "Repository", icon: "code", available: demo => demo.repositoryUrls.length > 0 },
  { key: "video", label: "Video", icon: "play", available: demo => Boolean(demo.videoUrl) },
  { key: "deck", label: "Deck", icon: "deck", available: demo => Boolean(demo.deckUrl) },
  { key: "deployment", label: "Deploy guide", icon: "book", available: demo => Boolean(demo.deploymentInstructions || demo.deploymentUrl) },
  { key: "other", label: "Other links", icon: "book", available: demo => demo.otherLinks.length > 0 }
];
const podThemes = new Map([
  ["FSI", { tint: "light-dark(#e4f1fb, #14344b)", accent: "light-dark(#005b96, #8ed3ff)" }],
  ["Central Government", { tint: "light-dark(#fff0ea, #432a23)", accent: "light-dark(#a33e28, #ffaf98)" }],
  ["GLC", { tint: "light-dark(#fff4d6, #42391c)", accent: "light-dark(#805b00, #ffda75)" }]
]);
const neutralTheme = { tint: "light-dark(#edf1f5, #29313a)", accent: "light-dark(#485a6a, #c2cbd5)" };
const selections = Object.fromEntries(["areas", ...filters.map(filter => filter.key), "resources"].map(key => [key, new Set()]));
const filterParams = { areas: "area", pod: "pod", industries: "industry", products: "product", assetType: "type", scenarios: "scenario", owner: "owner", resources: "resource" };
let allDemos = [];
let catalogState = "loading";
let detailsTrigger = null;
const configuredHub = document.querySelector('meta[name="hub-submission-repository"]').content;
const pagesHub = /^([a-z0-9-]+)\.github\.io$/i.exec(location.hostname);
const pagesRepo = location.pathname.split("/")[1];
const hubRepo = pagesHub && /^[\w.-]+$/.test(pagesRepo) ? `${pagesHub[1]}/${pagesRepo}` : configuredHub;
const hubURL = `https://github.com/${hubRepo}`;
document.querySelectorAll("[data-hub-path]").forEach(link => { link.href = `${hubURL}${link.dataset.hubPath}`; });

const podIndustries = {
  FSI: ["Banking", "Insurance", "Capital markets"],
  GLC: ["Transport", "Energy and utilities", "Telco and media", "Healthcare"],
  "Central Government": ["Health", "Education", "Defence", "Other agencies"]
};
const allowedProducts = ["Microsoft 365 Copilot", "Copilot Studio", "Dynamics 365", "Power Platform", "GitHub Copilot",
  "Foundry", "Azure AI Search", "Fabric", "AKS", "Azure Functions", "App Service", "Azure SQL", "Cosmos DB",
  "Sentinel", "Defender", "Entra", "Purview"];
const productLimit = 5;
const submissionGroups = [
  ["Required details", [
    ["demo-name", "Demo Name", ["name"], "text", "The name shown in the catalog.", "required"],
    ["project", "Project", ["project"], "text", "Choose an existing project or type a new name.", "required"],
    ["description", "Solution Summary", ["description"], "long", "What the demo does and what someone will see. Up to 50 words.", "required"],
    ["repository", "GitHub Repository", ["repositoryUrl", "repositoryUrls"], "repo", "Primary code link: https://github.com/owner/repository.", "required"],
    ["backup-owner", "Backup Owner", ["backupOwner"], "text", "GitHub username of a colleague who can maintain it.", "required"]
  ]],
  ["Classification and discovery", [
    ["pod", "Pod", ["pod"], "select", "Choose a pod to narrow the industry list.", "approval", Object.keys(podIndustries)],
    ["asset-type", "Asset Type", ["assetType"], "select", "Blank on a new demo means Demo.", "", assetTypes],
    ["industries", "Industries", ["industries"], "multi", "Choose relevant industries. Cross-industry is always available.", "approval"],
    ["products", "Products", ["productsAndServices", "products"], "multi", `Choose up to ${productLimit}. Solution areas are derived from these.`, "approval"],
    ["scenarios", "Business Scenarios", ["scenarios"], "list", "Pick an existing scenario or type your own, separated by commas.", "approval"],
    ["tags", "Tags", ["tags"], "list", "Extra search words, separated by commas."]
  ]],
  ["Business story", [
    ["use-case", "Business Use Case", ["businessUseCase", "useCase"], "long", "One paragraph, up to 50 words. No customer names or data."],
    ["business-impact", "Business Impact", ["businessImpact"], "long", "Up to 50 words. Use documented results or a qualitative benefit starting with Expected impact:"]
  ]],
  ["Resources and ownership", [
    ["video", "Demo Video", ["videoUrl"], "url", "Use an HTTPS link to the demo video."],
    ["presentation", "Presentation Deck", ["deckUrl"], "url", "Use an HTTPS link to a team site or repository, not personal OneDrive."],
    ["deployment-url", "Deployment Guide URL", ["deploymentUrl"], "url", "Use an HTTPS link to published deployment steps."],
    ["deployment-instructions", "Deployment Instructions", ["deploymentInstructions"], "long", "Up to 50 words. Only what the documentation says."],
    ["prerequisites", "Prerequisites", ["prerequisites"], "lines", "One service, permission or tool per line."],
    ["other-links", "Other Links", ["otherLinks"], "links", "One supporting link per line."],
    ["contributors", "Contributors", ["contributors"], "list", "Other contributors' GitHub usernames, separated by commas."],
    ["owner", "Demo Owner", ["owner"], "text", "On a new demo, blank means the GitHub submitter. On an edit, blank keeps the existing owner, if one is listed."]
  ]]
];
const submissionFields = submissionGroups.flatMap(([, fields]) => fields);
const submissionDialog = document.getElementById("submission-dialog");
const submissionForm = document.getElementById("submission-form");
const submissionReview = document.getElementById("submission-review");
const submissionError = document.getElementById("submission-error");
const submissionFieldsContainer = document.getElementById("submission-fields");
const continueSubmission = document.getElementById("continue-submission");
let submissionTrigger = null;
let submissionOriginal = null;
let submissionInitial = {};

function escapeHTML(value) {
  return String(value ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#039;");
}

function icon(name, className = "icon") {
  return `<svg class="${className}" aria-hidden="true"><use href="#icon-${name}"/></svg>`;
}

function safeURL(value) {
  if (typeof value !== "string" || !value.trim()) return null;
  try {
    const url = new URL(value);
    return ["https:", "http:"].includes(url.protocol) && !url.username && !url.password ? url.href : null;
  } catch (error) {
    if (error instanceof TypeError) return null;
    throw error;
  }
}

function strings(value) {
  return [...new Set((Array.isArray(value) ? value : [value])
    .filter(item => typeof item === "string").map(item => item.trim()).filter(Boolean))];
}

function text(value) {
  return typeof value === "string" ? value.trim() : "";
}

function submissionList(value) {
  const seen = new Set();
  return strings(value.split(/[,;\n]+/).map(item => item.replace(/^\s*[-*]\s+/, ""))).filter(item => {
    const key = item.toLowerCase();
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

function submissionKey(value) {
  return value.toLowerCase().replace(/[^a-z0-9]/g, "");
}

function matchSubmissionChoice(value, options) {
  return options.find(option => submissionKey(option) === submissionKey(value));
}

function demoNameId(value) {
  return value.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}

function repositoryKey(value) {
  return value.replace(/(?:\.git)?\/?$/, "").toLowerCase();
}

function allowedIndustries(pod) {
  const name = matchSubmissionChoice(pod, Object.keys(podIndustries));
  return [...(name ? podIndustries[name] : Object.values(podIndustries).flat()), "Cross-industry"];
}

function originalSubmission(demo) {
  if (!demo) return {};
  const values = Object.fromEntries(submissionFields.map(([id, , keys, kind]) => {
    const items = keys.map(key => (Array.isArray(demo[key]) ? demo[key] : [demo[key]]).map(text).filter(Boolean))
      .find(list => list.length) || [];
    const value = id === "repository" ? items[0] || ""
      : ["owner", "backup-owner"].includes(id) && items.length > 1 ? ""
      : items.join(["list", "multi"].includes(kind) ? ", " : ["lines", "links"].includes(kind) ? "\n" : " ");
    return [id, value];
  }));
  const automatic = new Set([values.pod, values.project, ...["products", "industries", "scenarios"]
    .flatMap(id => submissionList(values[id]))].map(value => value.toLowerCase()));
  values.tags = submissionList(values.tags).filter(value => !automatic.has(value.toLowerCase())).join(", ");
  return values;
}

function submissionControl(id) {
  return submissionForm.elements.namedItem(id);
}

function submissionPicker(id) {
  return document.getElementById(`submission-${id}-picker`);
}

function pickerOptions(id) {
  return id === "products" ? allowedProducts : allowedIndustries(submissionControl("pod").value);
}

function closeSubmissionPickers(keep) {
  submissionForm.querySelectorAll(".submission-picker[open]").forEach(picker => {
    if (picker !== keep) picker.open = false;
  });
}

function renderPickerOptions(id) {
  const picker = submissionPicker(id);
  const selected = submissionList(submissionControl(id).value);
  const allowed = pickerOptions(id);
  const saved = selected.filter(value => !allowed.includes(value));
  const options = [...saved, ...allowed.filter(option => selected.includes(option) ||
    !saved.some(value => matchSubmissionChoice(value, allowed) === option))];
  picker.querySelector(".submission-options").replaceChildren(...options.map(value => {
    const row = document.createElement("label");
    const checkbox = document.createElement("input");
    const supported = Boolean(matchSubmissionChoice(value, allowed));
    checkbox.type = "checkbox";
    checkbox.value = value;
    checkbox.checked = selected.includes(value);
    checkbox.dataset.supported = String(supported);
    row.append(checkbox, document.createTextNode(value));
    if (!allowed.includes(value)) {
      const note = document.createElement("small");
      note.textContent = supported ? "Saved spelling" : id === "industries" ? "Unavailable for this pod" : "No longer offered";
      row.append(note);
    }
    return row;
  }));
  updatePickerStatus(id);
}

function updatePickerStatus(id) {
  const picker = submissionPicker(id);
  const selected = submissionList(submissionControl(id).value);
  const unavailable = selected.filter(value => !matchSubmissionChoice(value, pickerOptions(id)));
  const limit = id === "products" ? productLimit : Infinity;
  picker.querySelector(".submission-picker-count").textContent = selected.length
    ? `${selected.length}${id === "products" ? ` of ${limit}` : ""} selected`
    : `Choose ${id}`;
  const status = document.getElementById(`submission-${id}-status`);
  status.textContent = [
    selected.length ? selected.join(", ") + "." : "",
    unavailable.length ? `Remove or replace unavailable choices: ${unavailable.join(", ")}.` : "",
    selected.length > limit ? `Remove choices until at most ${limit} remain.`
      : selected.length === limit ? "Limit reached. Uncheck a product to choose another." : ""
  ].filter(Boolean).join(" ");
  status.classList.toggle("submission-choice-warning", Boolean(unavailable.length || selected.length > limit));
  picker.querySelectorAll("input").forEach(input => {
    input.disabled = !input.checked && (selected.length >= limit || input.dataset.supported === "false");
  });
}

function setSubmissionSelect(id, value, options) {
  const control = submissionControl(id);
  control.querySelector("[data-saved]")?.remove();
  if (id === "asset-type") {
    control.options[0].text = !submissionOriginal ? "Use default (Demo)"
      : value ? "Remove asset type" : "Not specified";
  }
  if (value && !options.includes(value)) {
    const compatible = matchSubmissionChoice(value, options);
    const option = new Option(`${value} (${compatible ? "saved spelling" : "choose a replacement"})`, value);
    option.dataset.saved = "";
    control.add(option, 1);
  }
  control.value = value;
}

function updateSubmissionSuggestions() {
  const real = allDemos.filter(demo => !demo.sample);
  const projects = strings(real.map(({ original }) => original.project)).sort((a, b) => a.localeCompare(b));
  document.getElementById("submission-project-options").replaceChildren(...projects.map(value => new Option(value, value)));
  const scenarios = submissionList(real.flatMap(({ original }) => strings(original.scenarios)).join(", "))
    .sort((a, b) => a.localeCompare(b));
  const menu = document.getElementById("submission-scenario-suggestion");
  menu.replaceChildren(new Option("Add an existing scenario", ""), ...scenarios.map(value => new Option(value, value)));
  menu.hidden = !scenarios.length;
  updateScenarioSuggestions();
}

function updateScenarioSuggestions() {
  const selected = submissionList(submissionControl("scenarios").value).map(value => value.toLowerCase());
  const menu = document.getElementById("submission-scenario-suggestion");
  for (const option of menu.options) option.disabled = selected.includes(option.value.toLowerCase());
}

submissionFieldsContainer.innerHTML = submissionGroups.map(([group, fields]) => `
  <fieldset class="submission-group">
    <legend>${group}</legend>
    <div class="submission-grid">${fields.map(([id, label, , kind, hint, required, options]) => {
      const controlId = `submission-${id}`;
      const attributes = `id="${controlId}" name="${id}" aria-describedby="${controlId}-help"${required === "required" ? " required" : ""}`;
      const wide = ["long", "lines", "links", "multi"].includes(kind) || id === "scenarios";
      let field;
      if (kind === "select") {
        field = `<select ${attributes}><option value="">Select a pod</option>${options.map(option => `<option>${option}</option>`).join("")}</select>`;
      } else if (kind === "multi") {
        field = `<input type="hidden" id="${controlId}" name="${id}">
            <details id="${controlId}-picker" class="submission-picker" data-picker="${id}">
              <summary aria-labelledby="${controlId}-label ${controlId}-count" aria-describedby="${controlId}-help ${controlId}-status">
                <span id="${controlId}-count" class="submission-picker-count"></span>${icon("chevron")}
              </summary>
              <div class="submission-picker-panel">
                <div class="submission-options" role="group" aria-labelledby="${controlId}-label"></div>
                <button type="button" class="submission-picker-done">Done</button>
              </div>
            </details>
            <small id="${controlId}-status" class="submission-selection-status" aria-live="polite"></small>`;
      } else if (["long", "lines", "links"].includes(kind)) {
        field = `<textarea ${attributes} rows="3"></textarea>`;
      } else {
        field = `<input ${attributes} type="${["url", "repo"].includes(kind) ? "url" : "text"}"${id === "project" ? ' list="submission-project-options"' : ""}>`;
      }
      const badge = required ? ` <span>${required === "required" ? "Required" : "Needed for approval"}</span>` : "";
      return `<div class="submission-field${wide ? " full-width" : ""}">
        ${kind === "multi" ? `<div class="submission-field-label" id="${controlId}-label">${label}${badge}</div>`
          : `<label for="${controlId}">${label}${badge}</label>`}
        ${field}
        ${id === "project" ? '<datalist id="submission-project-options"></datalist>' : ""}
        ${id === "scenarios" ? '<select id="submission-scenario-suggestion" aria-label="Add an existing scenario" hidden></select>' : ""}
        <small id="${controlId}-help">${hint}</small>
      </div>`;
    }).join("")}</div>
  </fieldset>`).join("");

function displaySubmissionError(message, control) {
  if (control) control.closest(".submission-field").firstElementChild.after(submissionError);
  else submissionFieldsContainer.after(submissionError);
  submissionError.hidden = !message;
  submissionError.textContent = message;
  if (control) {
    control.setAttribute("aria-invalid", "true");
    control.setAttribute("aria-errormessage", submissionError.id);
    control.focus();
  } else if (message) {
    submissionError.focus();
  }
}

function clearSubmissionError() {
  submissionForm.querySelectorAll("[aria-invalid]").forEach(control => {
    control.removeAttribute("aria-invalid");
    control.removeAttribute("aria-errormessage");
  });
  displaySubmissionError("");
}

function showSubmissionFieldError(id, message) {
  const picker = submissionPicker(id);
  if (picker) {
    closeSubmissionPickers(picker);
    picker.open = true;
  }
  displaySubmissionError(message, picker ? picker.querySelector("summary") : submissionControl(id));
}

function openSubmission(demo, trigger) {
  submissionTrigger = trigger;
  submissionOriginal = demo;
  submissionInitial = originalSubmission(demo);
  closeSubmissionPickers();
  submissionFields.forEach(([id, , , kind, , , options]) => {
    const value = submissionInitial[id] || "";
    if (kind === "select") setSubmissionSelect(id, value, options);
    else submissionControl(id).value = kind === "multi" ? submissionList(value).join(", ") : value;
  });
  // Use the displayed values when comparing fields such as GitHub's single-line inputs.
  if (demo) submissionFields.forEach(([id]) => { submissionInitial[id] = submissionControl(id).value.trim(); });
  clearSubmissionError();
  renderPickerOptions("industries");
  renderPickerOptions("products");
  updateScenarioSuggestions();
  const title = document.getElementById("submission-title");
  title.textContent = demo ? "Edit demo" : "Share a demo";
  document.getElementById("submission-target").textContent =
    `${demo ? `Editing ${text(demo.name) || "an existing demo"} (${demo.id}). ` : ""}GitHub destination: ${hubRepo}.`;
  document.getElementById("submission-edit-note").hidden = !demo;
  document.getElementById("submission-rules").href = `${hubURL}/blob/HEAD/SUBMISSION-RULES.md`;
  submissionReview.hidden = true;
  submissionForm.hidden = false;
  submissionDialog.showModal();
  title.focus();
  submissionDialog.scrollTop = 0;
}

function isHTTPS(value) {
  return !/\s/.test(value) && Boolean(safeURL(value) && value.startsWith("https://"));
}

function validateSubmission(values) {
  const reserved = ["Submission Type", "Original Catalog ID", "Ownership Confirmation", "Solution Area",
    ...submissionFields.map(([, label]) => label)];
  const conflicts = value => value.split(/\r?\n/).some(line => {
    const heading = /^###[ \t]+(.+?)\s*$/.exec(line);
    return heading && reserved.includes(heading[1]);
  });
  for (const [id, label, , kind, , required, options] of submissionFields) {
    const value = values[id];
    if (!value) {
      if (required === "required") return [id, `Enter ${label}.`];
      continue;
    }
    if (value === "[clear]" || value === "_No response_" || conflicts(value)) {
      return [id, `${label} contains a value reserved by the GitHub form.`];
    }
    if (id === "demo-name" && !/[a-z0-9]/i.test(value)) return [id, "Enter a name with at least one letter A–Z or digit."];
    if (kind === "long" && value.split(/\s+/).length > 50) return [id, `${label} must be 50 words or fewer.`];
    if (kind === "repo" && !/^https:\/\/github\.com\/[\w.-]+\/[\w.-]+\/?$/.test(value)) {
      return [id, "Enter a GitHub repository link in the form https://github.com/owner/repository."];
    }
    if (kind === "url" && !isHTTPS(value)) return [id, `${label} must be a valid HTTPS link.`];
    if (kind === "list" && !submissionList(value).length) return [id, `Enter at least one value for ${label}.`];
    if (options && !matchSubmissionChoice(value, options)) {
      return [id, `Replace the saved ${label} with one of the available choices.`];
    }
    if (id === "industries" && submissionList(value).some(item => !matchSubmissionChoice(item, allowedIndustries(values.pod)))) {
      return [id, "Remove or replace industries that are not available for the selected pod."];
    }
    if (id === "products") {
      const products = submissionList(value);
      if (products.length > productLimit || products.some(item => !matchSubmissionChoice(item, allowedProducts))) {
        return [id, `Keep up to ${productLimit} available products. Remove or replace any unavailable choices.`];
      }
    }
  }
  const username = value => value.replace(/^@+/, "").toLowerCase();
  const owner = values.owner || submissionInitial.owner || "";
  if (owner && username(owner) === username(values["backup-owner"])) {
    return ["backup-owner", "Choose a different person from the demo owner."];
  }
  const nameId = demoNameId(values["demo-name"]);
  const repo = repositoryKey(values.repository);
  for (const { original } of allDemos) {
    if (original === submissionOriginal) continue;
    if (nameId === original.id || nameId === demoNameId(text(original.name))) {
      return ["demo-name", "That demo name is already in the catalog. Choose another name."];
    }
    if ([...strings(original.repositoryUrl), ...strings(original.repositoryUrls)].some(url => repositoryKey(url) === repo)) {
      return ["repository", "That repository is already used by another demo in the catalog."];
    }
  }
  return null;
}

function reviewSubmission(event) {
  event.preventDefault();
  clearSubmissionError();
  const values = Object.fromEntries(new FormData(submissionForm).entries());
  Object.keys(values).forEach(id => { values[id] = values[id].trim(); });
  const error = validateSubmission(values);
  if (error) {
    showSubmissionFieldError(...error);
    return;
  }
  const edit = Boolean(submissionOriginal);
  if (edit && submissionFields.every(([id]) => values[id] === submissionInitial[id] ||
      (id === "owner" && !values[id]))) {
    displaySubmissionError("Change at least one field before requesting an edit.");
    return;
  }
  const url = new URL(`${hubURL}/issues/new`);
  url.searchParams.set("template", "submit-demo.yml");
  url.searchParams.set("title", `Demo ${edit ? "Update" : "Submission"}: ${values["demo-name"]}`);
  url.searchParams.set("submission-type", edit ? "Edit demo" : "New demo");
  if (edit) url.searchParams.set("original-catalog-id", submissionOriginal.id);
  for (const [id, , , , , required] of submissionFields) {
    const value = values[id];
    if (value && (!edit || required === "required" || value !== submissionInitial[id])) url.searchParams.set(id, value);
    if (edit && !value && submissionInitial[id] && !required && id !== "owner") url.searchParams.set(id, "[clear]");
    if (edit && !value && submissionInitial[id] && required === "approval") {
      showSubmissionFieldError(id, "This existing value is required for approval; keep it or choose a replacement.");
      return;
    }
  }
  if (url.href.length > 8000) {
    displaySubmissionError("This draft is too long for a GitHub prefill link. Shorten it or copy your extra details into GitHub manually. No values were sent.");
    return;
  }
  const missing = submissionFields.filter(([id, , , , , required]) =>
    (required === "approval" && !values[id]) || (id === "owner" && edit && !submissionInitial.owner && !values.owner));
  const missingNote = document.getElementById("submission-missing");
  missingNote.hidden = !missing.length;
  missingNote.textContent = `Still needed for approval: ${missing.map(([, label]) => label).join(", ")}.`;
  const rows = submissionFields.map(([id, label]) => {
    const cleared = url.searchParams.get(id) === "[clear]";
    const retained = edit && !url.searchParams.has(id) && submissionInitial[id];
    const value = cleared ? "Remove this value" : retained ? `${submissionInitial[id]} (kept)` : values[id];
    return value ? `<div><dt>${label}</dt><dd>${escapeHTML(value)}</dd></div>` : "";
  });
  document.getElementById("submission-summary").innerHTML = rows.join("");
  continueSubmission.href = url.href;
  closeSubmissionPickers();
  submissionForm.hidden = true;
  submissionReview.hidden = false;
  document.getElementById("submission-review-title").focus();
  submissionDialog.scrollTop = 0;
}

document.getElementById("share-demo").addEventListener("click", event => openSubmission(null, event.currentTarget));
document.getElementById("close-submission").addEventListener("click", () => submissionDialog.close());
submissionDialog.addEventListener("close", () => {
  if (submissionTrigger?.isConnected) submissionTrigger.focus();
  submissionForm.reset();
  submissionOriginal = null;
  submissionInitial = {};
  continueSubmission.removeAttribute("href");
  document.getElementById("submission-summary").replaceChildren();
});
submissionForm.addEventListener("submit", reviewSubmission);
submissionForm.addEventListener("input", event => {
  clearSubmissionError();
  if (event.target.name === "scenarios") updateScenarioSuggestions();
});
submissionForm.addEventListener("change", event => {
  const input = event.target;
  if (input.name === "pod") renderPickerOptions("industries");
  if (input.id === "submission-scenario-suggestion" && input.value) {
    const control = submissionControl("scenarios");
    control.value = [...submissionList(control.value), input.value].join(", ");
    input.value = "";
    updateScenarioSuggestions();
  }
  const picker = input.closest(".submission-picker");
  if (!picker || input.type !== "checkbox") return;
  const id = picker.dataset.picker;
  const control = submissionControl(id);
  const selected = submissionList(control.value);
  control.value = (input.checked ? [...selected, input.value] : selected.filter(value => value !== input.value)).join(", ");
  if (!input.checked && !pickerOptions(id).includes(input.value)) {
    renderPickerOptions(id);
    picker.querySelector("summary").focus();
  } else {
    updatePickerStatus(id);
  }
});
submissionForm.querySelectorAll(".submission-picker").forEach(picker => {
  const summary = picker.querySelector("summary");
  summary.addEventListener("click", () => closeSubmissionPickers(picker));
  picker.querySelector(".submission-picker-done").addEventListener("click", () => {
    picker.open = false;
    summary.focus();
  });
});
submissionDialog.addEventListener("click", event => {
  closeSubmissionPickers(event.target.closest(".submission-picker"));
});
submissionDialog.addEventListener("keydown", event => {
  const picker = submissionForm.querySelector(".submission-picker[open]");
  if (event.key !== "Escape" || !picker || !picker.contains(event.target)) return;
  event.preventDefault();
  event.stopPropagation();
  picker.open = false;
  picker.querySelector("summary").focus();
});
document.getElementById("revise-submission").addEventListener("click", () => {
  submissionReview.hidden = true;
  submissionForm.hidden = false;
  document.getElementById("submission-title").focus();
  submissionDialog.scrollTop = 0;
});

function canonicalArea(area) {
  const normalized = area.replaceAll("&", "and").replace(/\s+/g, " ").trim();
  return solutionAreas.find(value => value.toLowerCase() === normalized.toLowerCase()) || missingValue;
}

function canonicalPod(value) {
  const normalized = text(value).replace(/\s+/g, " ").toLowerCase();
  if (!normalized || normalized === missingValue.toLowerCase()) return missingValue;
  if (normalized === "financial services") return "FSI";
  return [...podThemes.keys()].find(name => name.toLowerCase() === normalized) || missingValue;
}

function normalizeDemo(demo, index) {
  if (!demo || typeof demo !== "object" || Array.isArray(demo)) {
    console.warn(`Skipping catalog entry ${index + 1}: expected a demo object.`);
    return null;
  }
  const submittedAreas = strings(demo.solutionAreas);
  const areas = [...new Set((submittedAreas.length ? submittedAreas : strings(demo.solutionArea)).map(canonicalArea))];
  const products = strings(demo.productsAndServices);
  const tags = strings(demo.tags);
  return {
    original: demo,
    sample: demo.sample === true,
    name: text(demo.name) || missingValue,
    description: text(demo.description) || missingValue,
    owner: text(demo.owner) || missingValue,
    backupOwner: text(demo.backupOwner) || missingValue,
    project: text(demo.project) || missingValue,
    assetType: assetTypes.find(value => value.toLowerCase() === text(demo.assetType).toLowerCase()) || missingValue,
    solutionAreas: areas.length ? areas : [missingValue],
    pod: canonicalPod(demo.pod),
    industries: strings(demo.industries),
    products: strings([...(products.length ? products : strings(demo.products)), ...tags]),
    scenarios: strings(demo.scenarios),
    repositoryUrls: [...new Set(strings([...strings(demo.repositoryUrls), ...strings(demo.repositoryUrl)]).map(safeURL).filter(Boolean))],
    videoUrl: safeURL(demo.videoUrl),
    deckUrl: safeURL(demo.deckUrl),
    deploymentUrl: safeURL(demo.deploymentUrl),
    otherLinks: [...new Set(strings(demo.otherLinks).flatMap(value => value.split(/\s+/)).map(safeURL).filter(Boolean))],
    deploymentInstructions: text(demo.deploymentInstructions),
    prerequisites: strings(demo.prerequisites),
    contributors: strings(demo.contributors),
    businessUseCase: text(demo.businessUseCase) || text(demo.useCase),
    businessImpact: text(demo.businessImpact),
    approvedOn: text(demo.submission?.approvedOn)
  };
}

function filterValues(filter, demo) {
  const values = filter.values(demo);
  return values.length ? values : [missingValue];
}

function toggleSelection(key, value) {
  if (selections[key].has(value)) selections[key].delete(value);
  else selections[key].add(value);
  filterDemos();
}

function createFilterButton(label, count, className, onClick) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = className;
  const countLabel = catalogState === "ready" ? count : catalogState === "loading" ? "..." : "?";
  button.innerHTML = `${escapeHTML(label)} <span>${countLabel}</span>`;
  button.addEventListener("click", onClick);
  return button;
}

function populateFilters() {
  areaContainer.replaceChildren();
  const allButton = createFilterButton("All demos", allDemos.length, "area-chip", () => {
    selections.areas.clear();
    filterDemos();
  });
  allButton.dataset.allAreas = "";
  areaContainer.appendChild(allButton);
  const areas = [...new Set(allDemos.flatMap(demo => demo.solutionAreas))].sort((a, b) => a.localeCompare(b));
  areas.forEach(area => {
    const count = allDemos.filter(demo => demo.solutionAreas.includes(area)).length;
    const button = createFilterButton(area, count, "area-chip", () => toggleSelection("areas", area));
    button.dataset.area = area;
    button.disabled = count === 0;
    areaContainer.appendChild(button);
  });

  metadataContainer.replaceChildren();
  filters.forEach(filter => {
    const dropdown = document.createElement("details");
    dropdown.className = "filter-dropdown";
    dropdown.dataset.filter = filter.key;
    const summary = document.createElement("summary");
    summary.textContent = filter.label;
    const options = document.createElement("div");
    options.className = "filter-options";
    const values = [...new Set(allDemos.flatMap(demo => filterValues(filter, demo)))].sort((a, b) => a.localeCompare(b));
    if (!values.length) {
      const message = document.createElement("p");
      message.textContent = catalogState === "loading" ? "Loading filter options..." : catalogState === "error" ? "Load the catalog to see filter options." : "No metadata in the catalog yet.";
      options.appendChild(message);
    }
    values.forEach(value => {
      const label = document.createElement("label");
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.value = value;
      checkbox.dataset.filter = filter.key;
      checkbox.addEventListener("change", () => toggleSelection(filter.key, value));
      const name = document.createElement("span");
      name.textContent = value;
      const count = document.createElement("span");
      count.className = "option-count";
      count.textContent = allDemos.filter(demo => filterValues(filter, demo).includes(value)).length;
      count.setAttribute("aria-hidden", "true");
      if (filter.key === "pod") {
        const theme = podThemes.get(value) || neutralTheme;
        name.className = "pod-key";
        name.style.setProperty("--pod-colour", theme.accent);
        checkbox.disabled = catalogState !== "ready" || count.textContent === "0";
      }
      label.append(checkbox, name, count);
      options.appendChild(label);
    });
    dropdown.append(summary, options);
    dropdown.addEventListener("toggle", handleDropdownToggle);
    metadataContainer.appendChild(dropdown);
  });

  resourceContainer.replaceChildren();
  resources.forEach(resource => {
    const count = allDemos.filter(resource.available).length;
    const button = createFilterButton(resource.label, count, "resource-chip", () => toggleSelection("resources", resource.key));
    button.insertAdjacentHTML("afterbegin", icon(resource.icon));
    button.dataset.resource = resource.key;
    button.disabled = catalogState !== "ready";
    resourceContainer.appendChild(button);
  });
}

function handleDropdownToggle(event) {
  const dropdown = event.currentTarget;
  if (dropdown.open) {
    closeDropdowns(dropdown);
    positionFilterOptions(dropdown);
  }
}

function closeDropdowns(except) {
  discoveryPanel.querySelectorAll("details[open]").forEach(dropdown => {
    if (dropdown !== except) dropdown.open = false;
  });
}

function positionFilterOptions(dropdown) {
  const options = dropdown.querySelector(".filter-options");
  const anchor = dropdown.querySelector("summary").getBoundingClientRect();
  if (anchor.bottom < 8 || anchor.top > window.innerHeight - 8) {
    dropdown.open = false;
    return;
  }
  const rail = discoveryPanel.getBoundingClientRect();
  const width = Math.min(260, rail.width - 20, window.innerWidth - 20);
  const below = window.innerHeight - anchor.bottom - 14;
  const above = anchor.top - document.querySelector(".site-header").getBoundingClientRect().bottom - 14;
  options.style.width = `${width}px`;
  const opensAbove = below < Math.min(240, options.scrollHeight) && above > below;
  options.style.maxHeight = `${Math.max(0, Math.min(240, opensAbove ? above : below))}px`;
  options.style.left = `${Math.max(10, Math.min(anchor.left, rail.right - width - 10, window.innerWidth - width - 10))}px`;
  options.style.top = `${opensAbove ? anchor.top - options.getBoundingClientRect().height - 6 : anchor.bottom + 6}px`;
}

function positionOpenFilter() {
  const dropdown = discoveryPanel.querySelector("details[open]");
  if (dropdown && !discoveryPanel.hidden) positionFilterOptions(dropdown);
}

function updateFilterControls() {
  areaContainer.querySelectorAll("button").forEach(button => {
    button.setAttribute("aria-pressed", button.hasAttribute("data-all-areas") ? selections.areas.size === 0 : selections.areas.has(button.dataset.area));
  });
  metadataContainer.querySelectorAll(".filter-dropdown").forEach(dropdown => {
    const filter = filters.find(item => item.key === dropdown.dataset.filter);
    const count = selections[filter.key].size;
    dropdown.classList.toggle("has-selection", count > 0);
    dropdown.querySelector("summary").textContent = `${filter.label}${count ? ` (${count})` : ""}`;
    dropdown.querySelectorAll("input").forEach(input => { input.checked = selections[filter.key].has(input.value); });
  });
  resourceContainer.querySelectorAll("button").forEach(button => {
    button.setAttribute("aria-pressed", selections.resources.has(button.dataset.resource));
  });
  activeFilterContainer.replaceChildren();
  const query = searchInput.value.trim();
  const active = [];
  if (query) active.push({ label: `Search: ${query}`, remove: () => { searchInput.value = ""; filterDemos(); } });
  Object.entries(selections).forEach(([key, values]) => values.forEach(value => {
    const filterLabel = key === "areas" ? "Solution area" : key === "resources" ? "Resource" : filters.find(filter => filter.key === key).label;
    const label = key === "resources" ? resources.find(resource => resource.key === value).label : value;
    active.push({ label: `${filterLabel}: ${label}`, remove: () => { selections[key].delete(value); filterDemos(); } });
  }));
  if (active.length) {
    const label = document.createElement("span");
    label.textContent = "Active filters";
    activeFilterContainer.appendChild(label);
    active.forEach(item => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "active-chip";
      button.innerHTML = `${escapeHTML(item.label)}${icon("close")}`;
      button.setAttribute("aria-label", `Remove ${item.label} filter`);
      button.addEventListener("click", () => {
        const index = [...activeFilterContainer.querySelectorAll("button")].indexOf(button);
        item.remove();
        const remaining = activeFilterContainer.querySelectorAll("button");
        (remaining[Math.min(index, remaining.length - 1)] || searchInput).focus();
      });
      activeFilterContainer.appendChild(button);
    });
  }
  activeFilterContainer.hidden = active.length === 0;
  clearFiltersButton.hidden = active.length === 0;
  const filterTotal = document.getElementById("filter-total");
  filterTotal.textContent = active.length;
  filterTotal.title = `${active.length} active filters`;
  filterTotal.hidden = active.length === 0;
  positionOpenFilter();
}

function showMessage(title, description, buttonLabel, onClick) {
  const message = document.createElement("div");
  message.className = "message";
  message.innerHTML = `<strong>${escapeHTML(title)}</strong><p>${escapeHTML(description)}</p>`;
  const button = document.createElement("button");
  button.type = "button";
  button.className = "button";
  button.textContent = buttonLabel;
  button.addEventListener("click", onClick);
  message.appendChild(button);
  demoContainer.replaceChildren(message);
}

function externalLink(url, label, accessibleLabel = label) {
  return `<a class="repo-link" href="${escapeHTML(url)}" target="_blank" rel="noopener noreferrer" aria-label="${escapeHTML(`${accessibleLabel} (opens in a new tab)`)}">${escapeHTML(label)}${icon("arrow")}</a>`;
}

function renderDemos(demos) {
  demoContainer.replaceChildren();
  resultCount.innerHTML = `<strong>${demos.length}</strong> of <strong>${allDemos.length}</strong> community ${allDemos.length === 1 ? "demo" : "demos"}`;
  if (!demos.length) {
    showMessage("No demos match just yet", allDemos.length ? "Try a broader search or remove a filter. Selections match any value within a category and all categories together." : "The collection is ready for its first contribution.", "Reset filters", resetFilters);
    return;
  }
  const idCounts = new Map();
  allDemos.forEach(({ original: { id } }) => { idCounts.set(id, (idCounts.get(id) || 0) + 1); });
  const fragment = document.createDocumentFragment();
  demos.forEach((demo, index) => {
    const card = document.createElement("article");
    card.className = "demo-card";
    card.style.setProperty("--card-delay", `${Math.min(index, 5) * 45}ms`);
    const theme = podThemes.get(demo.pod) || neutralTheme;
    card.style.setProperty("--tint", theme.tint);
    card.style.setProperty("--accent", theme.accent);
    const initials = demo.owner.split(/\s+/).slice(0, 2).map(part => part[0]).join("").toUpperCase();
    const availableResources = resources.filter(resource => resource.key !== "repository" && resource.available(demo));
    const id = text(demo.original.id);
    const editable = !demo.sample && /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(id) && idCounts.get(id) === 1;
    card.innerHTML = `
      <div class="card-banner" aria-hidden="true"><span class="banner-label">${demo.sample ? "Sample &middot; Placeholder links" : "SG SE Solution Hub"}</span>${icon("layers", "icon demo-glyph")}</div>
      <div class="card-body">
        <div class="area-badges" title="${escapeHTML(demo.solutionAreas.join(", "))}"><span class="solution-area">${escapeHTML(demo.solutionAreas[0])}</span>${demo.solutionAreas.length > 1 ? `<span class="solution-area preview-more">+${demo.solutionAreas.length - 1}</span>` : ""}</div>
        <h3>${escapeHTML(demo.name)}</h3>
        <div class="pod-label${demo.pod === missingValue ? " unspecified" : ""}">${escapeHTML(demo.pod === missingValue ? "Pod not specified" : demo.pod)}</div>
        <p class="description">${escapeHTML(demo.description)}</p>
        <div class="tags">${demo.products.length ? `<span class="tag" title="${escapeHTML(demo.products[0])}">${escapeHTML(demo.products[0])}</span>` : ""}${demo.products.length > 1 ? `<span class="tag preview-more">+${demo.products.length - 1} more</span>` : ""}</div>
        <div class="card-resources">${availableResources.map(resource => `<span role="img" aria-label="${escapeHTML(resource.label)}" title="${escapeHTML(resource.label)}">${icon(resource.icon)}</span>`).join("")}</div>
        <div class="card-owner"><span class="avatar" aria-hidden="true">${escapeHTML(initials)}</span><span class="owner-details"><span><span class="owner-label">Owner</span><span class="owner-name" title="${escapeHTML(demo.owner)}">${escapeHTML(demo.owner)}</span></span><span><span class="owner-label">Backup</span><span class="owner-name" title="${escapeHTML(demo.backupOwner)}">${escapeHTML(demo.backupOwner)}</span></span></span></div>
      </div>
      <div class="actions">${demo.repositoryUrls.length ? externalLink(demo.repositoryUrls[0], "Repository", `View repository for ${demo.name}`) : ""}<button class="details-button" type="button" aria-label="${escapeHTML(`View details for ${demo.name}`)}" aria-haspopup="dialog">View details <span aria-hidden="true">&#8594;</span></button>${editable ? `<button class="edit-demo-button" type="button" aria-label="${escapeHTML(`Edit demo: ${demo.name}`)}" aria-haspopup="dialog">Edit demo</button>` : ""}</div>`;
    card.querySelector(".details-button").addEventListener("click", event => openProject(demo, event.currentTarget));
    card.querySelector(".edit-demo-button")?.addEventListener("click", event => openSubmission(demo.original, event.currentTarget));
    fragment.appendChild(card);
  });
  demoContainer.appendChild(fragment);
}

function updateIndustryOptions() {
  const demos = allDemos.filter(demo => !selections.pod.size || selections.pod.has(demo.pod));
  const industryFilter = filters.find(filter => filter.key === "industries");
  const available = new Set(demos.flatMap(demo => filterValues(industryFilter, demo)));
  selections.industries.forEach(value => { if (!available.has(value)) selections.industries.delete(value); });
  metadataContainer.querySelectorAll('input[data-filter="industries"]').forEach(input => {
    input.closest("label").hidden = !available.has(input.value);
    input.closest("label").querySelector(".option-count").textContent = demos.filter(demo => filterValues(industryFilter, demo).includes(input.value)).length;
  });
}

function restoreFiltersFromURL() {
  const params = new URLSearchParams(window.location.search);
  searchInput.value = params.get("q") || "";
  Object.entries(filterParams).forEach(([key, param]) => {
    selections[key].clear();
    params.getAll(param).forEach(value => selections[key].add(value));
  });
}

function saveFiltersToURL() {
  const url = new URL(window.location.href);
  url.searchParams.delete("q");
  if (searchInput.value.trim()) url.searchParams.set("q", searchInput.value.trim());
  Object.entries(filterParams).forEach(([key, param]) => {
    url.searchParams.delete(param);
    selections[key].forEach(value => url.searchParams.append(param, value));
  });
  history.replaceState(null, "", url);
}

function filterDemos() {
  if (catalogState === "ready") {
    Object.entries(selections).forEach(([key, values]) => {
      const available = new Set(key === "areas" ? allDemos.flatMap(demo => demo.solutionAreas)
        : key === "resources" ? resources.map(resource => resource.key)
        : allDemos.flatMap(demo => filterValues(filters.find(filter => filter.key === key), demo)));
      values.forEach(value => { if (!available.has(value)) values.delete(value); });
    });
    updateIndustryOptions();
  }
  updateFilterControls();
  if (catalogState !== "ready") return;
  const query = searchInput.value.trim().toLowerCase();
  const filtered = allDemos.filter(demo => {
    const searchText = [demo.name, demo.description, demo.owner, demo.backupOwner, demo.project, demo.assetType, demo.pod, demo.businessUseCase, demo.businessImpact,
      ...demo.industries, ...demo.solutionAreas, ...demo.products, ...demo.scenarios, ...demo.contributors].join(" ").toLowerCase();
    return (!query || query.split(/\s+/).every(word => searchText.includes(word)))
      && (!selections.areas.size || demo.solutionAreas.some(area => selections.areas.has(area)))
      && filters.every(filter => !selections[filter.key].size || filterValues(filter, demo).some(value => selections[filter.key].has(value)))
      && resources.every(resource => !selections.resources.has(resource.key) || resource.available(demo));
  });
  if (sortSelect.value === "name") filtered.sort((a, b) => a.name.localeCompare(b.name));
  if (sortSelect.value === "owner") filtered.sort((a, b) => a.owner.localeCompare(b.owner) || a.name.localeCompare(b.name));
  renderDemos(filtered);
  saveFiltersToURL();
}

function resetFilters() {
  searchInput.value = "";
  Object.values(selections).forEach(selection => selection.clear());
  closeDropdowns();
  filterDemos();
  if (window.innerWidth <= 900) setFiltersOpen(false);
  searchInput.focus();
}

function setFiltersOpen(open) {
  if (!open) closeDropdowns();
  if (open && window.innerWidth <= 900) setChatOpen(false);
  discoveryPanel.hidden = !open;
  discoveryPanel.closest(".page-shell").classList.toggle("filters-collapsed", !open);
  filterToggle.setAttribute("aria-expanded", String(open));
  const label = open ? "Collapse filters" : "Expand filters";
  document.getElementById("filter-toggle-label").textContent = label;
  filterToggle.setAttribute("aria-label", label);
  filterToggle.title = label;
}

function setChatOpen(open) {
  if (open && window.innerWidth <= 900) setFiltersOpen(false);
  if (!open && chatPanel.contains(document.activeElement)) chatToggle.focus();
  chatPanel.hidden = !open;
  chatPanel.closest(".page-shell").classList.toggle("chat-collapsed", !open);
  chatToggle.setAttribute("aria-expanded", String(open));
  const label = open ? "Collapse demo assistant" : "Open demo assistant";
  chatToggle.setAttribute("aria-label", label);
  chatToggle.title = label;
}

function appendChatMessage(role, message) {
  const entry = document.createElement("div");
  entry.className = `chat-message ${role}`;
  entry.innerHTML = `<span class="chat-speaker">${role === "user" ? "You" : "Demo assistant"}</span><p>${escapeHTML(message)}</p>`;
  chatMessages.appendChild(entry);
}

function detailValue(values) {
  return values.length ? escapeHTML(values.join(", ")) : `<span class="missing-value">${missingValue}</span>`;
}

function openProject(demo, trigger) {
  detailsTrigger = trigger;
  const information = [
    ["Project", [demo.project]], ["Asset type", [demo.assetType]],
    ["Pod", [demo.pod]], ["Industries", demo.industries], ["Solution areas", demo.solutionAreas],
    ["Products, services & topics", demo.products], ["Business scenarios", demo.scenarios],
    ["Primary project owner", [demo.owner]], ["Backup owner", [demo.backupOwner]], ["Contributors", demo.contributors]
  ];
  const sections = [
    ["Business use case", demo.businessUseCase],
    ["Business impact", demo.businessImpact],
    ["Prerequisites", demo.prerequisites.join("\n")],
    ["Deployment instructions", demo.deploymentInstructions]
  ];
  const resourceLinks = [
    ...demo.repositoryUrls.map((url, index) => externalLink(url, `Repository${demo.repositoryUrls.length > 1 ? ` ${index + 1}` : ""}`)),
    ...(demo.videoUrl ? [externalLink(demo.videoUrl, "Watch demo video")] : []),
    ...(demo.deckUrl ? [externalLink(demo.deckUrl, "Presentation deck")] : []),
    ...(demo.deploymentUrl ? [externalLink(demo.deploymentUrl, "Deployment guide")] : []),
    ...demo.otherLinks.map((url, index) => externalLink(url, `Supporting resource ${index + 1}`))
  ];
  document.getElementById("project-content").innerHTML = `
    <div class="eyebrow">SG SE SOLUTION HUB / PROJECT OVERVIEW</div>
    <h2 id="project-title">${escapeHTML(demo.name)}</h2>
    <p class="project-summary">${escapeHTML(demo.description)}</p>
    <dl class="detail-grid">${information.map(([label, values]) => `<div><dt>${label}</dt><dd>${detailValue(values)}</dd></div>`).join("")}</dl>
    ${sections.map(([title, value]) => `<section class="detail-section"><h3>${title}</h3><p>${value ? escapeHTML(value) : `<span class="missing-value">${missingValue}</span>`}</p></section>`).join("")}
    <section class="detail-section"><h3>Project resources</h3>${resourceLinks.length ? `<div class="detail-resources">${resourceLinks.join("")}</div>` : '<p class="missing-value">No resource links provided.</p>'}</section>
    <p class="dialog-note">${demo.sample ? "This is an illustrative sample for previewing the collection. Project details are fictional and resource links are placeholders, not working demos." : "Information is community-maintained. Confirm ownership, prerequisites, and deployment requirements with the project owner before using this demo."}</p>`;
  projectDialog.showModal();
  projectDialog.scrollTop = 0;
}

async function loadDemos() {
  catalogState = "loading";
  demoContainer.setAttribute("aria-busy", "true");
  resultCount.textContent = "Loading the collection...";
  try {
    if (window.location.protocol === "file:") {
      throw new Error("Local file previews cannot fetch catalog/demos.json. Serve this folder over HTTP.");
    }
    const response = await fetch("catalog/demos.json");
    if (!response.ok) throw new Error(`Unable to load demo catalog (HTTP ${response.status}).`);
    const catalog = await response.json();
    if (!Array.isArray(catalog)) throw new Error("Demo catalog must be an array.");
    allDemos = catalog.map(normalizeDemo).filter(Boolean).sort((a, b) => b.approvedOn.localeCompare(a.approvedOn));
    updateSubmissionSuggestions();
    catalogState = "ready";
    const skipped = catalog.length - allDemos.length;
    catalogNotice.hidden = skipped === 0;
    catalogNotice.textContent = skipped ? `${skipped} invalid catalog ${skipped === 1 ? "entry was" : "entries were"} skipped. The remaining demos are available.` : "";
    const legend = document.getElementById("pod-legend");
    legend.querySelectorAll(".pod-key").forEach(key => key.remove());
    podThemes.forEach((theme, pod) => {
      const key = document.createElement("span");
      key.className = "pod-key";
      key.textContent = pod;
      key.style.setProperty("--pod-colour", theme.accent);
      legend.appendChild(key);
    });
    populateFilters();
    const totals = {
      "demo-total": allDemos.length, "nav-count": allDemos.length,
      "area-total": new Set(allDemos.flatMap(demo => demo.solutionAreas).filter(area => area !== missingValue)).size,
      "tech-total": new Set(allDemos.flatMap(demo => demo.products)).size,
      "owner-total": new Set(allDemos.map(demo => demo.owner).filter(owner => owner !== missingValue)).size
    };
    Object.entries(totals).forEach(([id, count]) => { document.getElementById(id).textContent = count; });
    const sampleCount = allDemos.filter(demo => demo.sample).length;
    const sampleNotice = document.getElementById("sample-notice");
    sampleNotice.textContent = `${sampleCount} illustrative sample projects are included to preview the filters and cards. Their details are fictional and resource links are placeholders.`;
    sampleNotice.hidden = sampleCount === 0;
    filterDemos();
  } catch (error) {
    console.error("Demo catalog could not be loaded:", error);
    catalogState = "error";
    setFiltersOpen(true);
    populateFilters();
    updateFilterControls();
    resultCount.textContent = "Unable to load demos";
    catalogNotice.hidden = false;
    if (window.location.protocol === "file:") {
      catalogNotice.innerHTML = 'You opened this page as a local file. Browsers block the demo catalog here. <a href="http://127.0.0.1:8000/#discovery">Open the localhost preview</a> after running <code>python -m http.server 8000 --bind 127.0.0.1</code> in this folder.';
      showMessage("Open the collection over HTTP", "The catalog is available at catalog/demos.json, but a file:// page cannot load it. Use the localhost preview to search and filter the demos.", "Open localhost preview", () => { window.location.href = "http://127.0.0.1:8000/#discovery"; });
    } else {
      catalogNotice.textContent = "The catalog could not be loaded. Search and filters will apply when loading succeeds. Check your connection and try again below.";
      showMessage("The collection couldn't load", "Please try again. If the problem continues, check catalog/demos.json in the community repository.", "Try again", loadDemos);
    }
  } finally {
    demoContainer.setAttribute("aria-busy", "false");
  }
}

searchInput.addEventListener("input", filterDemos);
sortSelect.addEventListener("change", filterDemos);
clearFiltersButton.addEventListener("click", resetFilters);
document.getElementById("toggle-skyline").addEventListener("click", event => {
  const paused = document.querySelector(".hero").classList.toggle("skyline-paused");
  const label = paused ? "Play skyline animation" : "Pause skyline animation";
  event.currentTarget.setAttribute("aria-label", label);
  event.currentTarget.title = label;
  event.currentTarget.querySelector("use").setAttribute("href", paused ? "#icon-play" : "#icon-pause");
});
filterToggle.addEventListener("click", () => setFiltersOpen(filterToggle.getAttribute("aria-expanded") !== "true"));
chatToggle.addEventListener("click", () => {
  const open = chatToggle.getAttribute("aria-expanded") !== "true";
  setChatOpen(open);
  if (open) chatInput.focus();
});
chatInput.addEventListener("input", () => chatInput.setCustomValidity(""));
chatForm.addEventListener("submit", event => {
  event.preventDefault();
  const message = chatInput.value.trim();
  if (!message || message.length > 500) {
    chatInput.setCustomValidity(message ? "Keep your message within 500 characters." : "Enter a message to try the chat preview.");
    chatInput.reportValidity();
    return;
  }
  appendChatMessage("user", message);
  appendChatMessage("assistant", "This is a placeholder chat, not a connected AI assistant. For now, use the search above the demo cards and the filters on the left to find a solution.");
  chatInput.value = "";
  chatSuggestions.hidden = true;
  chatScroll.scrollTop = chatScroll.scrollHeight;
  chatInput.focus();
});
chatSuggestions.querySelectorAll("button").forEach(button => {
  button.addEventListener("click", () => {
    chatInput.value = button.textContent.trim();
    chatInput.setCustomValidity("");
    chatForm.requestSubmit();
  });
});
window.matchMedia("(max-width: 900px)").addEventListener("change", event => {
  if (event.matches) {
    setFiltersOpen(false);
    setChatOpen(false);
  }
});
document.querySelectorAll('a[href="#discovery"]').forEach(link => link.addEventListener("click", () => setFiltersOpen(true)));
document.getElementById("close-dialog").addEventListener("click", () => projectDialog.close());
projectDialog.addEventListener("close", () => { if (detailsTrigger?.isConnected) detailsTrigger.focus(); });
projectDialog.addEventListener("click", event => { if (event.target === projectDialog) projectDialog.close(); });
document.addEventListener("click", event => { if (!discoveryPanel.contains(event.target)) closeDropdowns(); });
document.addEventListener("keydown", event => {
  if (event.key === "Escape") {
    const dropdown = discoveryPanel.querySelector("details[open]");
    if (dropdown) {
      dropdown.open = false;
      dropdown.querySelector("summary").focus();
    }
  }
});
document.querySelectorAll("[data-view]").forEach(button => {
  button.addEventListener("click", () => {
    demoContainer.classList.toggle("list-view", button.dataset.view === "list");
    document.querySelectorAll("[data-view]").forEach(control => control.setAttribute("aria-pressed", control === button));
  });
});
window.addEventListener("popstate", () => {
  restoreFiltersFromURL();
  filterDemos();
});
window.addEventListener("resize", positionOpenFilter);
window.addEventListener("scroll", positionOpenFilter, { passive: true });
restoreFiltersFromURL();
populateFilters();
updateFilterControls();
const siteHeader = document.querySelector(".site-header");
new ResizeObserver(() => {
  document.documentElement.style.setProperty("--header-height", `${siteHeader.getBoundingClientRect().height}px`);
  positionOpenFilter();
}).observe(siteHeader);
setFiltersOpen(window.innerWidth > 900 || window.location.hash === "#discovery");
setChatOpen(window.innerWidth > 1280);
loadDemos();

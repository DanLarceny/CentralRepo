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
const filters = [
  { key: "industry", label: "Industry", values: demo => [demo.industry] },
  { key: "products", label: "Products & topics", values: demo => demo.products },
  { key: "scenarios", label: "Business scenario", values: demo => demo.scenarios },
  { key: "owner", label: "Project owner", values: demo => [demo.owner] }
];
const resources = [
  { key: "repository", label: "Repository", icon: "code", available: demo => demo.repositoryUrls.length > 0 },
  { key: "video", label: "Demo video", icon: "play", available: demo => Boolean(demo.videoUrl) },
  { key: "deck", label: "Presentation deck", icon: "deck", available: demo => Boolean(demo.deckUrl) },
  { key: "deployment", label: "Deployment guide", icon: "book", available: demo => Boolean(demo.deploymentInstructions || demo.deploymentUrl) }
];
const industryThemes = new Map([
  ["FSI", { tint: "#14344b", accent: "#8ed3ff" }],
  ["Central Government", { tint: "#432a23", accent: "#ffaf98" }],
  ["Public Sector", { tint: "#293d1c", accent: "#b5df7a" }],
  ["GLC", { tint: "#42391c", accent: "#ffda75" }]
]);
const neutralTheme = { tint: "#29313a", accent: "#c2cbd5" };
const selections = Object.fromEntries(["areas", ...filters.map(filter => filter.key), "resources"].map(key => [key, new Set()]));
let allDemos = [];
let catalogState = "loading";
let detailsTrigger = null;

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

function canonicalArea(area) {
  const normalized = area.replaceAll("&", "and").replace(/\s+/g, " ").trim();
  return solutionAreas.find(value => value.toLowerCase() === normalized.toLowerCase()) || normalized;
}

function canonicalIndustry(value) {
  const normalized = text(value).replace(/\s+/g, " ").toLowerCase();
  if (!normalized || normalized === missingValue.toLowerCase()) return missingValue;
  if (normalized === "financial services") return "FSI";
  const industry = [...industryThemes.keys()].find(name => name.toLowerCase() === normalized);
  if (!industry) throw new Error(`Unsupported industry "${text(value)}". Choose FSI, Central Government, Public Sector, or GLC.`);
  return industry;
}

function normalizeDemo(demo, index) {
  if (!demo || ["name", "description", "owner"].some(key => !text(demo[key]))) {
    throw new Error(`Catalog entry ${index + 1} needs a name, description, and owner.`);
  }
  const areas = strings(demo.solutionAreas ?? demo.solutionArea).map(canonicalArea);
  if (!areas.length) throw new Error(`Catalog entry ${index + 1} needs at least one solution area.`);
  const tags = strings(demo.tags);
  return {
    sample: demo.sample === true,
    name: text(demo.name),
    description: text(demo.description),
    owner: text(demo.owner),
    solutionAreas: [...new Set(areas)],
    industry: canonicalIndustry(demo.industry),
    products: strings([...strings(demo.productsAndServices), ...tags]),
    scenarios: strings(demo.scenarios),
    repositoryUrls: [...new Set(strings([...strings(demo.repositoryUrls), ...strings(demo.repositoryUrl)]).map(safeURL).filter(Boolean))],
    videoUrl: safeURL(demo.videoUrl),
    deckUrl: safeURL(demo.deckUrl),
    deploymentUrl: safeURL(demo.deploymentUrl),
    deploymentInstructions: text(demo.deploymentInstructions),
    prerequisites: strings(demo.prerequisites),
    contributors: strings(demo.contributors),
    businessUseCase: text(demo.businessUseCase),
    businessImpact: text(demo.businessImpact)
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
  const areas = [...new Set([...solutionAreas, ...allDemos.flatMap(demo => demo.solutionAreas)])];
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
    const values = filter.key === "industry"
      ? [...industryThemes.keys(), ...(allDemos.some(demo => demo.industry === missingValue) ? [missingValue] : [])]
      : [...new Set(allDemos.flatMap(demo => filterValues(filter, demo)))].sort((a, b) => a.localeCompare(b));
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
      if (filter.key === "industry") {
        const theme = industryThemes.get(value) || neutralTheme;
        name.className = "industry-key";
        name.style.setProperty("--industry-colour", theme.accent);
        checkbox.disabled = catalogState !== "ready" || count.textContent === "0";
      }
      label.append(checkbox, name, count);
      options.appendChild(label);
    });
    dropdown.append(summary, options);
    dropdown.addEventListener("toggle", () => {
      if (dropdown.open) closeDropdowns(dropdown);
    });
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

function closeDropdowns(except) {
  metadataContainer.querySelectorAll("details[open]").forEach(dropdown => {
    if (dropdown !== except) dropdown.open = false;
  });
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
  const fragment = document.createDocumentFragment();
  demos.forEach((demo, index) => {
    const card = document.createElement("article");
    card.className = "demo-card";
    card.style.setProperty("--card-delay", `${Math.min(index, 5) * 45}ms`);
    const theme = industryThemes.get(demo.industry) || neutralTheme;
    card.style.setProperty("--tint", theme.tint);
    card.style.setProperty("--accent", theme.accent);
    const initials = demo.owner.split(/\s+/).slice(0, 2).map(part => part[0]).join("").toUpperCase();
    const availableResources = resources.filter(resource => resource.key !== "repository" && resource.available(demo));
    card.innerHTML = `
      <div class="card-banner" aria-hidden="true"><span class="banner-label">${demo.sample ? "Illustrative sample" : "SG STU Community"}</span>${icon("layers", "icon demo-glyph")}</div>
      <div class="card-body">
        <div class="area-badges">${demo.solutionAreas.map(area => `<span class="solution-area">${escapeHTML(area)}</span>`).join("")}</div>
        <h3>${escapeHTML(demo.name)}</h3>
        <div class="industry-label${demo.industry === missingValue ? " unspecified" : ""}">${escapeHTML(demo.industry === missingValue ? "Industry not specified" : demo.industry)}</div>
        <p class="description">${escapeHTML(demo.description)}</p>
        ${demo.sample ? '<p class="sample-card-note">Sample project. Resource links are placeholders.</p>' : ""}
        ${demo.scenarios.length ? `<div class="card-scenarios">${escapeHTML(demo.scenarios.join(" / "))}</div>` : ""}
        <div class="tags">${demo.products.map(product => `<span class="tag">${escapeHTML(product)}</span>`).join("")}</div>
        ${availableResources.length ? `<div class="card-resources">${availableResources.map(resource => `<span>${icon(resource.icon)}${resource.label}</span>`).join("")}</div>` : ""}
        <div class="card-owner"><span class="avatar" aria-hidden="true">${escapeHTML(initials)}</span><span><span class="owner-label">Project owner</span> ${escapeHTML(demo.owner)}</span></div>
      </div>
      <div class="actions">${demo.repositoryUrls.length ? externalLink(demo.repositoryUrls[0], "Repository", `View repository for ${demo.name}`) : ""}<button class="details-button" type="button" aria-label="${escapeHTML(`View details for ${demo.name}`)}" aria-haspopup="dialog">View details <span aria-hidden="true">&#8594;</span></button></div>`;
    card.querySelector(".details-button").addEventListener("click", event => openProject(demo, event.currentTarget));
    fragment.appendChild(card);
  });
  demoContainer.appendChild(fragment);
}

function filterDemos() {
  updateFilterControls();
  if (catalogState !== "ready") return;
  const query = searchInput.value.trim().toLowerCase();
  const filtered = allDemos.filter(demo => {
    const searchText = [demo.name, demo.description, demo.owner, demo.industry, demo.businessUseCase, demo.businessImpact,
      ...demo.solutionAreas, ...demo.products, ...demo.scenarios, ...demo.contributors].join(" ").toLowerCase();
    return (!query || searchText.includes(query))
      && (!selections.areas.size || demo.solutionAreas.some(area => selections.areas.has(area)))
      && filters.every(filter => !selections[filter.key].size || filterValues(filter, demo).some(value => selections[filter.key].has(value)))
      && resources.every(resource => !selections.resources.has(resource.key) || resource.available(demo));
  });
  if (sortSelect.value === "name") filtered.sort((a, b) => a.name.localeCompare(b.name));
  if (sortSelect.value === "owner") filtered.sort((a, b) => a.owner.localeCompare(b.owner) || a.name.localeCompare(b.name));
  renderDemos(filtered);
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
  return values.length ? escapeHTML(values.join(", ")) : `<span class="missing-value">Not provided</span>`;
}

function openProject(demo, trigger) {
  detailsTrigger = trigger;
  const information = [
    ["Industry", [demo.industry]], ["Solution areas", demo.solutionAreas],
    ["Products, services & topics", demo.products], ["Business scenarios", demo.scenarios],
    ["Primary project owner", [demo.owner]], ["Contributors", demo.contributors]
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
    ...(demo.deploymentUrl ? [externalLink(demo.deploymentUrl, "Deployment guide")] : [])
  ];
  document.getElementById("project-content").innerHTML = `
    <div class="eyebrow">SG STU COMMUNITY / PROJECT OVERVIEW</div>
    <h2 id="project-title">${escapeHTML(demo.name)}</h2>
    <p class="project-summary">${escapeHTML(demo.description)}</p>
    <dl class="detail-grid">${information.map(([label, values]) => `<div><dt>${label}</dt><dd>${detailValue(values)}</dd></div>`).join("")}</dl>
    ${sections.map(([title, value]) => `<section class="detail-section"><h3>${title}</h3><p>${value ? escapeHTML(value) : '<span class="missing-value">Not provided</span>'}</p></section>`).join("")}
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
    allDemos = catalog.map(normalizeDemo);
    catalogState = "ready";
    catalogNotice.hidden = true;
    industryThemes.forEach((theme, industry) => {
      const key = document.createElement("span");
      key.className = "industry-key";
      key.textContent = industry;
      key.style.setProperty("--industry-colour", theme.accent);
      document.getElementById("industry-legend").appendChild(key);
    });
    populateFilters();
    const totals = {
      "demo-total": allDemos.length, "nav-count": allDemos.length,
      "area-total": new Set(allDemos.flatMap(demo => demo.solutionAreas)).size,
      "tech-total": new Set(allDemos.flatMap(demo => demo.products)).size,
      "owner-total": new Set(allDemos.map(demo => demo.owner)).size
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
document.addEventListener("click", event => { if (!metadataContainer.contains(event.target)) closeDropdowns(); });
document.addEventListener("keydown", event => {
  if (event.key === "Escape") {
    const dropdown = metadataContainer.querySelector("details[open]");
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
populateFilters();
updateFilterControls();
const siteHeader = document.querySelector(".site-header");
new ResizeObserver(() => {
  document.documentElement.style.setProperty("--header-height", `${siteHeader.getBoundingClientRect().height}px`);
}).observe(siteHeader);
setFiltersOpen(window.innerWidth > 900 || window.location.hash === "#discovery");
setChatOpen(window.innerWidth > 1280);
loadDemos();

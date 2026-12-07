"use strict";

const $ = (id) => document.getElementById(id);
let state = null;

async function api(path, body = undefined) {
  const options = body === undefined
    ? { method: "POST" }
    : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const response = await fetch(path, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}

function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attrs)) {
    if (name === "className") node.className = value;
    else if (name === "text") node.textContent = value;
    else if (typeof value === "boolean") node[name] = value;
    else node.setAttribute(name, value);
  }
  node.append(...children.filter((child) => child !== null && child !== undefined && child !== false));
  return node;
}

function showBanner(message, kind = "info") {
  const banner = $("banner");
  banner.textContent = message;
  banner.className = `banner ${kind}`;
}

function hideBanner() {
  $("banner").className = "banner hidden";
}

function showStatus(message, kind = "info") {
  const status = $("status-message");
  status.textContent = message;
  status.title = message;
  status.className = `status-message ${kind}`;
}

async function run(action) {
  try {
    await action();
  } catch (err) {
    showStatus(err.message, "error");
  }
}

function render(next) {
  state = next;
  renderReleases();
  renderCategories();
  renderApps();
  renderNotes();
}

function renderReleases() {
  const select = $("release-select");
  select.replaceChildren(...state.releases.map((release) => new Option(release.tag, release.tag)));
  select.value = state.selected_version;
  const info = state.release_info;
  const releaseText = info.source === "live"
    ? "releases live from GitHub"
    : `releases from cache (${info.fetched_at || "unknown time"})`;
  const catalogueText = state.catalogue_info.source === "live" ? "catalogue live" : "catalogue from cache";
  $("source-note").textContent = `${releaseText} · ${catalogueText} · export format: ${state.export_format}`;
}

function renderCategories() {
  const filter = $("category-filter");
  const previous = filter.value;
  const categories = [...new Set(state.apps.map((app) => app.category))].sort((a, b) => a.localeCompare(b));
  filter.replaceChildren(
    new Option("All categories", ""),
    ...categories.map((category) => new Option(category, category)),
  );
  filter.value = categories.includes(previous) ? previous : "";
}

function visibleApps() {
  if (!state) return [];
  const term = $("search").value.trim().toLowerCase();
  const category = $("category-filter").value;
  const selectedOnly = $("selected-only").checked;
  return state.apps.filter((app) => {
    if (selectedOnly && !app.selected) return false;
    if (category && app.category !== category) return false;
    if (!term) return true;
    return [app.name, app.key, app.description, app.category, app.winget, app.choco]
      .some((value) => (value || "").toLowerCase().includes(term));
  });
}

function initialsFor(name) {
  const words = name.replace(/[^\p{L}\p{N}\s]/gu, " ").trim().split(/\s+/).filter(Boolean);
  if (!words.length) return "?";
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase();
  return (words[0][0] + words[1][0]).toUpperCase();
}

function appIcon(app) {
  const variant = [...app.key].reduce((sum, char) => sum + char.charCodeAt(0), 0) % 3;
  const fallback = el("span", { className: `app-icon icon-${variant}`, text: initialsFor(app.name), "aria-hidden": "true" });
  if (!app.link) return fallback;
  const img = el("img", {
    className: "app-icon app-icon-img",
    src: `/api/icon/${encodeURIComponent(app.key)}`,
    alt: "",
    loading: "lazy",
  });
  img.addEventListener("error", () => img.replaceWith(fallback));
  return img;
}

function appRow(app) {
  const ids = [app.winget && `winget: ${app.winget}`, app.choco && `choco: ${app.choco}`].filter(Boolean).join("   ");
  return el("div", { className: app.selected ? "app-row selected" : "app-row" }, [
    el("label", { className: "app-label" }, [
      el("input", { type: "checkbox", checked: app.selected, "data-key": app.key }),
      appIcon(app),
      el("div", {}, [
        el("div", { className: "app-name" }, [
          app.name,
          el("span", { className: "badge", text: app.category }),
          app.foss ? el("span", { className: "badge", text: "FOSS" }) : null,
        ]),
        app.description ? el("div", { className: "app-desc", text: app.description }) : null,
        ids ? el("div", { className: "app-ids", text: ids }) : null,
      ]),
    ]),
    app.link ? el("a", { href: app.link, target: "_blank", rel: "noopener noreferrer", text: "Website" }) : null,
  ]);
}

function renderApps() {
  const list = visibleApps();
  const container = $("app-list");
  if (!list.length) {
    container.replaceChildren(el("p", { className: "muted", text: "No applications match the current filter." }));
  } else {
    const groups = new Map();
    for (const app of list) {
      if (!groups.has(app.category)) groups.set(app.category, []);
      groups.get(app.category).push(app);
    }
    container.replaceChildren(...[...groups].map(([category, items]) =>
      el("section", { className: "category" }, [
        el("h2", { text: `${category} (${items.length})` }),
        ...items.map(appRow),
      ])));
  }
  updateCounts();
  updateStickyCategory();
}

function updateStickyCategory() {
  const card = $("sticky-category");
  const sections = [...document.querySelectorAll("#app-list .category")];
  card.classList.toggle("hidden", !sections.length);
  if (!sections.length) return;
  const cardBottom = card.getBoundingClientRect().bottom;
  let current = sections[0];
  for (const section of sections) {
    if (section.getBoundingClientRect().top > cardBottom) break;
    current = section;
  }
  const title = current.querySelector("h2").textContent;
  if (card.textContent !== title) card.textContent = title;
}

let stickyFrame = 0;
window.addEventListener("scroll", () => {
  if (stickyFrame) return;
  stickyFrame = requestAnimationFrame(() => {
    stickyFrame = 0;
    updateStickyCategory();
  });
}, { passive: true });

function updateCounts() {
  const selected = state.apps.filter((app) => app.selected).length;
  const shown = visibleApps().length;
  let text = `${selected} selected of ${state.apps.length} · ${shown} shown`;
  if (state.selected_outside_release) {
    text += ` · ${state.selected_outside_release} saved selections are not in this release (kept, not exported)`;
  }
  $("counts").textContent = text;
}

function renderNotes() {
  $("dirty-note").textContent = state.dirty ? "Unsaved changes" : "All changes saved";
  const messages = [...(state.warnings || [])];
  if (state.release_info.error) messages.push(`Release list could not be refreshed: ${state.release_info.error}`);
  if (state.catalogue_info.error) messages.push(`Catalogue could not be refreshed: ${state.catalogue_info.error}`);
  if (messages.length) showBanner(messages.join(" "), "warning");
  else hideBanner();
  renderImportReport(state.import_report);
}

function renderImportReport(report) {
  const panel = $("import-report");
  if (!report) {
    panel.className = "panel hidden";
    return;
  }
  const lists = [];
  if (report.unknown.length) lists.push(el("div", {}, [`Not recognised for this release (${report.unknown.length}):`, el("ul", {}, report.unknown.map((item) => el("li", { text: item })))]));
  if (report.unsupported.length) lists.push(el("div", {}, [`Not supported by this manager (${report.unsupported.length}):`, el("ul", {}, report.unsupported.map((item) => el("li", { text: item })))]));
  panel.replaceChildren(
    el("strong", { text: `Imported ${report.imported} applications (${report.format} format). Save to keep them.` }),
    ...lists,
  );
  panel.className = "panel";
}

async function onToggle(event) {
  const input = event.target;
  if (!(input instanceof HTMLInputElement) || input.type !== "checkbox") return;
  const key = input.dataset.key;
  const selected = input.checked;
  input.disabled = true;
  try {
    const next = await api("/api/selection", { keys: [key], selected });
    input.closest(".app-row").classList.toggle("selected", selected);
    const app = state.apps.find((item) => item.key === key);
    if (app) app.selected = selected;
    state.dirty = next.dirty;
    state.selected_outside_release = next.selected_outside_release;
    updateCounts();
    renderNotes();
  } catch (err) {
    input.checked = !selected;
    showStatus(err.message, "error");
  } finally {
    input.disabled = false;
  }
}

async function applySelection(keys, selected) {
  if (!keys.length) return;
  render(await api("/api/selection", { keys, selected }));
}

async function exportConfig() {
  const result = await api("/api/export", {});
  downloadJson(result.config, result.filename);

  const command = result.launch_command;
  const copy = el("button", { className: "btn", text: "Copy command" });
  copy.addEventListener("click", () => navigator.clipboard.writeText(command));
  const panel = $("export-result");
  panel.replaceChildren(
    el("strong", { text: `Exported ${result.exported_count} applications to ${result.filename}` }),
    result.skipped_count ? el("div", { className: "muted", text: `${result.skipped_count} selected applications are not in this release and were skipped.` }) : null,
    el("div", { className: "muted", text: "Saved copy:" }),
    el("code", { text: result.path }),
    el("div", { className: "muted", text: "Run WinUtil with this config:" }),
    el("pre", { text: command }),
    copy,
    el("div", { className: "muted", text: "The command downloads this release's winutil.ps1 from GitHub and passes the saved file to it." }),
  );
  panel.className = "panel";
  showStatus(`Export ready: ${result.filename}`, "success");
}

async function importConfig(file) {
  const content = await file.text();
  render(await api("/api/import", { content }));
  showStatus(`Imported ${state.import_report.imported} applications. Save to keep them.`, "success");
}

async function refreshData() {
  const result = await api("/api/refresh", {});
  render(result.state);
  const diff = result.diff;
  const message = diff
    ? `Refreshed. Catalogue changes: ${diff.added.length} added, ${diff.removed.length} removed, ${diff.unchanged} unchanged.`
    : "Refreshed the release list and catalogue.";
  showStatus(message, state.warnings.length || state.release_info.error || state.catalogue_info.error ? "warning" : "success");
}

function bind() {
  $("search").addEventListener("input", () => { renderApps(); });
  $("category-filter").addEventListener("change", () => { renderApps(); });
  $("selected-only").addEventListener("change", () => { renderApps(); });
  $("app-list").addEventListener("change", (event) => run(() => onToggle(event)));
  $("release-select").addEventListener("change", (event) => run(async () => {
    render(await api("/api/version", { tag: event.target.value }));
  }));
  $("refresh-btn").addEventListener("click", () => run(refreshData));
  $("select-shown").addEventListener("click", () => run(() => applySelection(visibleApps().map((app) => app.key), true)));
  $("clear-shown").addEventListener("click", () => run(() => applySelection(visibleApps().map((app) => app.key), false)));
  $("clear-all").addEventListener("click", () => run(async () => {
    render(await api("/api/selection/clear", {}));
  }));
  $("save-btn").addEventListener("click", () => run(async () => {
    const result = await api("/api/save", {});
    render(result.state);
    showStatus(`Saved to ${result.path}`, "success");
  }));
  $("export-btn").addEventListener("click", () => run(exportConfig));
  $("import-file").addEventListener("change", (event) => {
    const file = event.target.files[0];
    event.target.value = "";
    if (file) run(() => importConfig(file));
  });
}

const THEME_KEY = "winutil-manager-theme-v2";
const HEX_COLOR = /^#[0-9a-f]{6}$/i;
const DEFAULT_COLORS = {
  dominant: "#f2e4cc",
  secondary: "#fff8ec",
  accent: "#f07a2e",
  complement: "#f5c542",
  text: "#111111",
  muted: "#4d463b",
};
const CSS_VARS = { dominant: "dominant", secondary: "secondary", accent: "accent", complement: "accent-2", text: "text", muted: "muted" };
const THEME_FIELDS = [
  { key: "dominant", label: "Dominant (60%)", hint: "Page background and raised cards" },
  { key: "secondary", label: "Secondary (30%)", hint: "Header, panels and input wells" },
  { key: "accent", label: "Accent (10%)", hint: "Buttons, checkmarks and highlights" },
  { key: "complement", label: "Complementary", hint: "App icons and success states" },
  { key: "text", label: "Text", hint: "Main text" },
  { key: "muted", label: "Muted text", hint: "Hints and secondary text" },
];
let theme = loadTheme();

function hexToRgb(hex) {
  const value = parseInt(hex.slice(1), 16);
  return [(value >> 16) & 255, (value >> 8) & 255, value & 255];
}

function inkFor(hex) {
  const [r, g, b] = hexToRgb(hex);
  return (0.299 * r + 0.587 * g + 0.114 * b) / 255 > 0.6 ? DEFAULT_COLORS.text : "#ffffff";
}

function applyTheme(current) {
  const style = document.documentElement.style;
  for (const [key, cssName] of Object.entries(CSS_VARS)) style.setProperty(`--${cssName}`, current.colors[key]);
  style.setProperty("--accent-ink", inkFor(current.colors.accent));
}

function parseTheme(data, strict) {
  if (!data || typeof data !== "object" || !data.colors || typeof data.colors !== "object") {
    throw new Error('Not a theme file: expected a "colors" object.');
  }
  const colors = {};
  for (const key of Object.keys(DEFAULT_COLORS)) {
    const value = data.colors[key];
    if (typeof value === "string" && HEX_COLOR.test(value)) colors[key] = value.toLowerCase();
    else if (strict) throw new Error(`Theme colour "${key}" must be a hex value such as #7b5cd6.`);
    else colors[key] = DEFAULT_COLORS[key];
  }
  const name = typeof data.name === "string" && data.name.trim() ? data.name.trim().slice(0, 60) : "Custom";
  return { name, colors };
}

function loadTheme() {
  try {
    return parseTheme(JSON.parse(localStorage.getItem(THEME_KEY)), false);
  } catch {
    return { name: "Cream", colors: { ...DEFAULT_COLORS } };
  }
}

function saveTheme() {
  try {
    localStorage.setItem(THEME_KEY, JSON.stringify(theme));
  } catch {
    // Storage may be blocked; the theme still applies for this page session.
  }
}

function renderThemeFields() {
  const fields = THEME_FIELDS.map((field) => {
    const input = el("input", {
      type: "color",
      value: theme.colors[field.key],
      "data-theme-key": field.key,
      "aria-label": field.label,
    });
    input.addEventListener("input", () => {
      theme.colors[field.key] = input.value;
      theme.name = "Custom";
      applyTheme(theme);
      saveTheme();
    });
    return el("div", { className: "theme-field" }, [
      input,
      el("div", {}, [
        el("div", { className: "app-name", text: field.label }),
        el("div", { className: "hint", text: field.hint }),
      ]),
    ]);
  });
  $("theme-fields").replaceChildren(...fields);
}

function setTheme(next) {
  theme = next;
  applyTheme(theme);
  saveTheme();
  for (const input of document.querySelectorAll("[data-theme-key]")) {
    input.value = theme.colors[input.dataset.themeKey];
  }
}

function downloadJson(data, filename) {
  const blob = new Blob([JSON.stringify(data, null, 2) + "\n"], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = el("a", { href: url, download: filename });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function exportTheme() {
  const slug = theme.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "custom";
  const filename = `winutil-theme-${slug}.json`;
  downloadJson({ name: theme.name, version: 1, split: { dominant: 60, secondary: 30, accent: 10 }, colors: theme.colors }, filename);
  showStatus(`Theme exported as ${filename}`, "success");
}

async function importTheme(file) {
  let parsed;
  try {
    parsed = JSON.parse(await file.text());
  } catch {
    throw new Error("Theme file is not valid JSON.");
  }
  setTheme(parseTheme(parsed, true));
  showStatus(`Imported theme "${theme.name}".`, "success");
}

function bindTheme() {
  $("theme-btn").addEventListener("click", () => $("theme-panel").classList.toggle("hidden"));
  $("theme-reset").addEventListener("click", () => setTheme({ name: "Cream", colors: { ...DEFAULT_COLORS } }));
  $("theme-export").addEventListener("click", () => exportTheme());
  $("theme-import").addEventListener("change", (event) => {
    const file = event.target.files[0];
    event.target.value = "";
    if (file) run(() => importTheme(file));
  });
}

applyTheme(theme);
renderThemeFields();
bindTheme();
bind();
run(async () => render(await api("/api/state")));

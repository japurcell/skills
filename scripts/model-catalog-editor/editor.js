const LANES = ["Premium", "Hard", "Normal", "Simple"];
const UNASSIGNED = "Not assigned";
const EFFORTS = {host_default: "Host default", low: "Low", medium: "Medium", high: "High", xhigh: "Extra high", max: "Max", ultra: "Ultra"};
const POLICIES = {automatic: "Automatic", explicit_only: "Explicit only", prohibited: "Prohibited"};
const PURPOSES = {
  Premium: "Only when explicitly authorized",
  Hard: "Architecture, complex diagnosis, and high-stakes decisions",
  Normal: "Implementation, routine reviews, and reproducible bugs",
  Simple: "Lookups, mechanical changes, and straightforward checks",
  [UNASSIGNED]: "Available to assign. Never selected automatically.",
};
const EXAMPLES = {
  Premium: "A consequential review explicitly authorized by the user for Premium.",
  Hard: "Diagnose a race across processes or assess a consequential security decision.",
  Normal: "Implement an ordinary fix or review a reproducible bug.",
  Simple: "Look up a setting or make a mechanical change with clear requirements.",
  [UNASSIGNED]: "Assign a model to a category to consider it for routing.",
};
const PROVIDERS = {OpenAI: "openai", Anthropic: "anthropic", Google: "google", Microsoft: "microsoft", xAI: "xai"};
const $ = selector => document.querySelector(selector);
const own = (record, key) => Object.hasOwn(record, key);
const memberships = (draft, id) => LANES.filter(lane => draft.categories[lane].models.some(chip => chip.id === id));
const normalized = id => id.toLowerCase().replaceAll(" ", "-");
const setRecord = (record, id, value) => Object.defineProperty(record, id, {value, configurable: true, enumerable: true, writable: true});
const orderEqual = (a, b) => JSON.stringify(a) === JSON.stringify(b);

function equal(a, b) {
  if (a === b) return true;
  if (!a || !b || typeof a !== "object" || typeof b !== "object" || Array.isArray(a) !== Array.isArray(b)) return false;
  return Object.keys(a).length === Object.keys(b).length &&
    Object.keys(a).every(key => own(b, key) && equal(a[key], b[key]));
}

function removeMembership(draft, lane, id) {
  const category = draft.categories[lane];
  category.models = category.models.filter(chip => chip.id !== id);
}

function identityCollision(draft, id, previous) {
  return (own(draft.models, id) && id !== previous) ||
    Object.keys(draft.retired_models).some(key => key !== previous && normalized(key) === normalized(id));
}

function applyAction(draft, action) {
  const {type, id, lane} = action;
  switch (type) {
    case "batch":
      action.actions.forEach(item => applyAction(draft, item));
      break;
    case "default":
      draft.categories[lane].default_effort = action.effort;
      break;
    case "remove":
      removeMembership(draft, lane, id);
      break;
    case "place": {
      if (lane === UNASSIGNED) {
        LANES.forEach(name => removeMembership(draft, name, id));
        break;
      }
      if (action.anchor === id) break;
      const list = draft.categories[lane].models;
      const existing = list.find(chip => chip.id === id);
      if (LANES.includes(action.from) && action.from !== lane && !action.copy) removeMembership(draft, action.from, id);
      removeMembership(draft, lane, id);
      const destination = draft.categories[lane].models;
      const anchor = destination.findIndex(chip => chip.id === action.anchor);
      destination.splice(anchor < 0 ? destination.length : anchor + Number(action.after), 0, existing ?? {id});
      break;
    }
    case "membership": {
      const destination = draft.categories[lane].models;
      const existing = destination.findIndex(chip => chip.id === id);
      if (!action.assigned) {
        removeMembership(draft, lane, id);
        break;
      }
      if (existing >= 0) destination.splice(existing, 1);
      const chip = action.effort ? {id, effort: action.effort} : {id};
      destination.splice(Math.max(0, action.rank - 1), 0, chip);
      break;
    }
    case "model": {
      const previous = action.previous;
      if (!id.trim() || identityCollision(draft, id, previous)) throw new Error("Enter a unique, nonempty model ID.");
      if (previous && previous !== id) {
        for (const category of Object.values(draft.categories)) {
          for (const chip of category.models) if (chip.id === previous) chip.id = id;
        }
        delete draft.models[previous];
      }
      if (action.restore) delete draft.retired_models[action.restore];
      setRecord(draft.models, id, structuredClone(action.record));
      break;
    }
    case "retire":
      setRecord(draft.retired_models, id, {
        ...(draft.retired_models[id] ?? {}),
        display_name: draft.models[id].display_name,
        rates: structuredClone(draft.models[id].rates),
        retired_on: action.date,
      });
      delete draft.models[id];
      LANES.forEach(name => removeMembership(draft, name, id));
      break;
    default:
      throw new Error(`Unknown draft action: ${type}`);
  }
}

export function edit(draft, action) {
  const next = structuredClone(draft);
  applyAction(next, action);
  return next;
}

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value == null) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "checked" || key === "disabled" || key === "value") node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.flat(Infinity).filter(value => value != null));
  return node;
}

const ICON_PATHS = {
  theme: "M12 3v2m0 14v2M3 12h2m14 0h2M5.6 5.6 7 7m10 10 1.4 1.4m0-12.8L17 7M7 17l-1.4 1.4M16 12a4 4 0 1 0-8 0 4 4 0 0 0 8 0Z",
  moon: "M20.5 14A8.5 8.5 0 0 1 10 3.5 8.5 8.5 0 1 0 20.5 14Z",
  updates: "M4 4v5h5m11 11v-5h-5M4 9a8 8 0 0 1 13-4l3 4M4 15l3 4a8 8 0 0 0 13-4",
  undo: "m9 5-5 5 5 5M4 10h9a6 6 0 0 1 6 6v2",
  redo: "m15 5 5 5-5 5m5-5h-9a6 6 0 0 0-6 6v2",
  check: "m4 12 5 5L20 6",
  filter: "M3 7h7m4 0h7M3 17h11m4 0h3M10 4v6m8 4v6",
  add: "M12 5v14M5 12h14",
  play: "m7 4 13 8-13 8V4Z",
  bulb: "M9 20h6m-6-3h6v-2.5a6 6 0 1 0-6 0V17Zm3 0v-6",
  lock: "M7 10V7a5 5 0 0 1 10 0v3M5 10h14v11H5z",
  override: "M4 7h6m4 0h6M4 17h10m4 0h2M10 4v6m8 4v6",
  tray: "M3 5h18v14H3zM3 13h5l2 3h4l2-3h5",
  archive: "M4 8v12h16V8M3 4h18v4H3zM9 12h6",
  close: "m6 6 12 12M18 6 6 18",
};

function icon(name) {
  const namespace = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(namespace, "svg");
  svg.setAttribute("class", "ui-icon");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(namespace, "path");
  path.setAttribute("d", ICON_PATHS[name]);
  svg.append(path);
  return svg;
}

function button(label, onclick, attrs = {}, content = label) {
  return el("button", {type: "button", onclick, ...attrs}, content);
}

function select(label, choices, value, attrs = {}) {
  const control = el("select", {"aria-label": label, ...attrs});
  for (const [key, name] of Object.entries(choices)) control.append(el("option", {value: key}, name));
  control.value = value;
  return control;
}

let base;
let draft;
let revision;
let token;
let preview;
let generation = 0;
let lastPreview;
let previewController;
let saving = false;
let readOnly = false;
let view = {theme: "system", comparison_mode: "rates", workload: {input_tokens: 50_000, output_tokens: 5_000}};
const before = [];
const after = [];
const filters = {provider: "", policy: "", assigned: ""};
let expanded = false;
let drag;
let inspectorReturn;
let dialogReturn;
let conflict;
let conflictCatalog;
let needsReload = false;

async function api(endpoint, body, signal) {
  const response = await fetch(`/api/${endpoint}`, body === undefined ? {signal} : {
    method: "POST",
    headers: {"Content-Type": "application/json", "X-Catalog-Token": token},
    body: JSON.stringify(body), signal,
  });
  const data = await response.json();
  if (!response.ok) throw Object.assign(new Error(data.error), {status: response.status, data});
  return {data, response};
}

function announce(message = "") {
  $("#message").textContent = message;
}

function dirty() {
  return draft && !equal(draft, base);
}

function commit(action, message, focus) {
  if (saving || readOnly) return false;
  try {
    const next = edit(draft, action);
    if (equal(draft, next)) return false;
    before.push(draft);
    after.length = 0;
    draft = next;
    announce(message);
    refreshDraft(focus);
    return true;
  } catch (error) {
    announce(error.message);
    return false;
  }
}

function travel(from, to, description) {
  if (!from.length || saving) return;
  closeInspector(false);
  to.push(draft);
  draft = from.pop();
  announce(description);
  refreshDraft();
}

function refreshDraft(focus) {
  preview = undefined;
  renderBoard(focus);
  updateStatus();
  lastPreview = requestPreview();
}

async function requestPreview() {
  previewController?.abort();
  previewController = new AbortController();
  const current = ++generation;
  try {
    const {data} = await api("preview", {draft, usage: view.workload}, previewController.signal);
    if (current !== generation) return false;
    preview = data;
    // Leave the drag source in the DOM until the native gesture ends.
    if (!drag) renderBoard();
    updateStatus();
    return true;
  } catch (error) {
    if (error.name !== "AbortError" && current === generation) {
      preview = {issues: [], failed: true};
      announce(`Could not validate the draft. ${error.message}`);
      updateStatus();
    }
    return false;
  }
}

function money(value) {
  if (value == null) return "?";
  const [mantissa, power] = String(value).split("e-");
  if (!power) return `$${mantissa}`;
  const digits = mantissa.replace(".", "");
  return `$0.${"0".repeat(Number(power) - 1)}${digits}`;
}

function effectivePolicy(id, model) {
  return preview?.policies?.[id] ?? model.routing_policy;
}

function selectedFilters() {
  return $("#search").value.trim() || Object.values(filters).some(Boolean);
}

function visible(id, model, assigned) {
  const term = $("#search").value.trim().toLowerCase();
  return (!term || [id, model.display_name, model.provider].some(value => value?.toLowerCase().includes(term))) &&
    (!filters.provider || filters.provider === model.provider) &&
    (!filters.policy || filters.policy === effectivePolicy(id, model)) &&
    (!filters.assigned || (filters.assigned === "assigned") === assigned);
}

function renderFilters() {
  const providers = Object.fromEntries([...new Set(Object.values(draft.models).map(model => model.provider))].sort().map(name => [name, name]));
  const groups = {
    provider: ["Provider", providers],
    policy: ["Routing policy", POLICIES],
    assigned: ["Assignment", {assigned: "Assigned", unassigned: UNASSIGNED}],
  };
  $("#filters").replaceChildren(...Object.entries(groups).map(([key, [label, choices]]) =>
    el("label", {}, label, select(label, {"": "All", ...choices}, filters[key], {onchange: event => {
      filters[key] = event.target.value;
      renderBoard();
    }}))), button("Clear filters", () => {
      Object.keys(filters).forEach(key => filters[key] = "");
      $("#search").value = "";
      renderFilters();
      renderBoard();
    }));
}

function providerIcon(provider) {
  return own(PROVIDERS, provider) ?
    el("img", {class: "provider", src: `/icons/${PROVIDERS[provider]}.svg`, alt: provider}) :
    el("span", {class: "provider provider-text", title: provider}, provider?.slice(0, 3) || "?");
}

function priceDetails(id) {
  const model = draft.models[id];
  const quote = preview?.prices?.[id]?.rate;
  const rows = model.rates.map(rate => `${rate.condition}: input ${money(rate.input)}, cached input ${money(rate.cached_input)}, cache write ${money(rate.cache_write)}, output ${money(rate.output)}`);
  return [
    quote ? `Current rates · ${quote.condition} · as of ${preview.date}` : "Current rates unknown",
    ...rows,
    ...(model.verification.pricing ? [`Pricing verified ${model.verification.pricing}`] : []),
    ...(draft.sources.pricing ? [draft.sources.pricing.url] : []),
  ].join("\n");
}

function updateMarker(model, policy) {
  const date = model.eligibility.retired_for_most_users_on;
  const restriction = policy !== "automatic" ? POLICIES[policy] :
    Object.keys(model.eligibility).length ? "Eligibility conditions apply" : "";
  return [restriction, date && `Retirement for most users: ${date}`].filter(Boolean).join(" · ");
}

function chipNode(lane, chip, index) {
  const id = chip.id;
  const model = draft.models[id];
  const policy = effectivePolicy(id, model);
  const marker = updateMarker(model, policy);
  const first = lane !== UNASSIGNED && index === 0;
  const quote = preview?.prices?.[id]?.rate;
  const price = `${money(quote?.input)} / ${money(quote?.output)}`;
  const main = button(`Edit ${model.display_name}`, () => openInspector({id, lane}), {
    class: "chip-main", "data-focus": `${lane}|${id}`, "aria-label": `Edit ${model.display_name}${first ? ", primary preference" : ""}`,
    title: [model.display_name, marker, priceDetails(id)].filter(Boolean).join("\n"),
    onkeydown: event => {
      if (!event.altKey || !["ArrowLeft", "ArrowRight"].includes(event.key) || lane === UNASSIGNED) return;
      event.preventDefault();
      const list = draft.categories[lane].models;
      const step = event.key === "ArrowLeft" ? -1 : 1;
      const candidates = step < 0 ? list.slice(0, index).reverse() : list.slice(index + 1);
      const anchor = candidates.find(chip => visible(chip.id, draft.models[chip.id], true))?.id;
      if (anchor) move({id, from: lane, lane, anchor, after: step > 0});
    },
  }, [first ? el("span", {class: "star", "aria-hidden": "true"}, "★") : null, providerIcon(model.provider),
    el("span", {class: "chip-name"}, model.display_name),
    marker ? el("span", {class: "chip-indicator", "aria-label": marker}, policy !== "automatic" ? icon("lock") : "◈") : null,
    chip.effort ? el("span", {class: "chip-indicator", "aria-label": `Effort override: ${EFFORTS[chip.effort]}`}, icon("override")) : null,
    el("span", {class: "chip-rate"}, price)]);
  return el("div", {class: `chip${first ? " first" : ""}`, draggable: "true", "data-id": id,
    ondragstart: event => startDrag(event, {id, from: lane}), ondragend: cancelDrag,
  }, main, lane === UNASSIGNED ? null :
    button(`Remove ${model.display_name} from ${lane}`, () => {
      commit({type: "remove", id, lane}, `${model.display_name} removed from ${lane}.`, `add|${lane}`);
    }, {class: "remove", "aria-label": `Remove ${model.display_name} from ${lane}`, draggable: "false"}, icon("close")));
}

function grabFocus(key) {
  if (!key) return;
  const matches = document.querySelectorAll("[data-focus]");
  const control = [...matches].find(item => item.dataset.focus === key);
  if (control) control.focus({preventScroll: true});
  else document.getElementById(`lane-${key.split("|")[0]}`)?.focus({preventScroll: true});
}

function renderBoard(focus = document.activeElement?.dataset.focus) {
  if (!draft || readOnly) return;
  const assigned = new Set(LANES.flatMap(lane => draft.categories[lane].models.map(chip => chip.id)));
  const all = Object.keys(draft.models).filter(id => !assigned.has(id)).map(id => ({id}));
  $("#categories").replaceChildren(...[...LANES, UNASSIGNED].map(lane => {
    const category = draft.categories[lane];
    const list = category?.models ?? all;
    const shown = list.filter(chip => draft.models[chip.id] && visible(chip.id, draft.models[chip.id], Boolean(category)));
    const collapse = !category && !expanded && !selectedFilters();
    const display = collapse ? shown.slice(0, 3) : shown;
    const signal = category ? el("span", {class: "bars", "aria-hidden": "true"}, ...Array.from({length: 4}, () => el("i"))) :
      icon("tray");
    const control = category ? el("label", {},
      el("span", {"aria-hidden": "true"}, icon("bulb"), el("span", {class: "wide"}, " Effort ·")),
      select(`${lane} default effort`, EFFORTS, category.default_effort, {
        "data-focus": `effort|${lane}`,
        onchange: event => commit({type: "default", lane, effort: event.target.value}, `${lane} default effort updated.`),
      })) : shown.length > 3 ? button(expanded ? "Show fewer ⌃" : `Show all ${shown.length} ⌄`, () => {
      expanded = !expanded;
      renderBoard(`expand|${lane}`);
    }, {"aria-expanded": String(expanded), "data-focus": `expand|${lane}`}) : null;
    const header = el("div", {class: "lane-head"},
      el("h2", {id: `lane-${lane}`, tabindex: "-1"}, signal, lane, el("span", {class: "count"}, String(list.length))),
      button(`${lane} examples`, () => showDialog(`${lane} examples`, [el("p", {}, EXAMPLES[lane])]), {
        class: "lane-description", title: EXAMPLES[lane], "aria-label": `${lane} examples`, "data-focus": `help|${lane}`,
      }, PURPOSES[lane]),
      control);
    const chips = el("div", {class: "chips"}, ...display.map(chip => chipNode(lane, chip, list.indexOf(chip))),
      !display.length ? el("span", {class: "empty"}, selectedFilters() ? "No matches" : category ? "No models assigned" : "All models are assigned") : null,
      category ? button(`Add model to ${lane}`, () => openPicker(lane), {
        class: "add-chip", "aria-label": `Add model to ${lane}`, "data-focus": `add|${lane}`,
      }, icon("add")) : display.length < shown.length ? button(`+${shown.length - display.length} more`, () => {
        expanded = true;
        renderBoard(`expand|${lane}`);
      }, {class: "plain"}) : null);
    return el("section", {class: "lane", "data-lane": lane, "aria-labelledby": `lane-${lane}`,
      ondragover: event => dragOver(event, lane), ondragleave: event => {
        if (!event.currentTarget.contains(event.relatedTarget)) clearMarker();
      }, ondrop: event => drop(event, lane),
    }, header, chips);
  }));
  grabFocus(focus);
}

function startDrag(event, item) {
  drag = item;
  event.dataTransfer.setData("text/plain", item.id);
  event.dataTransfer.effectAllowed = "copyMove";
}

function clearMarker() {
  document.querySelectorAll(".drag-over, .before, .after").forEach(node => node.classList.remove("drag-over", "before", "after"));
}

function cancelDrag() {
  clearMarker();
  drag = undefined;
}

function anchorAt(event) {
  const chip = event.target.closest(".chip");
  if (!chip) return {};
  const rect = chip.getBoundingClientRect();
  return {chip, anchor: chip.dataset.id, after: event.clientX >= rect.left + rect.width / 2};
}

function dragOver(event, lane) {
  if (!drag) return;
  event.preventDefault();
  event.dataTransfer.dropEffect = (event.altKey || event.ctrlKey) && lane !== UNASSIGNED ? "copy" : "move";
  clearMarker();
  const {chip, after} = anchorAt(event);
  if (chip && lane !== UNASSIGNED) chip.classList.add(after ? "after" : "before");
  else event.currentTarget.classList.add("drag-over");
}

function drop(event, lane) {
  if (!drag) return;
  event.preventDefault();
  const {anchor, after} = anchorAt(event);
  const action = {...drag, lane, anchor, after, copy: event.altKey || event.ctrlKey};
  cancelDrag();
  move(action);
}

function move(action) {
  const {id, lane} = action;
  const name = draft.models[id].display_name;
  const apply = () => {
    if (lane === UNASSIGNED) expanded = true;
    commit({type: "place", ...action}, `${name} placed in ${lane}.`, `${lane}|${id}`);
  };
  const affected = memberships(draft, id);
  if (lane === UNASSIGNED && affected.length > 1) {
    confirmAction(`Unassign ${name}?`, `Remove its memberships in ${affected.join(", ")}. The model stays in the catalog.`, "Unassign model", apply);
  } else {
    apply();
  }
}

function openPicker(lane) {
  const choices = Object.entries(draft.models).filter(([id]) => !memberships(draft, id).includes(lane));
  const picker = select("Choose a model", Object.fromEntries(choices.map(([id, model]) => [id, model.display_name])), choices[0]?.[0]);
  showDialog(`Add model to ${lane}`, choices.length ? [picker, el("div", {class: "form-actions"},
    button("Assign model", () => {
      const id = picker.value;
      closeDialog(false);
      move({id, lane, copy: true});
    }, {class: "primary"}))] : [el("p", {}, "Every active model is already assigned to this category.")]);
}

const narrowInspector = matchMedia("(max-width: 1000px)");
function syncInspectorModal() {
  const modal = narrowInspector.matches && !$("#inspector").hidden;
  $("#board-panel").inert = modal;
  $(".header").inert = modal;
  $("#inspector").setAttribute("aria-modal", String(modal));
  $("#inspector").setAttribute("role", modal ? "dialog" : "complementary");
}

narrowInspector.addEventListener("change", syncInspectorModal);

function closeInspector(restoreFocus = true) {
  if ($("#inspector").hidden) return;
  $("#inspector").hidden = true;
  syncInspectorModal();
  if (restoreFocus) {
    if (inspectorReturn?.isConnected) inspectorReturn.focus();
    else grabFocus(inspectorReturn?.dataset.focus);
  }
}

function field(label, control, full = false) {
  const checkbox = control.type === "checkbox";
  return el("label", {class: `field${full ? " full" : ""}${checkbox ? " checkbox-field" : ""}`},
    checkbox ? control : label, checkbox ? label : control);
}

function input(name, value, type = "text") {
  return el("input", {name, value: value ?? "", type});
}

function jsonField(name, data) {
  const control = el("textarea", {name, rows: data?.length ? 6 : 3});
  control.value = JSON.stringify(data, null, 2);
  return control;
}

function openInspector({id, lane, duplicate = false, restore = false, issueField} = {}) {
  const inspector = $("#inspector");
  if (inspector.hidden) inspectorReturn = document.activeElement;
  const blank = {
    display_name: "", provider: "", family: "", availability: "unknown",
    routing_policy: "automatic", eligibility: {}, effort_eligibility: {},
    effort_evidence: {}, verification: {}, efforts: [], rates: [],
  };
  const restoreKey = restore ? id : undefined;
  const retired = restore ? draft.retired_models[id] : undefined;
  const previous = id && !duplicate && !restore ? id : undefined;
  const model = restore ? {...blank, display_name: retired.display_name, rates: retired.rates ?? []} :
    id ? draft.models[id] : blank;
  const name = input("display_name", model.display_name);
  const stable = input("id", duplicate ? "" : id);
  stable.required = true;
  name.required = true;
  const provider = input("provider", model.provider);
  const family = input("family", model.family);
  provider.required = true;
  family.required = true;
  const availability = input("availability", model.availability);
  const routing = select("Routing policy", POLICIES, model.routing_policy, {name: "routing_policy"});
  const retirement = input("retirement", model.eligibility.retired_for_most_users_on, "date");
  const eligibilityData = {...model.eligibility};
  delete eligibilityData.retired_for_most_users_on;
  const eligibility = jsonField("eligibility", eligibilityData);
  const effortEligibility = jsonField("effort_eligibility", model.effort_eligibility);
  const rates = jsonField("rates", model.rates);
  const sourceLabels = Object.fromEntries(Object.keys(draft.sources).map(key => [key, key.replaceAll("_", " ")]));
  const efforts = Object.entries(EFFORTS).map(([effort, label]) => ({
    effort,
    row: el("div", {class: "form-grid"},
      field(label, el("input", {type: "checkbox", name: `efforts.${effort}`, checked: model.efforts.includes(effort)})),
      field(`${label} evidence`, select(`${label} evidence`, {"": "Choose source", ...sourceLabels},
        duplicate ? "" : model.effort_evidence[effort] ?? "", {name: `evidence.${effort}`}))),
  }));
  const verification = Object.entries(draft.sources).map(([key, source]) => {
    let link = null;
    try {
      const url = new URL(source.url);
      if (["http:", "https:"].includes(url.protocol)) link = el("a", {href: url.href, target: "_blank", rel: "noopener noreferrer"}, "Open source");
    } catch {
      // An invalid source URL is displayed through validation.
    }
    return {key, control: input(`verification.${key}`, duplicate ? "" : model.verification[key], "date"), link};
  });
  const assignments = LANES.map(category => {
    const list = draft.categories[category].models;
    const index = previous ? list.findIndex(chip => chip.id === previous) : -1;
    const checked = el("input", {type: "checkbox", checked: index >= 0, name: `assigned.${category}`});
    const rank = input(`rank.${category}`, index >= 0 ? index + 1 : list.length + 1, "number");
    rank.min = 1;
    rank.max = index >= 0 ? list.length : list.length + 1;
    const override = select(`${category} effort`, {"": `Inherit ${EFFORTS[draft.categories[category].default_effort]}`, ...EFFORTS},
      list[index]?.effort ?? "", {name: `effort.${category}`});
    const sync = () => { rank.disabled = override.disabled = !checked.checked; };
    checked.addEventListener("change", sync);
    sync();
    return {category, checked, rank, override};
  });
  const errorNode = el("p", {class: "issue-error", role: "alert"});
  const confirmed = el("input", {type: "checkbox", required: "", name: "confirm"});
  const title = restore ? "Restore model" : duplicate ? "Duplicate model" : previous ? model.display_name : "Add model";
  const form = el("form", {onsubmit: event => {
    event.preventDefault();
    try {
      const id = stable.value.trim();
      if (identityCollision(draft, id, previous ?? restoreKey)) {
        throw new Error("A model with this ID already exists.");
      }
      const parse = (control, wantArray) => {
        let value;
        try {
          value = JSON.parse(control.value);
          if (!value || typeof value !== "object" || Array.isArray(value) !== wantArray) throw new Error();
        } catch {
          control.focus();
          throw new Error(`Enter a JSON ${wantArray ? "array" : "object"} for ${control.name.replaceAll("_", " ")}.`);
        }
        return value;
      };
      const conditions = parse(eligibility, false);
      if (retirement.value) conditions.retired_for_most_users_on = retirement.value;
      const record = {
        ...model,
        display_name: name.value.trim(), provider: provider.value.trim(), family: family.value.trim(),
        availability: availability.value.trim(), routing_policy: routing.value, eligibility: conditions,
        effort_eligibility: parse(effortEligibility, false), efforts: [], effort_evidence: {},
        rates: parse(rates, true), verification: {},
      };
      for (const {effort} of efforts) {
        if (form.elements[`efforts.${effort}`].checked) {
          record.efforts.push(effort);
          record.effort_evidence[effort] = form.elements[`evidence.${effort}`].value;
        }
      }
      for (const {key, control} of verification) if (control.value) record.verification[key] = control.value;
      if (restore && (record.availability === "unknown" || !record.verification.model_catalog)) {
        throw new Error("Confirm availability and enter the model catalog verification date before restoring.");
      }
      const actions = [{type: "model", id, previous: previous ?? restoreKey, restore: restoreKey, record}];
      if (!restore) {
        for (const {category, checked, rank, override} of assignments) {
          actions.push({type: "membership", id, lane: category, assigned: checked.checked,
            rank: rank.valueAsNumber || 1, effort: override.value});
        }
      }
      const target = restore ? UNASSIGNED : assignments.find(row => row.category === lane && row.checked.checked)?.category ??
        assignments.find(row => row.checked.checked)?.category ?? UNASSIGNED;
      const next = edit(draft, {type: "batch", actions});
      if (equal(draft, next)) {
        closeInspector();
        return;
      }
      closeInspector(false);
      if (target === UNASSIGNED) expanded = true;
      commit({type: "batch", actions}, `${record.display_name} updated in the draft.`, `${target}|${id}`);
    } catch (error) {
      errorNode.textContent = error.message;
    }
  }}, el("div", {class: "form-grid"},
    field("Stable model ID", stable, true), field("Display name", name, true), field("Provider", provider), field("Family", family),
    field("Status / availability", availability), field("Routing policy", routing), field("Retirement for most users", retirement, true),
    previous && effectivePolicy(previous, model) !== model.routing_policy ?
      el("p", {class: "notice field full"}, `Effective family policy: ${POLICIES[effectivePolicy(previous, model)]}`) : null,
    !restore ? el("fieldset", {}, el("legend", {}, "Category assignments and rank"),
      el("p", {class: "notice"}, "Choose a category and position to move or copy. Position 1 is the configured preference."),
      assignments.map(({category, checked, rank, override}) => el("div", {class: "form-grid"}, field(category, checked, true), field("Position", rank), field("Effort", override)))) : null,
    el("fieldset", {}, el("legend", {}, "Supported efforts"), efforts.map(({row}) => row)),
    field("Eligibility conditions (JSON)", eligibility, true),
    field("Eligibility by effort (JSON)", effortEligibility, true),
    field("Rates and thresholds (JSON)", rates, true),
    el("fieldset", {}, el("legend", {}, "Source verification"),
      verification.map(({key, control, link}) => field([sourceLabels[key], link], control))),
    duplicate || restore ? field(duplicate ? "I verified the new model’s capabilities and rates" : "I verified this model is available again", confirmed, true) : null,
    errorNode),
  el("div", {class: "form-actions"},
    previous ? button("Duplicate", () => openInspector({id, duplicate: true})) : null,
    previous ? button("Retire", () => retire(id)) : null,
    button("Cancel", () => closeInspector()),
    el("button", {type: "submit", class: "primary"}, restore ? "Restore to Not assigned" : "Apply to draft")));
  inspector.replaceChildren(el("div", {class: "panel-heading"},
    el("h2", {id: "inspector-title"}, title), button("Close", () => closeInspector(), {"aria-label": "Close inspector"}, "×")),
  id && !restore ? el("p", {class: "notice"}, priceDetails(id)) : null, form);
  inspector.hidden = false;
  inspector.scrollTop = 0;
  syncInspectorModal();
  (form.elements[issueField] ?? (previous ? name : stable)).focus();
}

function retire(id) {
  const name = draft.models[id].display_name;
  const affected = memberships(draft, id);
  const primaries = affected.filter(lane => draft.categories[lane].models[0].id === id);
  confirmAction(`Retire ${name}?`, [
    affected.length ? `Remove memberships in ${affected.join(", ")}.` : "Move this model to the retirement history.",
    primaries.length ? `Configured primary changes in ${primaries.join(", ")}.` : "",
  ].join(" "), "Retire model", () => {
    closeInspector(false);
    commit({type: "retire", id, date: preview?.date ?? new Date().toISOString().slice(0, 10)}, `${name} retired in the draft.`);
    $("#retired").focus();
  });
}

function showRetired() {
  const retired = Object.entries(draft.retired_models);
  showDialog("Retired models", retired.length ? [el("ul", {}, retired.map(([id, record]) =>
    el("li", {}, `${record.display_name}${record.retired_on ? ` · ${record.retired_on}` : ""} `,
      button(`Restore ${record.display_name}`, () => {
        closeDialog(false);
        $("#retired").focus();
        openInspector({id, restore: true});
      }, {"aria-label": `Restore ${record.display_name}`}, "Restore"))))] : [el("p", {}, "There are no retired models.")]);
}

function showDialog(title, content) {
  const dialog = $("#dialog");
  if (!dialog.open) dialogReturn = document.activeElement;
  dialog.replaceChildren(el("div", {class: "panel-heading"},
    el("h2", {id: "dialog-title"}, title), button("Close", () => closeDialog(), {"aria-label": "Close dialog"}, "×")),
  ...content);
  if (!dialog.open) dialog.showModal();
  else dialog.querySelector("button")?.focus();
}

function closeDialog(restoreFocus = true) {
  $("#dialog").close();
  if (!restoreFocus) return;
  if (dialogReturn?.isConnected) dialogReturn.focus();
  else grabFocus(dialogReturn?.dataset.focus);
}

function confirmAction(title, description, label, action) {
  showDialog(title, [el("p", {}, description), el("div", {class: "form-actions"},
    button("Cancel", () => closeDialog()), button(label, () => {
      closeDialog(false);
      action();
    }, {class: "primary"}))]);
}

function updateStatus() {
  const issues = preview?.issues ?? [];
  const errors = issues.filter(issue => issue.severity === "error").length;
  const warnings = issues.filter(issue => issue.severity === "warning").length;
  const status = $("#issues");
  status.hidden = false;
  status.textContent = errors ? `⊗ ${errors} ${errors === 1 ? "error" : "errors"}` :
    warnings ? `⚠ ${warnings} ${warnings === 1 ? "warning" : "warnings"}` :
    readOnly ? "Catalog read-only" : preview?.failed ? "Validation unavailable" : preview ? "⊙ Catalog valid" : "Checking catalog…";
  status.className = `plain ${errors ? "issue-error" : warnings ? "issue-warning" : preview && !preview.failed ? "valid" : ""}`;
  $("#status").textContent = readOnly ? "· Repair the catalog on disk and reload" : dirty() ? "· Unsaved draft" : "· Saved catalog";
  $("#undo").disabled = !before.length || saving;
  $("#redo").disabled = !after.length || saving;
  $("#review").disabled = readOnly || !dirty() || saving;
  $("#discard").hidden = readOnly || !dirty();
  $("#discard").disabled = saving;
  $("#retired").hidden = readOnly;
  const count = Object.keys(draft?.retired_models ?? {}).length;
  $("#retired").replaceChildren(icon("archive"), ` Retired models (${count})`);
}

function issueTarget(issue) {
  const path = issue.path;
  const id = Object.keys(draft?.models ?? {}).sort((a, b) => b.length - a.length).find(id =>
    path === `models.${id}` || path.startsWith(`models.${id}.`));
  if (id) return {id, issueField: path.slice(`models.${id}.`.length).split(".")[0]};
  const [, lane, collection, index] = path.split(".");
  if (LANES.includes(lane)) {
    const chip = collection === "models" ? draft.categories[lane]?.models?.[Number(index)] : null;
    if (chip && own(draft.models, chip.id)) return {id: chip.id, lane, issueField: `effort.${lane}`};
    return {lane};
  }
  return null;
}

function issueList(issues) {
  return el("ul", {}, issues.map(issue => {
    const target = !readOnly && issueTarget(issue);
    return el("li", {class: `issue-${issue.severity}`}, `${issue.message}${issue.path ? ` (${issue.path})` : ""}`, target ?
      button("Locate", () => {
        closeDialog();
        if (target.id) openInspector(target);
        else document.getElementById(`lane-${target.lane}`)?.focus();
      }, {class: "plain"}) : null);
  }));
}

function describeChanges() {
  const lines = [];
  for (const lane of LANES) {
    const old = base.categories[lane];
    const now = draft.categories[lane];
    if (equal(old, now)) continue;
    const describe = (catalog, chips) => chips.map(chip =>
      `${catalog.models[chip.id]?.display_name ?? chip.id}${chip.effort ? ` (${EFFORTS[chip.effort]})` : ""}`).join(" → ") || "Empty";
    if (!orderEqual(old.models.map(chip => chip.id), now.models.map(chip => chip.id)) || !equal(old.models, now.models)) {
      const oldPrimary = old.models[0]?.id;
      const newPrimary = now.models[0]?.id;
      if (oldPrimary !== newPrimary) {
        lines.push(`${lane} configured primary: ${base.models[oldPrimary]?.display_name ?? "None"} → ${draft.models[newPrimary]?.display_name ?? "None"}`);
      }
      lines.push(`${lane} order: ${describe(base, old.models)} → ${describe(draft, now.models)}`);
    }
    if (old.default_effort !== now.default_effort) {
      lines.push(`${lane} default effort: ${EFFORTS[old.default_effort]} → ${EFFORTS[now.default_effort]}`);
    }
  }
  const ids = new Set([...Object.keys(base.models), ...Object.keys(draft.models)]);
  for (const id of ids) {
    const old = own(base.models, id) && base.models[id];
    const model = own(draft.models, id) && draft.models[id];
    if (!old) lines.push(`Added ${model.display_name} (${id})`);
    else if (!model) lines.push(`${own(draft.retired_models, id) ? "Retired" : "Removed ID for"} ${old.display_name} (${id})`);
    else if (!equal(old, model)) {
      const changed = Object.keys({...old, ...model}).filter(key => !equal(old[key], model[key]));
      const summary = changed.filter(key => key !== "rates").map(key => key.replaceAll("_", " "));
      if (summary.length) lines.push(`${model.display_name}: updated ${summary.join(", ")}`);
      if (changed.includes("rates")) {
        const prices = rows => rows.map(row => `${row.condition} ${money(row.input)} / ${money(row.cached_input)} / ${money(row.cache_write)} / ${money(row.output)}`).join(", ") || "Unknown";
        lines.push(`${model.display_name} rates (input / cached input / cache write / output): ${prices(old.rates)} → ${prices(model.rates)}`);
      }
    }
  }
  return lines;
}

function routeChanges(previous, current) {
  if (!previous || !current) return [];
  return Object.keys(current).filter(lane => !equal(previous[lane], current[lane])).map(lane => {
    const path = (entries, catalog) => entries.map(entry =>
      `${catalog.models[entry.model]?.display_name ?? entry.model} (${entry.reasoning_effort ?? "host default"})`).join(" → ") || "Unavailable";
    return `${lane}: ${path(previous[lane], base)} → ${path(current[lane], draft)}`;
  });
}

function jsonDiff(old, current, path = "") {
  if (equal(old, current)) return [];
  if (old && current && typeof old === "object" && typeof current === "object" && !Array.isArray(old) && !Array.isArray(current)) {
    return [...new Set([...Object.keys(old), ...Object.keys(current)])].flatMap(key =>
      jsonDiff(own(old, key) ? old[key] : undefined, own(current, key) ? current[key] : undefined, path ? `${path}.${key}` : key));
  }
  return [`@@ ${path}`, ...(old === undefined ? [] : [`- ${JSON.stringify(old)}`]),
    ...(current === undefined ? [] : [`+ ${JSON.stringify(current)}`])];
}

let baseRoutes;
async function reviewDraft() {
  const current = draft;
  if (!preview || preview.failed) {
    const pending = lastPreview ?? requestPreview();
    await pending;
    if (preview?.failed) await requestPreview();
  }
  if (current !== draft || saving || !dirty()) return;
  const issues = preview?.issues ?? [];
  const blocked = !preview || preview.failed || issues.some(issue => issue.severity === "error");
  const lines = describeChanges();
  const routes = routeChanges(baseRoutes, preview?.routes);
  showDialog("Review changes", [
    el("p", {}, "Review the draft before writing it to the repository catalog."),
    el("ul", {}, lines.map(line => el("li", {}, line))),
    routes.length ? el("details", {open: ""}, el("summary", {}, "Affected routing paths"), el("ul", {},
      routes.map(line => el("li", {}, line)))) : null,
    issues.length ? issueList(issues) : null,
    blocked ? el("p", {class: "issue-error"}, "Resolve validation errors before saving.") : null,
    conflict ? el("p", {class: "issue-error"}, conflict) : null,
    conflictCatalog ? el("details", {open: ""}, el("summary", {}, "Changes between disk and your draft"),
      el("pre", {}, jsonDiff(conflictCatalog, draft).join("\n") || "The catalog contents match.")) : null,
    el("details", {}, el("summary", {}, "Raw JSON diff"), el("pre", {}, jsonDiff(base, draft).join("\n"))),
    el("div", {class: "form-actions"}, button("Back to board", () => closeDialog()),
      needsReload ? button("Reload catalog…", reloadConflict) : null,
      button("Confirm save", () => saveDraft(current), {class: "primary", disabled: blocked || needsReload})),
  ].filter(Boolean));
}

async function saveDraft(current) {
  if (saving || current !== draft) return;
  saving = true;
  updateStatus();
  for (const control of $("#dialog").querySelectorAll("button")) control.disabled = true;
  try {
    const {data} = await api("save", {draft: current, revision});
    base = data.catalog;
    draft = base;
    revision = data.revision;
    baseRoutes = preview?.routes;
    before.length = after.length = 0;
    conflict = conflictCatalog = undefined;
    needsReload = false;
    closeDialog(false);
    announce("Catalog saved.");
    refreshDraft();
    $("#search").focus();
  } catch (error) {
    if (error.data?.issues && error.status === 422) preview = {...preview, issues: error.data.issues};
    conflict = error.message;
    needsReload = error.status === 409 || error.status === 500;
    conflictCatalog = needsReload ? error.data?.catalog : undefined;
    announce(error.message);
  } finally {
    saving = false;
    updateStatus();
    if (dirty()) await reviewDraft();
  }
}

function reloadConflict() {
  showDialog("Discard draft and reload?", [
    el("p", {}, "Reload the current disk catalog and discard your unsaved changes."),
    el("div", {class: "form-actions"}, button("Keep draft", reviewDraft),
      button("Discard and reload", async () => {
        try {
          const {data, response} = await api("catalog");
          if (data.read_only) throw new Error("The disk catalog has validation errors.");
          base = draft = data.catalog;
          revision = data.revision;
          token = response.headers.get("X-Catalog-Token");
          before.length = after.length = 0;
          conflict = conflictCatalog = undefined;
          needsReload = false;
          closeDialog(false);
          renderFilters();
          refreshDraft();
          announce("Reloaded the disk catalog.");
          $("#search").focus();
          if (await lastPreview && draft === base) baseRoutes = preview.routes;
        } catch (error) {
          conflict = error.message;
          await reviewDraft();
        }
      }, {class: "primary"})),
  ]);
}

async function persistView() {
  try {
    await api("preferences", view);
  } catch (error) {
    announce(`Could not save preferences. ${error.message}`);
  }
}

function renderPreferences() {
  if (view.theme === "system") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = view.theme;
  $("#theme").title = `Theme: ${view.theme}. Click to switch.`;
  $("#theme").setAttribute("aria-label", $("#theme").title);
  $("#theme").replaceChildren(icon(view.theme === "dark" ? "moon" : "theme"));
  document.querySelectorAll("[data-mode]").forEach(button => button.setAttribute("aria-pressed", String(button.dataset.mode === view.comparison_mode)));
}

async function init() {
  try {
    const {data, response} = await api("catalog");
    token = response.headers.get("X-Catalog-Token");
    base = data.catalog;
    draft = base;
    revision = data.revision;
    readOnly = data.read_only;
    preview = readOnly ? {issues: data.issues} : undefined;
    updateStatus();
    if (readOnly) {
      $("#categories").append(issueList(data.issues));
      return;
    }
    try {
      view = (await api("preferences")).data;
    } catch (error) {
      announce(`Could not load preferences. ${error.message}`);
    }
    renderPreferences();
    $("#toolbar").hidden = $("#legend").hidden = false;
    if (!/Mac|iPhone|iPad/.test(navigator.platform)) $("#copy-key").textContent = "Ctrl";
    renderFilters();
    refreshDraft();
    if (await lastPreview && draft === base) baseRoutes = preview.routes;
  } catch (error) {
    $("#status").textContent = error.message;
  }
}

$("#search").addEventListener("input", () => renderBoard());
$("#filter").addEventListener("click", () => {
  const area = $("#filters");
  area.hidden = !area.hidden;
  $("#filter").setAttribute("aria-expanded", String(!area.hidden));
  if (!area.hidden) renderFilters();
});
$("#theme").addEventListener("click", () => {
  const themes = ["system", "light", "dark"];
  view = {...view, theme: themes[(themes.indexOf(view.theme) + 1) % themes.length]};
  renderPreferences();
  if (token) persistView();
});
$("#undo").addEventListener("click", () => travel(before, after, "Undid the last draft action."));
$("#redo").addEventListener("click", () => travel(after, before, "Redid the draft action."));
$("#add").addEventListener("click", () => openInspector());
$("#review").addEventListener("click", reviewDraft);
$("#issues").addEventListener("click", () => showDialog("Catalog validation",
  preview?.issues?.length ? [issueList(preview.issues)] : [el("p", {}, preview?.failed ? "Validation failed. Retry to check the draft." :
    preview ? "No validation issues. New memberships inherit their category effort. Unassigned models are never selected automatically." :
      "Checking the catalog…"), preview?.failed ? button("Retry validation", () => {
        closeDialog();
        lastPreview = requestPreview();
      }) : el("span")]));
$("#retired").addEventListener("click", showRetired);
$("#discard").addEventListener("click", () => confirmAction("Discard draft?", "Return to the last saved catalog.", "Discard draft", () => {
  closeInspector(false);
  draft = base;
  before.length = after.length = 0;
  conflict = conflictCatalog = undefined;
  needsReload = false;
  refreshDraft();
  announce("Draft discarded.");
  $("#search").focus();
}));
$("#dialog").addEventListener("cancel", event => {
  event.preventDefault();
  if (!saving) closeDialog();
});
window.addEventListener("beforeunload", event => {
  if (!dirty()) return;
  event.preventDefault();
  event.returnValue = "";
});
document.addEventListener("keydown", event => {
  const inspector = $("#inspector");
  if (event.key === "Tab" && narrowInspector.matches && !inspector.hidden && !$("#dialog").open) {
    const controls = [...inspector.querySelectorAll("button, select, textarea, input, a[href]")]
      .filter(control => !control.disabled && control.getClientRects().length);
    const boundary = event.shiftKey ? controls[0] : controls.at(-1);
    if (event.target === boundary) {
      event.preventDefault();
      (event.shiftKey ? controls.at(-1) : controls[0])?.focus();
    }
  }
  if (event.key === "Escape") {
    if (drag) cancelDrag();
    else if (!$("#dialog").open) closeInspector();
  }
  if ($("#dialog").open || event.target.closest("input, textarea, select, [contenteditable]")) return;
  if (event.key === "/" && !$("#toolbar").hidden && $("#inspector").hidden) {
    event.preventDefault();
    $("#search").focus();
  }
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "z" && !readOnly) {
    event.preventDefault();
    if (event.shiftKey) travel(after, before, "Redid the draft action.");
    else travel(before, after, "Undid the last draft action.");
  }
});

for (const [selector, name] of Object.entries({
  "#theme": "theme", "#updates span": "updates", "#undo": "undo", "#redo": "redo",
  "#review span": "check", "#filter span": "filter", "#add span": "add", "#simulate span": "play",
})) $(selector).replaceChildren(icon(name));

init();

const LANES = ["Premium", "Hard", "Normal", "Simple"];
const UNASSIGNED = "Not assigned";
const EFFORTS = {host_default: "Host default", low: "Low", medium: "Medium", high: "High", xhigh: "Extra high", max: "Max", ultra: "Ultra"};
const POLICIES = {automatic: "Automatic", explicit_only: "Explicit only", prohibited: "Prohibited"};
const POLICY_LABELS = {...POLICIES, unknown: "Policy unverified"};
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

function restorationFacts(record) {
  const {display_name, provider, family, efforts, effort_eligibility,
    eligibility, routing_policy, rates, aliases} = record;
  return Object.fromEntries(Object.entries({display_name, provider, family, efforts,
    effort_eligibility, eligibility, routing_policy, rates, aliases}).filter(([, value]) => value !== undefined));
}

function assignmentChip(draft, id, effort) {
  if (!effort) return {id};
  const supported = draft.models[id].efforts;
  if (!supported.includes(effort)) supported.push(effort);
  return {id, effort};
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
      destination.splice(anchor < 0 ? destination.length : anchor + Number(action.after), 0,
        existing ?? assignmentChip(draft, id, action.effort));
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
      destination.splice(Math.max(0, action.rank - 1), 0, assignmentChip(draft, id, action.effort));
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
    case "prices":
      draft.models[id].rates = structuredClone(action.rates);
      draft.models[id].verification.pricing = action.verified;
      break;
    case "cutoff":
      draft.models[id].eligibility.retired_for_most_users_on = action.date;
      break;
    case "retire":
      setRecord(draft.retired_models, id, {
        ...restorationFacts(draft.models[id]),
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
  system: "M3 4h18v13H3zM12 17v4m-5 0h10",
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

let rubric;
let failureOptions;
let base;
let draft;
let revision;
let token;
let preview;
let verifiedPolicies;
let displayPolicies = {};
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

let announcementTimer;
function announce(message = "") {
  clearTimeout(announcementTimer);
  $("#message").textContent = message;
  announcementTimer = setTimeout(() => { $("#message").textContent = ""; }, 6500);
}

function dirty() {
  return draft && !equal(draft, base);
}

function commit(action, message, focus) {
  if (saving || readOnly) return false;
  try {
    const next = edit(draft, action);
    if (equal(draft, next)) return false;
    if (confirmInspectorExit(() => commit(action, message, focus))) {
      renderBoard();
      return false;
    }
    closeInspector(false);
    if (action.type === "place" && !action.effort && action.from && action.from !== action.lane && action.lane !== UNASSIGNED &&
        !memberships(draft, action.id).includes(action.lane)) {
      message += ` Inherits ${EFFORTS[next.categories[action.lane].default_effort]} effort.`;
    }
    if (action.type === "place" || action.type === "remove") {
      for (const lane of new Set([action.lane, action.from])) {
        if (!LANES.includes(lane)) continue;
        const list = next.categories[lane].models;
        const first = list[0]?.id;
        if (lane === action.lane && action.type === "place") {
          message += ` Position ${list.findIndex(chip => chip.id === action.id) + 1} of ${list.length}.`;
        }
        if (first === draft.categories[lane].models[0]?.id) continue;
        message += first ? ` New ${lane} primary: ${next.models[first].display_name}.` : ` ${lane} is empty.`;
      }
    }
    before.push({catalog: draft, message});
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
  if (!from.length || saving || confirmInspectorExit(() => travel(from, to, description))) return;
  closeInspector(false);
  const {catalog, message} = from.pop();
  to.push({catalog: draft, message});
  draft = catalog;
  announce(`${description}: ${message}`);
  refreshDraft();
}

function refreshDraft(focus) {
  preview = undefined;
  displayPolicies = reusablePolicies(verifiedPolicies, draft);
  if (!$("#filters").hidden) renderFilters();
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
    verifiedPolicies = {catalog: draft, policies: data.policies};
    displayPolicies = data.policies;
    if ($("#message").textContent.startsWith("Could not validate the draft.")) announce();
    if (draft === base) {
      baseRoutes = data.routes;
      baseIssues = data.issues;
    }
    renderPreferences();
    if (discovery) queueDiscovery();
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

export function reusablePolicies(verified, catalog) {
  if (!verified || !equal(verified.catalog.family_policies, catalog.family_policies)) return {};
  return Object.fromEntries(Object.entries(verified.policies).filter(([id]) =>
    verified.catalog.models[id].routing_policy === catalog.models[id]?.routing_policy));
}

function effectivePolicy(id) {
  return own(displayPolicies, id) ? displayPolicies[id] : "unknown";
}

function selectedFilters() {
  return $("#search").value.trim() || Object.values(filters).some(Boolean);
}

function visible(id, model, assigned) {
  const term = $("#search").value.trim().toLowerCase();
  return (!term || [id, model.display_name, model.provider].some(value => value?.toLowerCase().includes(term))) &&
    (!filters.provider || filters.provider === model.provider) &&
    (!filters.policy || filters.policy === effectivePolicy(id)) &&
    (!filters.assigned || (filters.assigned === "assigned") === assigned);
}

function renderFilters() {
  const providers = Object.fromEntries([...new Set(Object.values(draft.models).map(model => model.provider))].sort().map(name => [name, name]));
  if (filters.provider && !own(providers, filters.provider)) setRecord(providers, filters.provider, filters.provider);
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
      $("#search").value = "";
      Object.keys(filters).forEach(key => filters[key] = "");
      renderFilters();
      renderBoard();
    }));
}

function providerIcon(provider) {
  return own(PROVIDERS, provider) ?
    el("img", {class: "provider", src: `/icons/${PROVIDERS[provider]}.svg`, alt: provider}) :
    el("span", {class: "provider provider-text", title: provider}, provider?.slice(0, 3) || "?");
}

const RATE_FIELDS = {input: "Input", cached_input: "Cached input", cache_write: "Cache write", output: "Output"};

function labelFor(key) {
  return key.replaceAll("_", " ").replace(/^./, letter => letter.toUpperCase());
}

function priceDetails(id, link = false) {
  const model = draft.models[id];
  const quote = preview?.prices?.[id]?.rate;
  const source = draft.sources.pricing;
  return [
    el("strong", {}, quote ? `Applicable rates · ${quote.condition} · ${preview.date}` : "Applicable rates unknown"),
    ...model.rates.map(rate => el("div", {},
      el("span", {class: "rate-condition"}, rate.condition === "default" ? "Default" : rate.condition),
      Object.entries(RATE_FIELDS).map(([key, label]) => el("span", {class: "rate-value"}, `${label} ${rate[key] == null ? "unknown" : money(rate[key])}`)))),
    source ? el("small", {}, link ? el("a", {href: source.url, target: "_blank", rel: "noopener"}, "GitHub Copilot pricing") :
      "GitHub Copilot pricing",
      model.verification.pricing ? ` · Verified ${model.verification.pricing}` : "") : null,
  ];
}

function profileFor(id) {
  const profiles = discovery?.profiles;
  return profiles && own(profiles, id) ? profiles[id] : null;
}

const FEATURE_NAMES = {
  "1 million token context window": "1M token context",
  "configurable reasoning": "Configurable reasoning",
  "github.com": "GitHub.com", "copilot cli": "Copilot CLI", "visual studio code": "VS Code",
  "visual studio": "Visual Studio", "jetbrains ides": "JetBrains IDEs", xcode: "Xcode",
};

function featureName(key) {
  return FEATURE_NAMES[key] ?? key.replace(/\b\w/g, char => char.toUpperCase());
}

function featureSummary(profile) {
  return Object.entries(profile?.capabilities ?? {}).map(([key, value]) =>
    ["Supported", "Included"].includes(value) ? featureName(key) : `${featureName(key)} (${value})`).join(" · ");
}

function profileSummary(profile) {
  if (!profile) return "";
  const cached = profile.sources.some(key => discovery.sources[key]?.stale);
  const text = profile.task || profile.strength || featureSummary(profile);
  return text && cached ? `Cached · ${text}` : text;
}

function profilePanel(profile, id, expanded = false) {
  const panel = el("section", {class: "model-profile field full", "data-profile": id});
  if (!profile) {
    panel.textContent = discovery ? "No matching capability details in the available sources." : "Checking model capabilities…";
    return panel;
  }
  const features = featureSummary(profile);
  function access(label, values) {
    if (!values) return null;
    const groups = new Map();
    for (const [key, value] of Object.entries(values)) {
      if (!groups.has(value)) groups.set(value, []);
      groups.get(value).push(featureName(key));
    }
    return el("div", {class: "profile-access"}, el("strong", {}, label),
      Array.from(groups, ([value, names]) => el("div", {}, `${value} · ${names.join(", ")}`)));
  }
  const sources = profile.sources.map(key => {
    const source = discovery.sources[key];
    return el("div", {}, el("a", {href: source.url, target: "_blank", rel: "noopener noreferrer"}, SOURCE_LABELS[key]),
      source.verified_at ? ` · ${source.verified_at.slice(0, 10)}` : "", source.stale ? " · Cached" : "");
  });
  panel.append(el("strong", {}, "Copilot capabilities"));
  if (profile.sources.some(key => discovery.sources[key].stale)) panel.append(el("small", {}, "Cached information · Refresh sources in Updates"));
  if (profile.task) panel.append(el("div", {}, profile.task));
  if (profile.strength && profile.strength !== profile.task) panel.append(el("div", {class: "notice"}, profile.strength));
  if (features) panel.append(el("div", {class: "profile-features"}, features));
  panel.append(el("details", {class: "profile-details", open: expanded ? "" : null}, el("summary", {}, "Availability, limits and sources"),
    profile.pricing_class ? el("p", {}, `Copilot pricing class · ${profile.pricing_class}`) : null,
    access("Clients", profile.surfaces), access("Plans", profile.plans),
    profile.notes.map(note => el("p", {}, note.replace(/\[([^\]]+)\]\([^)]+\)/g, "$1"))),
    el("div", {class: "profile-sources"}, sources)));
  return panel;
}

let priceTooltip;
let tooltipTrigger;

function hidePriceDetail() {
  tooltipTrigger?.removeAttribute("aria-describedby");
  tooltipTrigger = undefined;
  priceTooltip.hidden = true;
}

function showPriceDetail(trigger, id, marker) {
  if (drag || $("#dialog").open ||
      (!$("#inspector").hidden && document.activeElement.closest("#inspector"))) return;
  hidePriceDetail();
  tooltipTrigger = trigger;
  trigger.setAttribute("aria-describedby", priceTooltip.id);
  priceTooltip.replaceChildren(el("strong", {}, draft.models[id].display_name),
    el("div", {class: "hover-profile", "data-model": id}),
    ...[marker ? el("small", {}, marker) : null, ...priceDetails(id)].filter(Boolean));
  priceTooltip.hidden = false;
  refreshHoverProfile();
}

function refreshHoverProfile() {
  if (!tooltipTrigger) return;
  const panel = priceTooltip.querySelector(".hover-profile");
  const profile = profileFor(panel.dataset.model);
  const features = featureSummary(profile);
  const summary = profileSummary(profile);
  panel.replaceChildren(summary || (discovery ? "No matched capability data" : "Checking capabilities…"));
  if (features && (profile.task || profile.strength)) panel.append(el("div", {class: "profile-features"}, features));
  positionPriceDetail();
}

function positionPriceDetail() {
  if (!tooltipTrigger) return;
  const bounds = tooltipTrigger.getBoundingClientRect();
  if (bounds.bottom < 0 || bounds.top > window.innerHeight) {
    hidePriceDetail();
    return;
  }
  const tooltip = priceTooltip.getBoundingClientRect();
  priceTooltip.style.left = `${Math.max(8, Math.min(bounds.left, window.innerWidth - tooltip.width - 8))}px`;
  const above = bounds.top - tooltip.height - 6;
  const below = bounds.bottom + 6;
  priceTooltip.style.top = `${above >= 8 || below + tooltip.height > window.innerHeight ? Math.max(8, above) : below}px`;
}

function chipPrice(id) {
  const quote = preview?.prices?.[id];
  if (view.comparison_mode === "rates") return `${money(quote?.rate?.input)} / ${money(quote?.rate?.output)}`;
  const cost = quote?.estimated_cost_usd;
  if (view.comparison_mode === "estimate") return money(cost);
  const comparable = Object.values(preview?.comparable ?? {});
  if (cost == null || !comparable.length) return "?";
  const minimum = Math.min(...comparable);
  if (minimum === 0) return cost === 0 ? "1×" : "∞×";
  return `${Number((cost / minimum).toPrecision(3))}×`;
}

function suggestions(control, values) {
  const id = `options-${control.name}`;
  control.setAttribute("list", id);
  return el("datalist", {id}, [...new Set(values)].sort().map(value => el("option", {value})));
}

function rateEditor(initial, verified) {
  const rows = el("div", {class: "rate-editor"});
  const originalDate = verified?.value;
  const normalizeCondition = value => value.trim().replace(/^<=/, "≤");
  function ratesChanged() {
    if (verified) verified.value = equal(read(), initial) ? originalDate : "";
  }
  rows.addEventListener("input", ratesChanged);
  function add(row = {}) {
    const condition = input("condition", row.condition ?? "default");
    condition.required = true;
    condition.setAttribute("list", "rate-conditions");
    condition.addEventListener("change", () => {
      condition.value = normalizeCondition(condition.value);
    });
    const controls = Object.entries(RATE_FIELDS).map(([key, label]) => {
      const control = input(key, row[key], "number");
      control.min = "0";
      control.step = "any";
      control.placeholder = "Unknown";
      return {key, label, control};
    });
    const entry = el("div", {class: "form-grid rate-editor-row"}, field("Condition", condition, true),
      controls.map(({label, control}) => field(label, control)));
    entry.append(button("Remove price row", () => {
      entry.remove();
      ratesChanged();
      updateStatus();
      addButton.focus();
    }, {class: "field full"}));
    rows.append(entry);
    return condition;
  }
  const addButton = button("Add price row", () => {
    add().focus();
    ratesChanged();
  });
  initial.forEach(add);
  function read() {
    return [...rows.children].map(entry => {
      const row = {};
      for (const control of entry.querySelectorAll("input")) {
        row[control.name] = control.name === "condition" ? normalizeCondition(control.value) :
          control.value === "" ? null : control.valueAsNumber;
      }
      return row;
    });
  }
  return {
    node: el("fieldset", {}, el("legend", {}, "Rates and thresholds"),
      el("p", {class: "notice"}, "USD per million tokens. Use default, ≤100K, >100K, or promotional through/before YYYY-MM-DD. Leave unknown rates blank."),
      verified ? el("p", {class: "notice"}, "Editing rates clears the pricing date. Set it again under Source verification after checking the new rates.") : null,
      el("datalist", {id: "rate-conditions"}, ["default", "≤100K", ">100K", "≤200K", ">200K", "≤272K", ">272K"]
        .map(value => el("option", {value}))), rows, addButton),
    read,
  };
}

function updateMarker(model, policy) {
  const date = model.eligibility.retired_for_most_users_on;
  const restriction = policy !== "automatic" ? POLICY_LABELS[policy] :
    Object.keys(model.eligibility).length ? "Eligibility conditions apply" : "";
  return [restriction, date && `Retirement for most users: ${date}`].filter(Boolean).join(" · ");
}

function chipNode(lane, chip, index) {
  const id = chip.id;
  const model = draft.models[id];
  const policy = effectivePolicy(id);
  const marker = updateMarker(model, policy);
  const detail = [marker, chip.effort && `Effort override: ${EFFORTS[chip.effort]}`].filter(Boolean).join(" · ");
  const first = lane !== UNASSIGNED && index === 0;
  const price = chipPrice(id);
  const main = button(`Edit ${model.display_name}`, () => openInspector({id, lane}), {
    class: "chip-main", "data-focus": `${lane}|${id}`, "aria-label": `Edit ${model.display_name}${first ? ", primary preference" : ""}`,
    onfocus: event => { if (event.currentTarget.matches(":focus-visible")) showPriceDetail(event.currentTarget, id, detail); },
    onblur: hidePriceDetail,
    onpointerenter: event => { if (event.pointerType !== "touch") showPriceDetail(event.currentTarget, id, detail); },
    onpointerleave: event => { if (document.activeElement !== event.currentTarget) hidePriceDetail(); },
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
    policy !== "automatic" && first ? el("span", {class: "issue-warning"}, POLICY_LABELS[policy]) : null,
    marker && !(first && policy !== "automatic") ? el("span", {class: "chip-indicator", "aria-label": marker}, policy !== "automatic" ? icon("lock") : "◈") : null,
    chip.effort ? el("span", {class: "chip-indicator override", "aria-label": `Effort override: ${EFFORTS[chip.effort]}`}, EFFORTS[chip.effort]) : null,
    el("span", {class: "chip-rate"}, price)]);
  return el("div", {class: `chip${first ? " first" : ""}`, draggable: "true", "data-id": id,
    ondragstart: event => { hidePriceDetail(); startDrag(event, {id, from: lane}); }, ondragend: cancelDrag,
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
  hidePriceDetail();
  const search = $("#search").value.trim().toLowerCase();
  const retiredMatches = Object.entries(draft.retired_models).filter(([id, record]) =>
    search && [id, record.display_name, record.provider].some(value => value?.toLowerCase().includes(search)));
  $("#retired-matches").hidden = !retiredMatches.length;
  $("#retired-matches").textContent = `View retired matches (${retiredMatches.length})`;
  $("#retired-matches").onclick = () => showRetired(retiredMatches);
  const filtering = Boolean(selectedFilters());
  const active = [filters.provider, POLICIES[filters.policy], filters.assigned].filter(Boolean);
  const count = active.length;
  $("#clear-active").textContent = count ? `Clear filters · ${active.join(", ")}` : "Clear search";
  $("#clear-active").hidden = !filtering || !$("#filters").hidden;
  $("#filter-count").textContent = count ? ` (${count})` : "";
  $("#filter").setAttribute("aria-label", count ? `Filter, ${count} active` : "Filter");
  const assigned = new Set(LANES.flatMap(lane => draft.categories[lane].models.map(chip => chip.id)));
  const all = Object.keys(draft.models).filter(id => !assigned.has(id)).map(id => ({id}));
  $("#categories").replaceChildren(...[...LANES, UNASSIGNED].map(lane => {
    const category = draft.categories[lane];
    const list = category?.models ?? all;
    const shown = list.filter(chip => draft.models[chip.id] && visible(chip.id, draft.models[chip.id], Boolean(category)));
    const collapse = !category && !expanded && !filtering;
    const display = collapse ? shown.slice(0, 3) : shown;
    const signal = category ? el("span", {class: "bars", "aria-hidden": "true"}, ...Array.from({length: 4}, () => el("i"))) :
      icon("tray");
    const options = category ? select(`${lane} default effort`, EFFORTS, category.default_effort, {
      "data-focus": `effort|${lane}`,
      title: "Default for models without overrides. Counts show compatible assignments.",
      onchange: event => commit({type: "default", lane, effort: event.target.value}, `${lane} default effort updated.`),
    }) : null;
    if (options) for (const option of options.options) {
      const supported = list.filter(chip => draft.models[chip.id].efforts.includes(chip.effort ?? option.value)).length;
      if (supported < list.length) {
        option.textContent += ` (${supported}/${list.length})`;
        option.disabled = true;
      }
    }
    const control = category ? el("label", {},
      el("span", {"aria-hidden": "true"}, icon("bulb"), el("span", {class: "wide"}, " Effort ·")),
      options) : !filtering && shown.length > 3 ? button(expanded ? "Show fewer ⌃" : `Show all ${shown.length} ⌄`, () => {
      expanded = !expanded;
      renderBoard(`expand|${lane}`);
    }, {"aria-expanded": String(expanded), "data-focus": `expand|${lane}`}) : null;
    const header = el("div", {class: "lane-head"},
      el("h2", {id: `lane-${lane}`, tabindex: "-1"}, signal, lane, el("span", {class: "count"}, filtering ? `${shown.length} of ${list.length}` : String(list.length))),
      button(`${lane} examples`, () => showDialog(`${lane} examples`, [el("p", {}, EXAMPLES[lane])]), {
        class: "lane-description", title: `Show ${lane} examples`, "aria-label": `${lane} examples`, "data-focus": `help|${lane}`,
      }, PURPOSES[lane]),
      control);
    const chips = el("div", {class: "chips"}, ...display.map(chip => chipNode(lane, chip, list.indexOf(chip))),
      !display.length ? el("span", {class: "empty"}, selectedFilters() ? "No matches" : category ? "No models assigned" : "All models are assigned") : null,
      category ? button(`Add model to ${lane}`, () => openPicker(lane), {
        class: "add-chip", "aria-label": `Add model to ${lane}`, "data-focus": `add|${lane}`,
      }, icon("add")) : null);
    return el("section", {class: "lane", "data-lane": lane, "aria-labelledby": `lane-${lane}`,
      ondragover: event => dragOver(event, lane), ondragleave: event => {
        if (!event.currentTarget.contains(event.relatedTarget)) clearMarker();
      }, ondrop: event => drop(event, lane),
    }, header, filtering && category && list.length && !shown.includes(list[0]) ?
      el("p", {class: "notice"}, `Primary hidden by filters: ${draft.models[list[0].id].display_name}`) : null, chips);
  }));
  if (filtering && !$("#categories .chip")) {
    $("#categories").replaceChildren(el("p", {role: "status"}, "No matching active models. Try another name or clear the filters."));
  }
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
  const affected = memberships(draft, id);
  const apply = effort => {
    if (lane === UNASSIGNED) expanded = true;
    const verb = lane === UNASSIGNED ? "unassigned" : action.from === lane ? "reordered" :
      affected.includes(lane) ? "placed" : action.copy && action.from ? "copied" : action.from ? "moved" : "assigned";
    const where = lane === UNASSIGNED ? "" : ` in ${lane}${effort ? " with " + EFFORTS[effort] + " effort" : ""}`;
    commit({type: "place", ...action, effort}, `${name} ${verb}${where}.`, `${lane}|${id}`);
  };
  if (lane !== UNASSIGNED && !affected.includes(lane)) {
    const level = draft.categories[lane].default_effort;
    const supported = draft.models[id].efforts;
    if (!supported.includes(level)) {
      const choices = keys => el("div", {class: "effort-options"},
        keys.map(key => button(EFFORTS[key], () => { closeDialog(false); apply(key); })));
      showDialog(`Choose an effort for ${name}`, [
        el("p", {}, `${lane} defaults to ${EFFORTS[level]}. Select an effort for this assignment.`),
        supported.length ? el("div", {}, el("strong", {}, "Already supported"), choices(supported)) : null,
        el("strong", {}, "Add a supported level"),
        el("p", {class: "notice"}, "Choose only a level your runtime accepts. It will be added to the model and used here."),
        choices(Object.keys(EFFORTS).filter(key => !supported.includes(key))),
        el("div", {class: "form-actions"}, button("Cancel", () => closeDialog())),
      ]);
      return;
    }
  }
  if (lane === UNASSIGNED && affected.length > 1) {
    confirmAction(`Unassign ${name}?`, `Remove its memberships in ${affected.join(", ")}. The model stays in the catalog.`, "Unassign model", apply);
  } else {
    apply();
  }
}

function modelOptions(entries) {
  return el("datalist", {id: "model-ids"}, entries.map(([value, model]) =>
    el("option", {value, label: `${model.display_name} · ${model.availability} · ${POLICY_LABELS[effectivePolicy(value)]}`})));
}

function resolveModel(value) {
  const key = value.trim();
  if (own(draft.models, key)) return key;
  const matches = Object.keys(draft.models).filter(id => draft.models[id].display_name.toLowerCase() === key.toLowerCase());
  return matches.length === 1 ? matches[0] : key;
}

function openPicker(lane) {
  const choices = Object.entries(draft.models).filter(([id]) => !memberships(draft, id).includes(lane));
  choices.sort(([a, left], [b, right]) => Number(Boolean(memberships(draft, a).length)) -
    Number(Boolean(memberships(draft, b).length)) || left.display_name.localeCompare(right.display_name));
  const level = draft.categories[lane].default_effort;
  const picker = el("input", {type: "search", placeholder: "Name, ID, provider or task", oninput: renderChoices});
  const results = el("div", {class: "picker-results"});
  function renderChoices() {
    const term = picker.value.trim().toLowerCase();
    const matches = choices.filter(([id, model]) => {
      const profile = profileFor(id);
      return [id, model.display_name, model.provider, profile?.task, profile?.strength, featureSummary(profile)]
        .some(value => value?.toLowerCase().includes(term));
    });
    results.replaceChildren(...matches.map(([id, model]) => {
      const policy = POLICY_LABELS[effectivePolicy(id)];
      const info = [model.availability, policy, memberships(draft, id).join(", ") || "Not assigned",
        model.efforts.includes(level) ? EFFORTS[level] : "Choose effort"];
      const summary = profileSummary(profileFor(id));
      return button(model.display_name, () => {
        closeDialog(false);
        move({id, lane, copy: true});
      }, {}, [el("strong", {}, model.display_name), el("small", {}, id),
        summary ? el("span", {class: "profile-task"}, summary) : null, el("span", {}, info.join(" · "))]);
    }));
    if (!matches.length) results.append(el("p", {role: "status"}, "No matching models available. Try another name or task."));
  }
  renderChoices();
  picker.addEventListener("keydown", event => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    if (results.childElementCount === 1) results.querySelector("button")?.click();
    else results.querySelector("button")?.focus();
  });
  const form = el("div", {}, field("Choose a model", picker),
    el("p", {class: "notice"}, `Select to assign. Unassigned models appear first. Default effort: ${EFFORTS[level]}.`), results);
  showDialog(`Add model to ${lane}`, choices.length ? [form] : [el("p", {}, "Every active model is already assigned to this category.")]);
  picker.addEventListener("profilesready", renderChoices);
  if (choices.length) picker.focus();
}

let narrowInspector;
function syncInspectorModal() {
  const modal = narrowInspector.matches && !$("#inspector").hidden;
  $("#board-panel").inert = modal;
  $(".header").inert = modal;
  $("#inspector").setAttribute("aria-modal", String(modal));
  $("#inspector").setAttribute("role", modal ? "dialog" : "complementary");
}

let initialInspectorValues;
function inspectorValues() {
  const controls = $("#inspector").querySelectorAll("input, select, textarea");
  return JSON.stringify(Array.from(controls, control =>
    [control.name, control.type === "checkbox" ? control.checked : control.value, control.validity.badInput]));
}

function pendingInspector() {
  return !$("#inspector").hidden && initialInspectorValues !== inspectorValues();
}

function confirmInspectorExit(proceed = () => {}) {
  if (!pendingInspector()) return false;
  confirmAction("Discard unapplied edits?", "These edits have not been applied to the draft. Cancel to keep editing.",
    "Discard edits", () => {
      closeInspector();
      proceed();
    });
  if (!$("#inspector").contains(dialogReturn)) dialogReturn = $("#inspector [name=display_name]");
  return true;
}

function dismissInspector() {
  const key = $("#inspector").dataset.origin;
  const back = () => {
    if (!key) return;
    showUpdates();
    const target = $("#dialog").querySelector(`[data-key="${key}"] .review-update`);
    if (target) {
      revealControl(target);
      target.focus();
      target.closest("article").scrollIntoView({block: "center"});
    }
  };
  if (!confirmInspectorExit(back)) {
    closeInspector();
    back();
  }
}

function closeInspector(restoreFocus = true) {
  if ($("#inspector").hidden) return;
  $("#inspector").hidden = true;
  hidePriceDetail();
  updateStatus();
  syncInspectorModal();
  if (restoreFocus) {
    if (inspectorReturn?.isConnected) inspectorReturn.focus();
    else grabFocus(inspectorReturn?.dataset.focus);
    hidePriceDetail();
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

function eligibilityFields(rules, prefix) {
  const fields = [];
  const controls = [];
  function add(key, label, control, read) {
    control.name = `${prefix}.${key}`;
    fields.push(field(label, control, true));
    const initial = control.value;
    controls.push(result => {
      if (initial === control.value) return;
      const value = read(control.value);
      if (value === undefined) delete result[key];
      else result[key] = value;
    });
  }
  for (const [key, label] of Object.entries({
    plan_any_of: "Allowed plans", surface_any_of: "Allowed surfaces", retirement_exception_plans: "Plans exempt from retirement",
  })) {
    const area = el("textarea", {rows: 2, placeholder: "One ID per line"});
    area.value = (rules[key] ?? []).join("\n");
    add(key, label, area, raw => {
      const ids = raw.split("\n").map(id => id.trim()).filter(Boolean);
      return ids.length ? ids : undefined;
    });
  }
  for (const [key, label] of Object.entries({
    enterprise_admin_enablement_required: "Admin approval required",
    enterprise_default_enabled: "Enabled by default for enterprise",
    special_retention_confirmation_required: "Retention confirmation required",
  })) {
    add(key, label, select(label, {"": "Unspecified", true: "Yes", false: "No"}, String(rules[key] ?? "")),
      value => value ? value === "true" : undefined);
  }
  const notes = el("textarea", {rows: 2});
  notes.value = rules.special_conditions ?? "";
  add("special_conditions", "Other conditions", notes, value => value.trim() || undefined);
  if (prefix !== "eligibility") {
    add("retired_for_most_users_on", "Retirement for this effort", input("", rules.retired_for_most_users_on, "date"),
      value => value || undefined);
  }
  return {fields, read() {
    const result = {...rules};
    controls.forEach(save => save(result));
    return result;
  }};
}

function eligibilityEditor(model, efforts) {
  const common = eligibilityFields(model.eligibility, "eligibility");
  const overrides = new Map();
  const blocks = efforts.map(({effort, control}) => {
    const block = el("details", {}, el("summary", {}, `${EFFORTS[effort]} rules`));
    const existing = own(model.effort_eligibility, effort);
    const editor = eligibilityFields(model.effort_eligibility[effort] ?? {}, `effort_eligibility.${effort}`);
    overrides.set(effort, editor);
    block.append(...editor.fields);
    const sync = () => { block.hidden = !control.checked && !existing && !Object.keys(editor.read()).length; };
    control.addEventListener("change", sync);
    sync();
    return block;
  });
  return {
    node: el("details", {class: "field full"}, el("summary", {}, "Eligibility rules"),
      el("p", {class: "notice"}, "Leave blank for unrestricted access. Retirement exceptions need a retirement date."),
      common.fields, el("p", {class: "notice"}, "Optional restrictions by supported effort"), blocks),
    read(retirement) {
      const eligibility = common.read();
      if (retirement) eligibility.retired_for_most_users_on = retirement;
      else delete eligibility.retired_for_most_users_on;
      const effort_eligibility = {};
      for (const [effort, editor] of overrides) {
        const rules = editor.read();
        const keepEmpty = efforts.some(row => row.effort === effort && row.control.checked) &&
          equal(model.effort_eligibility[effort], {});
        if (Object.keys(rules).length || keepEmpty) effort_eligibility[effort] = rules;
      }
      return {eligibility, effort_eligibility};
    },
  };
}

function proposedIdentity(name) {
  const id = normalized(name.trim()).replace(/-+/g, "-");
  const tokens = id.split("-");
  const family = Object.values(draft.models).find(model =>
    model.family && tokens.includes(model.family.toLowerCase()))?.family;
  return {id: /^[a-z0-9]+(?:[.-][a-z0-9]+)*$/.test(id) && !identityCollision(draft, id) ? id : "", family};
}

function verificationFields(model, {suggested, duplicate, proposal, restore}) {
  const sourceLabels = Object.fromEntries(Object.keys(draft.sources).map(key => [key, key.replaceAll("_", " ")]));
  return Object.entries(draft.sources).map(([key, source]) => {
    let link = null;
    try {
      const url = new URL(source.url);
      if (["http:", "https:"].includes(url.protocol)) link = el("a", {href: url.href, target: "_blank", rel: "noopener noreferrer"}, "Open source");
    } catch {
      // An invalid source URL is displayed through validation.
    }
    const date = suggested && key === "model_catalog" ? proposal?.verified_at?.slice(0, 10) : model.verification[key];
    const control = input(`verification.${key}`, duplicate ? "" : date, "date");
    const today = button("Today", () => {
      control.value = new Date().toISOString().slice(0, 10);
      control.dispatchEvent(new Event("input", {bubbles: true}));
      control.focus();
    }, {"aria-label": `Set ${sourceLabels[key]} verification to today (UTC)`, class: "plain"});
    control.required = key === "model_catalog" && Boolean(restore || suggested);
    return {key, control, row: el("div", {}, field(sourceLabels[key], control), link, today)};
  });
}

function assignmentFields(lane, previous) {
  const categories = lane && LANES.includes(lane) ? [lane, ...LANES.filter(key => key !== lane)] : LANES;
  return categories.map(category => {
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
}

function openInspector(options = {}) {
  hidePriceDetail();
  if (confirmInspectorExit(() => openInspector(options))) return;
  const {id, lane, duplicate = false, restore = false, issueField, suggested, proposal, issueMessage} = options;
  const inspector = $("#inspector");
  if (inspector.hidden) inspectorReturn = document.activeElement;
  const suggestion = suggested ? proposedIdentity(suggested.name) : {};
  const blank = {
    display_name: suggested?.name ?? "", provider: suggested?.provider ?? "", family: suggestion.family ?? "", availability: suggested?.["release status"] || "unknown",
    routing_policy: suggested ? "explicit_only" : "automatic", eligibility: {}, effort_eligibility: {},
    verification: suggested?.rates ? {pricing: proposal.pricing_verified} : {},
    efforts: [], rates: suggested?.rates ?? [],
  };
  const restoreKey = restore ? id : undefined;
  const retired = restore ? draft.retired_models[id] : undefined;
  const previous = id && !duplicate && !restore ? id : undefined;
  const model = restore ? {...blank, ...restorationFacts(retired)} :
    id ? draft.models[id] : blank;
  const name = input("display_name", model.display_name);
  const confirmedIdentity = input("verified_runtime_identity", "", "checkbox");
  const stable = input("id", duplicate ? "" : id ?? suggestion.id);
  if (!id && !suggested) {
    let automatic = true;
    stable.addEventListener("input", () => { automatic = false; });
    name.addEventListener("input", () => {
      if (automatic) stable.value = proposedIdentity(name.value).id;
    });
  }
  stable.required = true;
  name.required = true;
  const provider = input("provider", model.provider);
  const family = input("family", model.family);
  const newProvider = el("small", {class: "field full notice", hidden: ""});
  provider.addEventListener("input", () => {
    const value = provider.value.trim();
    newProvider.hidden = !value || Object.values(draft.models).some(record => record.provider === value);
    newProvider.textContent = `New provider “${value}”. Check the spelling before adding it.`;
  });
  provider.required = true;
  family.required = true;
  const availability = input("availability", model.availability);
  const routing = select("Routing policy", POLICIES, model.routing_policy, {name: "routing_policy"});
  const retirement = input("retirement", model.eligibility.retired_for_most_users_on, "date");
  const verification = verificationFields(model, options);
  const rates = rateEditor(model.rates, verification.find(row => row.key === "pricing")?.control);
  const efforts = Object.entries(EFFORTS).map(([effort, label]) => {
    const control = el("input", {type: "checkbox", name: `efforts.${effort}`, checked: model.efforts.includes(effort)});
    return {effort, control, row: field(label, control)};
  });
  const rules = eligibilityEditor(model, efforts);
  const assignments = restore || suggested ? [] : assignmentFields(lane, previous);
  // An override requires its level only while that assignment is active.
  // Restore the operator's own checkbox choice if they switch levels or cancel the assignment.
  function syncEfforts() {
    const required = new Set(assignments.filter(row => row.checked.checked).map(row => row.override.value));
    for (const row of efforts) {
      const {control, effort} = row;
      const locked = required.has(effort);
      if (locked === control.disabled) continue;
      if (locked) row.beforeOverride = control.checked;
      control.disabled = locked;
      control.checked = locked || row.beforeOverride;
      control.dispatchEvent(new Event("change"));
    }
  }
  for (const {checked, override} of assignments) {
    checked.addEventListener("change", syncEfforts);
    override.addEventListener("change", syncEfforts);
  }
  syncEfforts();
  const errorNode = el("p", {class: "issue-error", role: "alert"}, issueMessage);
  const confirmed = el("input", {type: "checkbox", required: "", name: "confirm"});
  const title = restore ? "Restore model" : duplicate ? "Duplicate model" : previous ? model.display_name : "Add model";
  const form = el("form", {onsubmit: async event => {
    event.preventDefault();
    const intent = event.submitter?.name;
    errorNode.textContent = "";
    try {
      const id = stable.value.trim();
      if (suggested && normalized(provider.value.trim()) !== normalized(suggested.provider)) {
        provider.focus();
        throw new Error(`These source details apply to ${suggested.provider}. Use Add model for a different provider.`);
      }
      if (identityCollision(draft, id, previous ?? restoreKey)) {
        stable.focus();
        throw new Error("A model with this ID already exists.");
      }
      const record = {
        ...model,
        display_name: name.value.trim(), provider: provider.value.trim(), family: family.value.trim(),
        availability: availability.value.trim(), routing_policy: routing.value,
        ...rules.read(retirement.value),
        rates: rates.read(), verification: {},
      };
      const selected = efforts.filter(({control}) => control.checked).map(({effort}) => effort);
      record.efforts = [...model.efforts.filter(key => selected.includes(key)), ...selected.filter(key => !model.efforts.includes(key))];
      for (const [key, conditions] of Object.entries(record.effort_eligibility)) {
        if (!record.efforts.includes(key)) {
          focusField(`efforts.${key}`);
          throw new Error(`Keep ${EFFORTS[key]} selected or clear its eligibility rules first.`);
        }
        if (conditions.retirement_exception_plans && !conditions.retired_for_most_users_on) {
          focusField(`effort_eligibility.${key}.retired_for_most_users_on`);
          throw new Error("Enter a retirement date for the plans with exceptions.");
        }
      }
      if (record.eligibility.retirement_exception_plans && !retirement.value) {
        retirement.focus();
        throw new Error("Enter a retirement date for the plans with exceptions.");
      }
      for (const {category, checked, override} of assignments) {
        if (!checked.checked || override.value) continue;
        const effective = draft.categories[category].default_effort;
        if (!record.efforts.includes(effective)) {
          override.focus();
          const choices = record.efforts.map(key => EFFORTS[key]).join(", ");
          throw new Error(`${category} uses ${EFFORTS[effective]}. ${choices ? "Choose a supported effort (" + choices + ")." : "Select the efforts this model supports."}`);
        }
      }
      for (const {key, control} of verification) if (control.value) record.verification[key] = control.value;
      if (suggested && normalized(suggested.name) !== normalized(id) && record.verification.model_catalog) {
        record.aliases = [{name: suggested.name, from: record.verification.model_catalog}];
      }
      if ((restore || suggested) && (!record.availability || record.availability === "unknown")) {
        availability.focus();
        throw new Error("Enter a verified availability status before applying.");
      }
      if (suggested && (!record.efforts.length || !confirmedIdentity.checked)) {
        focusField(record.efforts.length ? confirmedIdentity.name : efforts[0].control.name);
        throw new Error(record.efforts.length ? "Confirm the ID and efforts you checked." : "Select at least one supported effort.");
      }
      if (restore && (!confirmed.checked || !record.verification.model_catalog)) {
        throw new Error("Confirm availability and enter the model catalog verification date before restoring.");
      }
      const actions = [{type: "model", id, previous: previous ?? restoreKey, restore: restoreKey, record}];
      for (const {category, checked, rank, override} of assignments) {
        actions.push({type: "membership", id, lane: category, assigned: checked.checked,
          rank: rank.valueAsNumber || 1, effort: override.value});
      }
      const target = assignments.find(row => row.checked.checked)?.category ?? UNASSIGNED;
      closeInspector();
      if (target === UNASSIGNED) expanded = true;
      const focus = `${target}|${id}`;
      const applied = commit({type: "batch", actions}, `${record.display_name} updated in the draft.`, focus);
      if (intent === "simulate") {
        openSimulator();
        return;
      }
      if (intent === "review" && dirty()) {
        await reviewDraft();
        return;
      }
      const pending = lastPreview;
      if (!applied || !await pending || pending !== lastPreview || !inspector.hidden || $("#dialog").open) return;
      const error = preview.issues.find(issue => issue.severity === "error" && issueTarget(issue)?.id === id);
      if (error && document.activeElement?.dataset.focus === focus) {
        openInspector({...issueTarget(error), issueMessage: `Applied to draft. ${error.message}`});
      }
    } catch (error) {
      errorNode.textContent = error.message;
    }
  }}, previous ? profilePanel(profileFor(id), id) : null,
  el("div", {class: "form-grid"},
    !previous && !restore ? field("Display name", name, true) : null,
    field("Stable model ID", stable, true),
    !id && !suggested ? el("small", {class: "field full notice"}, "Suggested from the display name. Enter the exact ID your runtime accepts.") : null,
    previous ? el("small", {class: "field full notice"}, "Changing this ID updates all assignments. External callers must use the new ID.") : null,
    suggested ? el("small", {class: "field full notice"}, suggestion.id ?
      "Suggested from the display name. Check this ID against your runtime’s model list before adding." :
      "Copy the exact model ID from your runtime’s model list.") : null,
    previous || restore ? field("Display name", name, true) : null, field("Provider", provider), field("Family", family), newProvider,
    [provider, family, availability].map(control => suggestions(control,
      Object.values(draft.models).map(record => record[control.name]))),
    field("Status / availability", availability), field("Routing policy", routing), field("Retirement for most users", retirement, true),
    previous && effectivePolicy(id) !== model.routing_policy ?
      el("p", {class: "notice field full"}, `Effective family policy: ${POLICY_LABELS[effectivePolicy(id)]}`) : null,
    assignments.length ? el("fieldset", {id: "assignments"}, el("legend", {}, "Category assignments and rank"),
      el("p", {class: "notice"}, "Choose a category and position to move or copy. Position 1 is the configured preference."),
      el("p", {class: "notice"}, "Choosing an effort adds it to this model’s supported levels. Check that your runtime accepts it."),
      assignments.map(({category, checked, rank, override}) => el("div", {class: "form-grid"},
        field(category, checked, true), field("Position", rank), field("Effort", override),
        button("Move first", () => {
          if (!checked.checked) checked.click();
          rank.value = "1";
          rank.dispatchEvent(new Event("input", {bubbles: true}));
          rank.focus();
        }, {class: "plain", "aria-label": `Move first in ${category}`})))) : null,
    el("details", {class: "field full", open: !previous ? "" : null},
      el("summary", {}, "Supported efforts"),
      el("p", {class: "notice"}, "Host default lets the runtime choose. To clear a locked level, change its category override first."),
      el("div", {class: "effort-options"}, efforts.map(({row}) => row)),
      suggested ? field("I checked the model ID and efforts in my runtime", confirmedIdentity, true) : null),
    rules.node,
    el("details", {class: "field full"}, el("summary", {}, "Pricing"), rates.node),
    el("details", {class: "field full", open: restore ? "" : null}, el("summary", {}, "Source verification"),
      verification.map(({row}) => row)),
    duplicate || restore ? field(duplicate ? "I verified the new model’s capabilities and rates" : "I rechecked availability, capabilities, and routing restrictions", confirmed, true) : null,
  ),
  el("div", {class: "form-actions"}, errorNode,
    button(proposal ? "Back to updates" : "Cancel", dismissInspector),
    el("button", {type: "submit", class: "primary"}, restore ? "Restore to Not assigned" : "Apply to draft"),
    el("button", {type: "submit", name: "review", class: "mobile-review"}, "Apply and review")));
  function focusField(key = "") {
    const [group, index] = key.split(".");
    const element = group === "rates" ? form.querySelectorAll("[name=condition]")[index ?? 0] ??
      form.querySelector(".rate-editor button") : form.elements[key] ?? form.elements[group];
    const target = element && !element.disabled ? element : previous ? name : stable;
    revealControl(target);
    target.focus();
    target.scrollIntoView({block: "nearest"});
  }
  form.addEventListener("invalid", revealInvalidField, true);
  form.addEventListener("input", event => {
    if (event.target === stable || event.target.name.startsWith("efforts.")) confirmedIdentity.checked = false;
    errorNode.textContent = "";
    updateStatus();
  });
  form.addEventListener("change", updateStatus);
  form.addEventListener("click", event => {
    if (event.target.closest(".rate-editor-row button, fieldset button")) updateStatus();
  });
  inspector.replaceChildren(el("div", {class: "panel-heading"},
    el("h2", {id: "inspector-title"}, title), button("Close", dismissInspector, {"aria-label": "Close inspector"}, "×")),
    ...(previous ? [el("div", {class: "model-tools"},
      button("Assignments", () => {
        $("#assignments").scrollIntoView({block: "start"});
        assignments[0].checked.focus({preventScroll: true});
      }),
      button("Duplicate", () => openInspector({id, duplicate: true})), button("Retire", () => retire(id)))] : []),
    ...(!previous ? [el("p", {class: "notice"}, suggested ? "Check the suggested details, then apply to the draft. The model will stay unassigned." : restore ?
      "Verify availability, supported efforts and the model catalog date. This model starts in Not assigned." :
      "Apply edits to the draft, then use Save changes to write the catalog.")] : []),
    ...(proposal ? [el("div", {class: "notice"}, reviewEvidence(proposal))] : []),
    ...(id && !restore ? [el("details", {class: "notice"}, el("summary", {}, "Current pricing"),
      el("div", {class: "rate-summary"}, priceDetails(id, true)))] : []), form);
  inspector.dataset.origin = proposal?.fingerprint ?? "";
  initialInspectorValues = inspectorValues();
  announce();
  inspector.hidden = false;
  updateStatus();
  inspector.scrollTop = 0;
  syncInspectorModal();
  if (previous && !issueField) inspector.querySelector(".panel-heading button").focus({preventScroll: true});
  else focusField(issueField ?? (!id && !suggested ? "display_name" : ""));
}

function retire(id) {
  const name = draft.models[id].display_name;
  const affected = memberships(draft, id);
  const primaries = affected.filter(lane => draft.categories[lane].models[0].id === id);
  confirmAction(`Retire ${name}?`, [
    pendingInspector() ? "Discard unapplied edits to this model." : "",
    affected.length ? `Remove memberships in ${affected.join(", ")}.` : "Move this model to the retirement history.",
    primaries.length ? `Configured primary changes in ${primaries.join(", ")}.` : "",
  ].join(" "), "Retire model", () => {
    closeInspector(false);
    commit({type: "retire", id, date: preview?.date ?? new Date().toISOString().slice(0, 10)}, `${name} retired in the draft.`);
    $("#retired").focus();
  });
}

function showRetired(entries = Object.entries(draft.retired_models)) {
  const retired = entries.sort(([, a], [, b]) => (b.retired_on ?? "").localeCompare(a.retired_on ?? ""));
  showDialog("Retired models", retired.length ? [el("ul", {}, retired.map(([id, record]) =>
    el("li", {}, `${record.display_name}${id === record.display_name ? "" : " · " + id}${record.provider ? " · " + record.provider : ""}${record.retired_on ? ` · ${record.retired_on}` : ""} `,
      button(`Restore ${record.display_name}`, () => {
        closeDialog(false);
        $("#retired").focus();
        openInspector({id, restore: true});
      }, {"aria-label": `Restore ${record.display_name}`}, "Restore"))))] : [el("p", {}, "There are no retired models.")]);
}

function showDialog(title, content) {
  hidePriceDetail();
  const dialog = $("#dialog");
  if (!dialog.open) dialogReturn = document.activeElement;
  delete dialog.dataset.panel;
  dialog.replaceChildren(el("div", {class: "panel-heading"},
    el("h2", {id: "dialog-title"}, title), button("Close", () => closeDialog(), {"aria-label": "Close dialog"}, "×")),
  ...content.filter(item => item != null));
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
  const pending = pendingInspector();
  const issues = preview?.issues ?? [];
  const errors = issues.filter(issue => issue.severity === "error").length;
  const warnings = issues.filter(issue => issue.severity === "warning").length;
  const status = $("#issues");
  status.hidden = false;
  status.textContent = errors ? `⊗ ${errors} ${errors === 1 ? "error" : "errors"}` :
    warnings ? `⚠ ${warnings} ${warnings === 1 ? "warning" : "warnings"}` :
    readOnly ? "Catalog read-only" : preview?.failed ? "Validation unavailable" : preview ? "⊙ Catalog valid" : "Checking catalog…";
  if (errors && warnings) status.textContent += ` · ${warnings} warning${warnings === 1 ? "" : "s"}`;
  const summary = $("#validation-summary");
  summary.hidden = !errors || readOnly;
  summary.textContent = `${status.textContent} · Resolve errors before saving or simulating`;
  status.className = `plain ${errors ? "issue-error" : warnings ? "issue-warning" : preview && !preview.failed ? "valid" : ""}`;
  $("#status").textContent = readOnly ? "· Repair the catalog on disk and reload" :
    pending ? "· Unapplied edits" : dirty() ? "· Unsaved draft" : "· Saved catalog";
  $("#undo").title = before.length ? `Undo: ${before.at(-1).message}` : "Undo";
  $("#redo").title = after.length ? `Redo: ${after.at(-1).message}` : "Redo";
  $("#undo").disabled = !before.length || saving;
  $("#redo").disabled = !after.length || saving;
  $("#review").disabled = readOnly || (!dirty() && !pending) || saving;
  $("#review").lastChild.textContent = pending ? " Apply and review" : errors ? " Review errors" : " Save changes";
  $("#simulate").disabled = readOnly || saving;
  $("#simulate-label").textContent = pending ? "Apply and simulate" : "Simulate";
  $("#discard").hidden = readOnly || !dirty();
  $("#discard").disabled = saving;
  $("#retired").hidden = readOnly;
  const count = Object.keys(draft?.retired_models ?? {}).length;
  $("#retired").replaceChildren(icon("archive"), ` Retired models (${count})`);
}

function revealControl(control) {
  for (let node = control.closest("details"); node; node = node.parentElement.closest("details")) node.open = true;
}

function revealInvalidField(event) {
  revealControl(event.target);
}

function issueTarget(issue, catalog = draft) {
  const path = issue.path;
  const id = Object.keys(catalog?.models ?? {}).sort((a, b) => b.length - a.length).find(id =>
    path === `models.${id}` || path.startsWith(`models.${id}.`));
  if (id) {
    const field = path.slice(`models.${id}.`.length).replace("eligibility.retired_for_most_users_on", "retirement");
    return {id, issueField: field};
  }
  const [, lane, collection, index] = path.split(".");
  if (LANES.includes(lane)) {
    const chip = collection === "models" ? catalog.categories[lane]?.models?.[Number(index)] : null;
    if (chip && own(catalog.models, chip.id)) return {id: chip.id, lane,
      issueField: issue.code === "unverified_catalog_availability" ? "availability" : `effort.${lane}`};
    return {lane};
  }
  return null;
}

function issueList(issues) {
  return el("ul", {}, issues.map(issue => {
    const target = !readOnly && issueTarget(issue);
    const subject = target?.id ? draft.models[target.id].display_name + " · " : "";
    return el("li", {class: `issue-${issue.severity}`}, `${subject}${issue.message}${issue.path ? ` (${issue.path})` : ""}`, target ?
      button("Locate", () => {
        closeDialog();
        if (target.id) openInspector({...target, issueMessage: issue.message});
        else document.getElementById(`lane-${target.lane}`)?.focus();
      }, {class: "plain"}) : null);
  }));
}

function describeChanges() {
  const lines = [];
  const removed = Object.keys(base.models).filter(id => !own(draft.models, id) && !own(draft.retired_models, id));
  const added = Object.keys(draft.models).filter(id => !own(base.models, id) && !own(base.retired_models, id));
  const renamed = new Map();
  for (const old of removed) {
    const matches = added.filter(id => equal(base.models[old], draft.models[id]));
    if (matches.length !== 1 || removed.some(id => id !== old && equal(base.models[id], base.models[old]))) continue;
    const id = matches[0];
    renamed.set(old, id);
    const lanes = memberships(draft, id);
    lines.push(`${draft.models[id].display_name} ID: ${old} → ${id}. ${lanes.length ? "Assigned in " + lanes.join(", ") + ". " : ""}Update external callers.`);
  }
  const label = (catalog, id) => {
    if (!id) return "None";
    const name = catalog.models[id]?.display_name ?? id;
    return own(base.models, id) && own(draft.models, id) ? name : `${name} (${id})`;
  };
  for (const lane of LANES) {
    const old = base.categories[lane];
    const now = draft.categories[lane];
    if (equal(old, now)) continue;
    const describe = (catalog, chips) => chips.map(chip =>
      `${label(catalog, chip.id)}${chip.effort ? ` (${EFFORTS[chip.effort]})` : ""}`).join(" → ") || "Empty";
    const prior = old.models.map(chip => renamed.has(chip.id) ? {...chip, id: renamed.get(chip.id)} : chip);
    if (!equal(prior, now.models)) {
      const oldPrimary = old.models[0]?.id;
      const newPrimary = now.models[0]?.id;
      if (oldPrimary !== newPrimary) {
        lines.push(`${lane} configured primary: ${label(base, oldPrimary)} → ${label(draft, newPrimary)}`);
      }
      const policy = newPrimary && effectivePolicy(newPrimary);
      if (policy && policy !== "automatic" && policy !== "unknown") {
        lines.push(`${lane}: ${draft.models[newPrimary].display_name} is ${POLICIES[policy]}. Automatic dispatch skips it.`);
      }
      lines.push(`${lane} order\nBefore: ${describe(base, old.models)}\nAfter: ${describe(draft, now.models)}`);
    }
    if (old.default_effort !== now.default_effort) {
      lines.push(`${lane} default effort: ${EFFORTS[old.default_effort]} → ${EFFORTS[now.default_effort]}`);
    }
  }
  const ids = new Set([...Object.keys(base.models), ...Object.keys(draft.models)]);
  for (const id of ids) {
    if (renamed.has(id) || [...renamed.values()].includes(id)) continue;
    const old = own(base.models, id) && base.models[id];
    const model = own(draft.models, id) && draft.models[id];
    if (!old) lines.push(`${own(base.retired_models, id) ? "Restored" : "Added"} ${model.display_name} (${id})`);
    else if (!model) lines.push(`${own(draft.retired_models, id) ? "Retired" : "Removed ID for"} ${old.display_name} (${id})`);
    else if (!equal(old, model)) {
      const changed = Object.keys({...old, ...model}).filter(key => !equal(old[key], model[key]));
      const summary = changed.filter(key => key !== "rates").map(key => {
        const field = key.replaceAll("_", " ");
        return typeof model[key] === "string" ? `${field} (${old[key]} → ${model[key]})` : field;
      });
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
      `${catalog.models[entry.model]?.display_name ?? entry.model} [${entry.model}] (${entry.reasoning_effort ?? "host default"})`).join(" → ") || "Unavailable";
    return `${lane}\nBefore: ${path(previous[lane], base)}\nAfter: ${path(current[lane], draft)}`;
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
let baseIssues = [];
function applyPending(intent) {
  if (!pendingInspector()) return false;
  const form = $("#inspector form");
  const submit = el("button", {type: "submit", name: intent, hidden: true});
  form.append(submit);
  form.requestSubmit(submit);
  submit.remove();
  return true;
}

async function reviewDraft() {
  if (applyPending("review")) return;
  closeInspector(false);
  const current = draft;
  if (!preview || preview.failed) {
    const pending = lastPreview ?? requestPreview();
    await pending;
    if (preview?.failed) await requestPreview();
  }
  if (current !== draft || saving || !dirty()) return;
  const issues = preview?.issues ?? [];
  const blocked = !preview || preview.failed || issues.some(issue => issue.severity === "error");
  const existing = issues.filter(issue => issue.severity === "warning" && baseIssues.some(old => equal(old, issue)));
  const changed = issues.filter(issue => !existing.includes(issue));
  const lines = describeChanges();
  const routes = routeChanges(baseRoutes, preview?.routes);
  showDialog("Review changes", [
    el("p", {}, "Review the draft before writing it to the repository catalog."),
    el("ul", {}, lines.map(line => el("li", {}, line))),
    routes.length ? el("details", {}, el("summary", {}, "Affected routing paths"), el("ul", {},
      routes.map(line => el("li", {}, line)))) : null,
    changed.length ? issueList(changed) : null,
    existing.length ? el("details", {}, el("summary", {}, `Existing warnings (${existing.length})`), issueList(existing)) : null,
    blocked ? el("p", {class: "issue-error"}, "Resolve validation errors before saving.") : null,
    conflict ? el("p", {class: "issue-error"}, conflict) : null,
    conflictCatalog ? el("details", {}, el("summary", {}, "Changes on disk since you opened the catalog"),
      el("pre", {}, jsonDiff(base, conflictCatalog).join("\n") || "The catalog contents match.")) : null,
    el("details", {}, el("summary", {}, "Raw JSON diff"), el("pre", {}, jsonDiff(base, draft).join("\n"))),
    el("div", {class: "form-actions"}, button("Back to board", () => closeDialog()),
      conflictCatalog ? button("Reconcile changes…", reconcileChanges) : null,
      needsReload ? button("Download draft", downloadDraft) : null,
      needsReload ? button("Reload catalog…", reloadConflict) : null,
      button("Confirm save", () => saveDraft(current), {class: "primary", disabled: blocked || needsReload})),
  ].filter(Boolean));
}

function clearDraftHistory() {
  before.length = after.length = 0;
  conflict = conflictCatalog = undefined;
  needsReload = false;
}

function readCatalogControls(data, response) {
  token = response.headers.get("X-Catalog-Token");
  rubric = data.rubric;
  failureOptions = data.failure_options;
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
    clearDraftHistory();
    closeDialog(false);
    announce("Catalog saved.");
    refreshDraft();
    $("#search").focus();
  } catch (error) {
    if (error.data?.issues && error.status === 422) preview = {...preview, issues: error.data.issues};
    conflict = error.message;
    needsReload = error.status === 409 || error.status === 500;
    conflictCatalog = error.status === 409 && !error.data?.read_only ? error.data?.catalog : undefined;
    announce(error.message);
  } finally {
    saving = false;
    updateStatus();
    if (dirty()) await reviewDraft();
  }
}

function downloadDraft() {
  const url = URL.createObjectURL(new Blob([JSON.stringify(draft, null, 2)], {type: "application/json"}));
  el("a", {href: url, download: "catalog-draft.json"}).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// A rename changes both the identity map and the lanes that reference it.
// Never combine two new uses of the same ID or resurrect a removed reference.
function identityConflict(original, local, disk) {
  function transitions(catalog) {
    const changes = new Map();
    for (const key of ["models", "retired_models"]) {
      const before = original[key] ?? {};
      const after = catalog[key] ?? {};
      for (const id of new Set([...Object.keys(before), ...Object.keys(after)])) {
        if (own(before, id) === own(after, id)) continue;
        const name = normalized(id);
        if (!changes.has(name)) changes.set(name, {});
        const change = changes.get(name);
        if (own(after, id)) change.added = {key, id, record: after[id]};
        else change.removed = {key, id, record: before[id]};
      }
    }
    return changes;
  }
  const left = transitions(local);
  const right = transitions(disk);
  const shared = [];
  for (const [name, change] of left) {
    if (!right.has(name)) continue;
    if (!equal(change, right.get(name))) return true;
    shared.push(change);
  }
  if (shared.length === left.size && shared.length === right.size) return false;
  // Two removals might restore or rename one model to different destinations.
  // Permit a matching retirement or an identical, independently evidenced rename.
  for (const {removed, added} of shared) {
    if (!removed || added) continue;
    if (!shared.some(other => other.added && equal(other.added.record, removed.record))) return true;
  }
  function touchesRemoval(changes, other) {
    for (const {removed} of changes.values()) {
      if (!removed) continue;
      const {key, id, record} = removed;
      if (!own(other[key] ?? {}, id)) continue;
      if (!equal(record, other[key][id])) return true;
      if (key === "models" && memberships(other, id).some(lane =>
        !equal(original.categories[lane].models, other.categories[lane].models))) return true;
    }
    return false;
  }
  return touchesRemoval(left, disk) || touchesRemoval(right, local);
}

// Keep ordered lists intact. Never resolve two different edits to the same value implicitly.
export function reconcile(original, local, disk, choose, path = []) {
  if (equal(local, original)) return disk;
  if (equal(disk, original) || equal(local, disk)) return local;
  if (![original, local, disk].every(value => value && typeof value === "object" && !Array.isArray(value))) {
    return choose(path, local, disk);
  }
  if (!path.length && original.categories && identityConflict(original, local, disk)) {
    return choose(["Model identity and assignments overlap. Keep one complete catalog"], local, disk);
  }
  const merged = {};
  for (const key of new Set([...Object.keys(local), ...Object.keys(disk)])) {
    const get = record => own(record, key) ? record[key] : undefined;
    const value = reconcile(get(original), get(local), get(disk), choose, [...path, key]);
    if (value !== undefined) setRecord(merged, key, value);
  }
  return merged;
}

function reconcileChanges() {
  const conflicts = [];
  const disk = conflictCatalog;
  const local = draft;
  const fields = [];
  reconcile(base, local, disk, (path, left, right) => {
    const label = path.join(" / ");
    const choice = select(label, {"": "Choose a version", draft: "My draft", disk: "On disk"}, "", {required: ""});
    conflicts.push(choice);
    fields.push(el("fieldset", {}, el("legend", {}, label),
      el("strong", {}, "My draft"), el("pre", {}, left === undefined ? "Removed" : JSON.stringify(left, null, 2)),
      el("strong", {}, "On disk"), el("pre", {}, right === undefined ? "Removed" : JSON.stringify(right, null, 2)),
      field("Keep", choice)));
  });
  const note = el("p", {class: "issue-error", role: "alert"});
  const form = el("form", {onsubmit: async event => {
    event.preventDefault();
    const submit = form.querySelector("[type=submit]");
    if (submit.disabled) return;
    submit.disabled = true;
    try {
      const {data, response} = await api("catalog");
      if (!form.isConnected || !$("#dialog").open || local !== draft) return;
      if (data.read_only || !equal(data.catalog, disk)) {
        conflictCatalog = data.read_only ? undefined : data.catalog;
        conflict = "The file changed again. Check the latest disk changes before continuing.";
        await reviewDraft();
        return;
      }
      let index = 0;
      const merged = reconcile(base, local, disk, (_, left, right) =>
        conflicts[index++].value === "draft" ? left : right);
      const baseline = await api("preview", {draft: disk, usage: view.workload});
      if (!form.isConnected || !$("#dialog").open || local !== draft) return;
      base = data.catalog;
      revision = data.revision;
      readCatalogControls(data, response);
      baseRoutes = baseline.data.routes;
      baseIssues = baseline.data.issues;
      clearDraftHistory();
      draft = merged;
      if (dirty()) before.push({catalog: base, message: "Reconciled draft changes."});
      closeDialog(false);
      refreshDraft();
      if (dirty()) await reviewDraft();
      else announce("The reconciled catalog matches the saved file.");
    } catch (error) {
      note.textContent = error.message;
      submit.disabled = false;
    }
  }}, el("p", {}, "Combine independent changes into a new draft and reset undo history. Nothing is written until you confirm the save."),
  conflicts.length ? el("p", {}, "For overlapping changes choose which value to keep.") :
    el("p", {}, "No overlapping edits."), fields, note,
  el("div", {class: "form-actions"}, button("Back", reviewDraft),
    el("button", {type: "submit", class: "primary"}, "Review merged draft")));
  showDialog("Reconcile changes", [form]);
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
          readCatalogControls(data, response);
          clearDraftHistory();
          closeDialog(false);
          renderFilters();
          refreshDraft();
          announce("Reloaded the disk catalog.");
          $("#search").focus();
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
  $("#theme").replaceChildren(icon({system: "system", dark: "moon", light: "theme"}[view.theme]));
  document.querySelectorAll("[data-mode]").forEach(button => button.setAttribute("aria-pressed", String(button.dataset.mode === view.comparison_mode)));
  $("#price-legend").textContent = {
    rates: "USD per 1M input / output tokens at this workload",
    estimate: "Estimated USD per attempt",
    relative: "Relative to cheapest unrestricted automatic choice",
  }[view.comparison_mode];
  const workload = view.workload;
  $("#workload").textContent = `Workload · ${workloadSummary(workload)}`;
  $("#workload").title = Object.entries(USAGE_FIELDS).map(([key, label]) => `${label}: ${workload[key] ?? (own(workload, key) ? "unknown" : 0)}`).join(" · ");
  $("#workload").hidden = false;
  if (view.comparison_mode === "relative") {
    const cheapest = Object.entries(preview?.comparable ?? {}).sort((a, b) => a[1] - b[1])[0];
    $("#price-legend").textContent = cheapest ? `1× = ${draft.models[cheapest[0]].display_name} · ${money(cheapest[1])}` :
      "No unrestricted baseline price";
  }
}

async function init() {
  try {
    const {data, response} = await api("catalog");
    readCatalogControls(data, response);
    base = data.catalog;
    draft = base;
    revision = data.revision;
    readOnly = data.read_only;
    preview = readOnly ? {issues: data.issues} : undefined;
    updateStatus();
    if (readOnly) {
      $("#categories").append(issueList(data.issues), button("Reload catalog", () => location.reload()));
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
    startDiscovery();
  } catch (error) {
    $("#status").textContent = error.message;
    $("#categories").append(button("Retry loading", () => location.reload()));
  }
}

const SOURCE_LABELS = {model_catalog: "Supported models", comparison: "Model comparison", pricing: "Models and pricing"};
const RATE_LABELS = {input: "Input", output: "Output", cached_input: "Cached input", cache_write: "Cache write"};
let discovery;
let discoveryTimer;
let discoveryGeneration = 0;
let discoveryPoll;
let discoveryCompare;
let showDismissed = false;
let actionableOnly = false;
let updateError = "";
const updateSelections = new Map();

function startDiscovery() {
  queueDiscovery(0);
  discoveryPoll = setInterval(() => refreshSources(false), 60 * 60 * 1000);
}

function queueDiscovery(delay = 180) {
  clearTimeout(discoveryTimer);
  discoveryTimer = setTimeout(() => loadDiscovery({
    redraw: $("#dialog").open && $("#dialog").dataset.panel === "updates",
  }), delay);
}

function discoveryState() {
  if (draftInvalid()) return "Check draft";
  if (discovery?.offline) return "Offline";
  if (updateError && !discovery) return "Check failed";
  if (!discovery || discovery.checking) return "Checking";
  const sources = Object.values(discovery.sources);
  const errors = sources.filter(source => source.status === "error").length;
  if (errors && errors === sources.length) return "Check failed";
  if (updateError || discovery.error || errors) return "Partial error";
  if (sources.some(source => source.stale)) return "Stale";
  if (discovery.suggestions.some(item => !item.dismissed)) return "Updates available";
  return "Current";
}

function paintDiscovery() {
  const status = discoveryState();
  const count = draftInvalid() ? 0 : discovery?.suggestions.filter(item => !item.dismissed && needsDecision(item)).length ?? 0;
  const badge = $("#updates .count");
  badge.hidden = !count;
  badge.textContent = count;
  $("#updates-state").textContent = status === "Updates available" || draftInvalid() ? "Updates" : status;
  $("#updates").title = `Catalog updates: ${status}`;
  $("#updates").setAttribute("aria-label", `Catalog updates: ${status}${count ? `, ${count} to review` : ""}`);
}

function draftInvalid() {
  return preview?.issues?.some(issue => issue.severity === "error");
}

async function loadDiscovery({redraw = false, confirm = false} = {}) {
  const generation = ++discoveryGeneration;
  const snapshot = draft;
  const baseline = base;
  discoveryCompare?.abort();
  if (draftInvalid()) {
    paintDiscovery();
    if (redraw && $("#dialog").open && $("#dialog").dataset.panel === "updates") renderUpdates();
    return;
  }
  const controller = new AbortController();
  discoveryCompare = controller;
  try {
    const {data} = await api("updates", {action: "compare", base: baseline, draft: snapshot}, controller.signal);
    if (generation !== discoveryGeneration || snapshot !== draft || baseline !== base) return;
    const profilesChanged = !equal(discovery?.profiles, data.profiles) || !equal(discovery?.sources, data.sources);
    discovery = data;
    if (profilesChanged) refreshHoverProfile();
    const panel = $("#inspector [data-profile]");
    if (profilesChanged && panel && !$("#inspector").hidden && !panel.contains(document.activeElement)) {
      const id = panel.dataset.profile;
      panel.replaceWith(profilePanel(profileFor(id), id, panel.querySelector("details")?.open));
    }
    if (profilesChanged && $("#dialog").open && !document.activeElement.closest(".picker-results")) {
      $("#dialog input[type=search]")?.dispatchEvent(new Event("profilesready"));
    }
    updateError = "";
    paintDiscovery();
    if ((redraw || confirm) && $("#dialog").open && $("#dialog").dataset.panel === "updates") renderUpdates();
    if (data.checking && !confirm) queueDiscovery(600);
    return data;
  } catch (error) {
    if (error.name !== "AbortError") {
      updateError = error.message;
      paintDiscovery();
      if (redraw && $("#dialog").dataset.panel === "updates") renderUpdates();
    }
  }
}

async function refreshSources(force = true) {
  try {
    const {data} = await api("updates", {action: "refresh", force});
    if (discovery) discovery = {...discovery, ...data, profiles: discovery.profiles, suggestions: discovery.suggestions};
    paintDiscovery();
    await loadDiscovery({redraw: force});
  } catch (error) {
    updateError = error.message;
    paintDiscovery();
    if ($("#dialog").dataset.panel === "updates") renderUpdates();
  }
}

function showUpdates() {
  renderUpdates();
  loadDiscovery({redraw: true});
}

function isSelected(item) {
  return item.action && (updateSelections.get(item.fingerprint) ?? item.preselected);
}

function moneyRate(value) {
  return value == null ? "Unknown" : `$${value}`;
}

function sourceQualifiers(item) {
  const notes = item.evidence.qualifiers ?? [];
  if (!notes.length) return null;
  return el("details", {class: "update-qualifiers"}, el("summary", {}, "Source notes"),
    notes.map(note => el("p", {}, note)));
}

function priceChanges(item) {
  const groups = new Map();
  for (const {condition, rate, old, new: next, percent} of item.deltas) {
    if (!groups.has(condition)) groups.set(condition, []);
    groups.get(condition).push(el("li", {}, `${RATE_LABELS[rate]} ${moneyRate(old)} → ${moneyRate(next)}`,
      percent != null ? ` (${percent > 0 ? "+" : ""}${percent}%)` : ""));
  }
  const differences = Array.from(groups, ([condition, rates]) =>
    el("div", {}, el("strong", {}, condition), el("ul", {}, rates)));
  return el("div", {class: "update-prices"}, el("span", {class: "muted"}, "USD per 1 million tokens"),
    differences, sourceQualifiers(item));
}

function reviewEvidence(item) {
  if (item.kind === "price") return priceChanges(item);
  if (item.kind === "availability") {
    const status = item.evidence["release status"];
    const changed = item.old !== status;
    return el("div", {},
      el("p", {}, changed ? `Catalog: ${item.old} · Published status: ${status}` : `Status unchanged (${status}).`),
      el("p", {class: "notice"}, changed ?
        "Check your plan before changing availability. Keep any narrower access limits that still apply." :
        "No change required. Check the source notes only if your access or retention rules have changed."),
      sourceQualifiers(item));
  }
  if (item.kind === "retirement") return el("div", {},
    el("p", {}, `Retirement ${item.proposed["retirement date"]}`,
      item.old ? ` · Saved cutoff ${item.old}` : ""),
    el("p", {}, `Suggested alternative · ${item.proposed["suggested alternative"] || "None listed"}`),
    sourceQualifiers(item));
  if (item.kind === "new model") return el("div", {},
    el("p", {}, `${item.evidence.provider} · ${item.evidence["release status"]} · Suggested placement: Not assigned`),
    item.profile ? profilePanel(item.profile) : null,
    el("p", {}, item.pricing_verified ? `Published rates included · Verified ${item.pricing_verified}` :
      "No verified price match. Check pricing before adding this model."),
    item.evidence.predecessors.length ? el("p", {}, `Suggested successor to ${item.evidence.predecessors.join(", ")}. Existing assignments can be changed separately on the board.`) : null,
    sourceQualifiers(item));
  if (item.kind === "unrecognized price model") return el("p", {}, "Confirm the runtime identity before using these published prices.");
  if (item.kind === "investigate disappearance") return el("p", {}, "This verified model is missing from the supported models table. Check its availability.");
  const guidance = {
    surfaces: "Check which tools can use this model. Edit eligibility only if your deployment is affected.",
    plans: "Compare the listed plans with your eligibility rules. Keep your current limits if they still apply.",
    capabilities: "Check whether these features affect your use of this model. No automatic change is needed.",
    "comparison evidence": "For reference only. Compare the published capabilities before changing assignments.",
  };
  return el("div", {}, guidance[item.kind] ? el("p", {class: "notice"}, guidance[item.kind]) : null,
    Object.entries(item.evidence).filter(([key]) => !["name", "qualifiers"].includes(key))
    .map(([key, value]) => el("p", {}, el("strong", {}, `${key} · `),
      item.old && typeof item.old === "object" && item.old[key] !== undefined && item.old[key] !== value
        ? `${item.old[key]} → ${value}` : value)),
    sourceQualifiers(item));
}

function updateSelectionStatus() {
  const count = document.querySelectorAll("#dialog .update-card input:checked").length;
  const apply = $("#apply-updates");
  if (!apply) return;
  apply.textContent = `Apply ${count} to draft`;
  apply.disabled = !count || discovery.checking;
  $("#dismiss-selected").disabled = !count;
}

function updateCard(item) {
  const checkbox = item.action && !item.dismissed ? el("input", {type: "checkbox",
    "aria-label": `Select ${item.kind} for ${item.name}`,
    onchange: event => {
      updateSelections.set(item.fingerprint, event.target.checked);
      updateSelectionStatus();
    }}) : null;
  if (checkbox) checkbox.checked = isSelected(item);
  const positions = Object.entries(item.categories);
  let action = null;
  if (!item.dismissed && !readOnly) {
    if (item.kind === "new model" && !item.stale) {
      action = button("Verify and add", () => {
        closeDialog(false);
        $("#updates").focus();
        openInspector({suggested: item.evidence, proposal: item});
      });
    } else if (item.kind !== "price" && !item.action && item.model_id && own(draft.models, item.model_id)) {
      action = button(item.kind === "availability" ? "Edit availability" : "Edit model", () => {
        closeDialog(false);
        $("#updates").focus();
        openInspector({id: item.model_id, proposal: item, issueField: item.kind === "availability" ? "availability" : undefined});
      });
    }
  }
  if (action) action.classList.add("review-update");
  return el("article", {class: "update-card", "data-key": item.fingerprint},
    el("div", {class: "update-card-heading"}, checkbox, el("strong", {}, item.name),
      el("span", {class: "update-kind"}, item.kind)),
    reviewEvidence(item),
    item.kind === "price" && item.action && !item.preselected ?
      el("p", {class: "notice"}, "This replaces price tiers or removes known rates. Review before selecting.") : null,
    item.conflict || item.stale ? el("p", {class: "notice"}, item.conflict ?? "Cached evidence. Refresh before applying.") : null,
    positions.length ? el("p", {}, positions.map(([lane, rank]) =>
      `${lane} #${rank}${rank === 1 && item.kind === "retirement" ? " (primary at risk)" : ""}`).join(" · ")) : null,
    el("div", {class: "update-card-actions"},
      el("span", {}, el("a", {href: item.url, target: "_blank", rel: "noopener noreferrer"}, SOURCE_LABELS[item.source]),
        item.verified_at ? ` · Verified ${item.verified_at.slice(0, 10)}` : ""),
      el("span", {class: "update-card-actions"}, action, button(item.dismissed ? "Revisit" : "Dismiss",
        () => updateDismissal([item]), {"aria-label": `${item.dismissed ? "Revisit" : "Dismiss"} ${item.kind} for ${item.name}`}))));
}

function needsDecision(item) {
  return item.action || ["new model", "retirement"].includes(item.kind);
}

function renderUpdates() {
  const dialog = $("#dialog");
  const existing = dialog.open && dialog.dataset.panel === "updates";
  const scroll = existing ? dialog.scrollTop : 0;
  const active = existing ? document.activeElement?.getAttribute("aria-label") : null;
  const activeId = existing ? document.activeElement?.id : null;
  const focusKey = existing ? document.activeElement?.closest(".update-card")?.dataset.key : null;
  const disclosureKey = details => details.closest(".update-card").dataset.key + ":" + details.className;
  const opened = new Set(existing ? [...dialog.querySelectorAll(".update-card details[open]")].map(disclosureKey) : []);
  const focusedSummary = focusKey && document.activeElement.matches("summary") ?
    disclosureKey(document.activeElement.parentElement) : null;
  const all = draftInvalid() ? [] : discovery?.suggestions ?? [];
  const visibleItems = all.filter(item => showDismissed || !item.dismissed);
  const actionable = visibleItems.filter(item => !item.dismissed && item.action);
  if (!existing || !actionable.length) actionableOnly = false;
  const items = actionableOnly ? actionable : visibleItems;
  const decisions = items.filter(needsDecision).sort((a, b) => Number(Boolean(b.action)) - Number(Boolean(a.action)));
  const notes = items.filter(item => !needsDecision(item));
  const sources = Object.entries(discovery?.sources ?? {});
  const selected = () => actionable.filter(isSelected);
  function selectAll(checked) {
    for (const item of actionable) updateSelections.set(item.fingerprint, checked);
    for (const input of dialog.querySelectorAll(".update-card input")) input.checked = checked;
    updateSelectionStatus();
  }
  showDialog("Catalog updates", [
    el("p", {role: "status"}, discoveryState(), updateError ? ` · ${updateError}` : ""),
    draftInvalid() ? el("p", {class: "notice"}, "Correct draft errors before comparing updates.") : null,
    discovery?.offline ? el("p", {class: "notice"}, "To check official sources, restart the editor without --offline.") : null,
    el("ul", {class: "update-status-list"}, sources.map(([name, source]) =>
      el("li", {}, el("a", {href: source.url, target: "_blank", rel: "noopener noreferrer"}, SOURCE_LABELS[name]),
        el("span", {}, source.checked_at ? `Checked ${source.checked_at.slice(0, 10)}` : "Unchecked",
          source.stale && source.verified_at ? ` · Cached ${source.verified_at.slice(0, 10)}` : "",
          source.status === "error" ? ` · Check failed${source.error ? ": " + source.error : ""}` : "")))),
    el("div", {class: "update-card-actions"},
      button("Refresh sources", () => refreshSources(), {disabled: discovery?.offline || discovery?.checking}),
      actionable.length && actionable.length < visibleItems.length ?
        button(actionableOnly ? "Show all updates" : `Bulk changes only (${actionable.length})`, () => {
          actionableOnly = !actionableOnly;
          renderUpdates();
        }, {id: "bulk-only"}) : null,
      all.some(item => item.dismissed) ? button(showDismissed ? "Hide dismissed" : "Show dismissed", () => {
        actionableOnly = false;
        showDismissed = !showDismissed;
        renderUpdates();
      }, {id: "toggle-dismissed"}) : null),
    decisions.length ? el("p", {class: "notice"}, "Select changes to apply together. Review new models individually before adding them.") : null,
    ...decisions.map(updateCard),
    notes.length ? el("details", {class: "update-notes", open: !decisions.length || dialog.querySelector(".update-notes[open]") ? "" : null},
      el("summary", {}, `Manual checks and source notes (${notes.length})`),
      el("p", {class: "notice"}, "These notices never change your draft automatically. Dismiss a notice to hide it until the source changes."),
      notes.map(updateCard)) : null,
    !items.length ? el("p", {}, discovery?.checking ? "Checking the official articles." : "No updates to review.") : null,
    !readOnly && actionable.length ? el("div", {class: "form-actions update-footer"},
      button("Select all", () => selectAll(true)),
      button("Clear selection", () => selectAll(false)),
      button("Dismiss selected", () => updateDismissal(selected()), {id: "dismiss-selected"}),
      button("Apply to draft", () => acceptUpdates(selected()), {class: "primary", id: "apply-updates"})) : null,
  ]);
  updateSelectionStatus();
  dialog.dataset.panel = "updates";
  for (const details of dialog.querySelectorAll(".update-card details")) {
    const key = disclosureKey(details);
    details.open = opened.has(key);
    if (key === focusedSummary) details.querySelector("summary").focus({preventScroll: true});
  }
  dialog.scrollTop = scroll;
  if (focusKey && !active && !focusedSummary) dialog.querySelector(`[data-key="${focusKey}"] .review-update`)?.focus({preventScroll: true});
  else if (activeId) document.getElementById(activeId)?.focus({preventScroll: true});
  else if (active) [...dialog.querySelectorAll("[aria-label]")].find(node => node.getAttribute("aria-label") === active)?.focus();
}

async function updateDismissal(items) {
  try {
    const fingerprints = items.map(item => item.fingerprint);
    await api("updates", {action: items[0].dismissed ? "revisit" : "dismiss", fingerprints});
    for (const key of fingerprints) updateSelections.delete(key);
    await loadDiscovery({redraw: true});
  } catch (error) {
    updateError = error.message;
    renderUpdates();
  }
}

async function acceptUpdates(selected) {
  const dialog = $("#dialog");
  if (!selected.length) return;
  const snapshot = draft;
  dialog.dataset.panel = "update-confirmation";
  for (const control of dialog.querySelectorAll(".update-card button, input, .update-footer button")) control.disabled = true;
  clearTimeout(discoveryTimer);
  const updated = await loadDiscovery({confirm: true});
  if (!dialog.open || dialog.dataset.panel !== "update-confirmation") return;
  const latest = new Map(updated?.suggestions.map(item => [item.fingerprint, item]));
  const actions = selected.map(item => latest.get(item.fingerprint))
    .filter(item => item?.action && !item.dismissed).map(item => item.action);
  if (updated?.checking || snapshot !== draft || actions.length !== selected.length
      || !selected.every((item, i) => equal(item.action, actions[i]))) {
    updateError = "The draft or source changed during review. Review the current suggestions.";
    renderUpdates();
    dialog.scrollTop = 0;
    return;
  }
  closeDialog();
  commit({type: "batch", actions}, "Applied selected updates to the draft.");
}

const USAGE_FIELDS = {
  input_tokens: "Uncached input tokens", cached_input_tokens: "Cached input tokens",
  cache_write_tokens: "Cache write tokens", output_tokens: "Output tokens",
};

function workloadSummary({input_tokens, output_tokens, cached_input_tokens = 0, cache_write_tokens = 0, cache_reuse_confirmed}) {
  const count = value => value?.toLocaleString() ?? "?";
  const parts = [`${count(input_tokens)} in / ${count(output_tokens)} out`];
  if (cached_input_tokens !== 0) parts.push(`${count(cached_input_tokens)} cached`);
  if (cache_write_tokens !== 0) parts.push(`${count(cache_write_tokens)} written`);
  if (cache_reuse_confirmed) parts.push("reuse confirmed");
  return parts.join(" · ");
}

function usageEditor(values) {
  const controls = Object.entries(USAGE_FIELDS).map(([key, label]) => {
    const fallback = key === "cached_input_tokens" || key === "cache_write_tokens" ? 0 : "";
    const control = input(key, own(values, key) ? values[key] : fallback, "number");
    control.min = "0";
    control.max = String(Number.MAX_SAFE_INTEGER);
    control.step = "1";
    control.placeholder = "Unknown";
    return {key, label, control};
  });
  const reuse = el("input", {type: "checkbox", name: "cache_reuse_confirmed", checked: values.cache_reuse_confirmed ?? false});
  return {
    node: el("fieldset", {}, el("legend", {}, "Token workload"),
      el("div", {class: "form-grid"}, controls.map(({label, control}) => field(label, control)),
        field("Cache reuse confirmed", reuse, true))),
    read: () => ({
      ...Object.fromEntries(controls.map(({key, control}) => [key, control.value === "" ? null : control.valueAsNumber])),
      cache_reuse_confirmed: reuse.checked,
    }),
  };
}

function openWorkload() {
  const usage = usageEditor(view.workload);
  const zero = view.comparison_mode === "relative" ?
    el("p", {class: "notice"}, "When the reference costs $0, another $0 estimate is 1× and positive estimates are ∞×.") : null;
  showDialog("Comparison workload", [el("form", {onsubmit: event => {
    event.preventDefault();
    view = {...view, workload: usage.read()};
    persistView();
    closeDialog();
    refreshDraft();
  }}, usage.node, zero, el("div", {class: "form-actions"},
    el("button", {type: "submit", class: "primary"}, "Apply workload")))]);
}

const ASSIGNMENT_PRESETS = {
  lookup: {label: "Lookup", dimensions: ["mechanical", "direct", "explicit", "low"]},
  fix: {label: "Ordinary fix", dimensions: ["conventional", "bounded", "known", "ordinary"]},
  race: {label: "Race diagnosis", dimensions: ["conventional", "complex", "ambiguous", "ordinary"]},
  review: {label: "Consequential review", dimensions: ["conventional", "bounded", "known", "high"]},
};

export function routeRestrictionText(restrictions) {
  const {
    retired_for_most_users_on: date,
    retirement_exception_plans: exceptions,
    additional_retirement_cutoffs: additional = [],
    ...other
  } = restrictions;
  const lines = Object.entries(other).map(([key, value]) =>
    `${labelFor(key)}: ${Array.isArray(value) ? value.join(", ") : typeof value === "boolean" ? value ? "Yes" : "No" : value}`);
  const formatCutoff = (cutoff, plans) =>
    `${labelFor("retired_for_most_users_on")}: ${cutoff}${plans?.length ? ` (except ${plans.join(", ")})` : ""}`;
  if (date) lines.push(formatCutoff(date, exceptions));
  else if (exceptions?.length) lines.push(`${labelFor("retirement_exception_plans")}: ${exceptions.join(", ")}`);
  for (const rule of additional) {
    lines.push(formatCutoff(rule.retired_for_most_users_on, rule.retirement_exception_plans));
  }
  return lines;
}

function simulatorResult(data, task) {
  const {decision} = data;
  if (!decision) return [el("p", {}, "Correct the draft validation errors to simulate this assignment."), issueList(data.issues)];
  const {classification} = decision;
  const entries = decision.route_available ? [decision, ...decision.fallbacks] : [];
  const policy = id => POLICIES[data.policies?.[id]];
  const presentation = entries.map(entry => {
    const model = draft.models[entry.model];
    return el("li", {}, el("strong", {}, model?.display_name ?? entry.model),
      ` · ${entry.category} · ${EFFORTS[entry.reasoning_effort ?? "host_default"]} · ${entry.estimated_cost_usd == null ? "Unknown price" : money(entry.estimated_cost_usd)}`,
      policy(entry.model) && data.policies[entry.model] !== "automatic" ? el("small", {}, policy(entry.model)) : null,
      routeRestrictionText(entry.catalog_restrictions).map(text => el("small", {}, text)),
      (entry.unknowns ?? []).map(unknown => el("small", {}, unknown)));
  });
  const skipped = data.rejections.map(item => el("li", {},
    item.model ? `${draft.models[item.model]?.display_name ?? item.model}${item.category ? ` · ${item.category}` : ""} · ` : "",
    item.codes.map(code => code === "policy_excluded" ? policy(item.model) ?? labelFor(code) : labelFor(code)).join(", "),
    item.efforts?.length ? ` · evaluated efforts: ${item.efforts.join(", ")}` : "",
    item.model && item.codes.includes("policy_excluded") && policy(item.model) === POLICIES.explicit_only ?
      exactModelButton(item.model) : null));
  return [
    el("h3", {}, `Demand · ${classification.base_category}`),
    el("p", {}, classification.reason),
    el("p", {}, `Selected category: ${task.selected_category ?? "Automatic"} · Routing minimum: ${decision.effective_minimum}`),
    el("h3", {}, decision.route_available ? "Primary and ordered fallbacks" : "Route blocked"),
    el("p", {}, decision.reason),
    !decision.route_available && task.selected_category === "Premium" && task.premium_authorized ?
      el("p", {class: "notice"}, "Explicit-only models also require an exact model ID. Choose one above to test that request.") : null,
    presentation.length ? el("ol", {}, presentation) : null,
    skipped.length ? el("div", {}, el("h3", {}, "Skipped or blocked"), el("ul", {}, skipped)) : null,
    el("p", {class: "notice"}, `Prices use ${data.date}. Estimated USD per attempt uses the token workload. Actual completion cost depends on measured usage and attempts.`),
  ];
}

function exactModelButton(id, label = "Try exact ID") {
  return button(label, () => {
    const control = $("#dialog [name=exact_model]");
    control.value = id;
    control.dispatchEvent(new Event("input", {bubbles: true}));
    control.focus();
  });
}

let savedSimulation;
function openSimulator() {
  if (applyPending("simulate")) return;
  const preset = select("Assignment preset", {custom: "Custom", ...Object.fromEntries(Object.entries(ASSIGNMENT_PRESETS)
    .map(([key, value]) => [key, value.label]))}, "fix");
  preset.options[0].disabled = true;
  const dimensions = Object.entries(rubric.dimensions).map(([key, choices]) => ({
    key, control: select(rubric.labels[key], Object.fromEntries(choices.map(choice => [choice, labelFor(choice)])), choices[1]),
  }));
  const categoryOptions = Object.fromEntries(rubric.categories.map(category => [category, category]));
  const category = select("Selected category", {"": "Automatic", ...categoryOptions}, "");
  const exactCategory = el("input", {type: "checkbox", disabled: true});
  const premium = el("input", {type: "checkbox", disabled: true});
  category.addEventListener("change", () => {
    exactCategory.disabled = !category.value;
    premium.disabled = category.value !== "Premium";
    if (premium.disabled) premium.checked = false;
    if (exactCategory.disabled) exactCategory.checked = false;
  });
  const model = input("exact_model", "");
  const modelIds = modelOptions(Object.entries(draft.models));
  model.setAttribute("list", modelIds.id);
  const effortOptions = Object.fromEntries(Object.entries(EFFORTS).filter(([key]) => key !== "host_default"));
  const effort = select("Requested effort", {"": "Configured effort", ...effortOptions}, "");
  const yesNo = label => select(label, {"": "Unknown", yes: "Yes", no: "No"}, "");
  const plan = input("plan", "");
  const surface = input("surface", "");
  const eligibility = Object.values(draft.models).flatMap(record =>
    [record.eligibility, ...Object.values(record.effort_eligibility)]);
  const choicesFor = key => eligibility.flatMap(rule =>
    Array.isArray(rule?.[key]) ? rule[key].filter(value => typeof value === "string") : []);
  const planOptions = suggestions(plan, choicesFor("plan_any_of"));
  const surfaceOptions = suggestions(surface, choicesFor("surface_any_of"));
  const admin = yesNo("Admin enabled");
  const retention = yesNo("Special retention confirmed");
  const failure = select("Previous failure", {"": "No failure", ...Object.fromEntries(failureOptions.map(key => [key, labelFor(key)]))}, "");
  const previous = select("Previous category", {"": "Unspecified", ...categoryOptions}, "");
  const failedModel = input("failed_model", "");
  failedModel.setAttribute("list", modelIds.id);
  const failedEffort = select("Failed effort", {"": "Host default or unknown", ...effortOptions}, "");
  failure.addEventListener("change", () => {
    failedModel.required = ["model_unavailable", "unsupported_effort"].includes(failure.value);
    failedModel.placeholder = failedModel.required ? "Required for this failure" : "Optional";
    if (failure.value) failure.closest("details").open = true;
  });
  const overrides = {...savedSimulation?.overrides};
  const usage = usageEditor({...view.workload, ...overrides});
  const resetUsage = button("Use board workload", () => {
    for (const key of Object.keys(overrides)) delete overrides[key];
    const fresh = usageEditor(view.workload).read();
    for (const input of usage.node.querySelectorAll("input")) {
      if (input.type === "checkbox") input.checked = fresh[input.name];
      else input.value = fresh[input.name] ?? "";
    }
    usage.node.dispatchEvent(new Event("input", {bubbles: true}));
    usage.node.querySelector("input").focus();
  });
  const usageSummary = el("summary");
  function describeUsage() {
    resetUsage.disabled = !Object.keys(overrides).length;
    usageSummary.textContent = `Token workload · ${workloadSummary(usage.read())} · ${resetUsage.disabled ? "Board" : "Custom"}`;
  }
  describeUsage();
  const result = el("section", {class: "route-result", role: "status", tabindex: "-1", "aria-label": "Simulation result"});
  const jump = button("View result", () => {
    if (!form.reportValidity()) return;
    result.focus();
    result.scrollIntoView({block: "start"});
  });
  let controller;
  let timer;
  const form = el("form", {class: "simulator-form", oninput: () => {
    controller?.abort();
    clearTimeout(timer);
    jump.textContent = "View result";
    result.textContent = "Updating simulation…";
    timer = setTimeout(() => {
      if (!form.isConnected || !$("#dialog").open) return;
      if (form.matches(":valid")) form.requestSubmit();
      else result.textContent = failedModel.validity.valueMissing ? "Enter the failed model ID." : "Check the highlighted fields.";
    }, 250);
  }, onsubmit: async event => {
    event.preventDefault();
    controller?.abort();
    clearTimeout(timer);
    controller = new AbortController();
    const active = controller;
    const catalog = draft;
    const task = {dimensions: Object.fromEntries(dimensions.map(({key, control}) => [key, control.value]))};
    if (category.value) {
      task.selected_category = category.value;
      task.exact_category = exactCategory.checked;
      if (category.value === "Premium") task.premium_authorized = premium.checked;
    }
    if (failure.value) {
      task.failure = {[failure.value]: true};
      if (previous.value) task.previous_category = previous.value;
      if (failedModel.value.trim()) task.failed_model = resolveModel(failedModel.value);
      if (failedEffort.value) task.failed_effort = failedEffort.value;
    }
    const constraints = {};
    const exact = model.value.trim();
    if (exact) {
      const match = resolveModel(exact);
      if (match !== exact) {
        result.replaceChildren(el("p", {}, "Choose the exact model ID to simulate this pin."),
          exactModelButton(match, `Use ${match}`));
        return;
      }
      constraints.models = [exact];
      constraints.model_source = "exact";
    }
    if (effort.value) constraints.efforts = [effort.value];
    if (plan.value.trim()) constraints.plan = plan.value.trim();
    if (surface.value.trim()) constraints.surface = surface.value.trim();
    if (admin.value) constraints.admin_enabled = admin.value === "yes";
    if (retention.value) constraints.special_retention_confirmed = retention.value === "yes";
    result.textContent = "Checking the draft…";
    try {
      const {data} = await api("preview", {draft: catalog, request: {task, constraints, usage: usage.read()}}, active.signal);
      if (!active.signal.aborted && form.isConnected && catalog === draft && $("#dialog").open) {
        result.replaceChildren(...simulatorResult(data, task).filter(Boolean));
        jump.textContent = data.decision?.model ? `View result · ${data.decision.model}` : "View result · Blocked";
      }
    } catch (error) {
      if (error.name !== "AbortError") result.textContent = error.message;
    }
  }}, el("div", {class: "form-grid"},
    field("Assignment preset", preset, true),
    dimensions.map(({key, control}) => field(rubric.labels[key], control)),
    field("Selected category", category), field("Requested effort", effort),
    field("Exact category only", exactCategory), field("User authorized Premium", premium),
    field("Exact model ID", model, true), modelIds),
  el("details", {}, el("summary", {}, "Host eligibility and previous failure"),
    el("div", {class: "form-grid"}, field("Copilot plan", plan), planOptions, field("Surface", surface), surfaceOptions,
      field("Admin enabled", admin), field("Special retention confirmed", retention),
      field("Previous failure", failure), field("Previous category", previous),
      field("Failed model ID", failedModel), field("Failed effort", failedEffort))),
  el("details", {}, usageSummary, usage.node, resetUsage),
  result, el("div", {class: "form-actions"}, button("Reset", () => { savedSimulation = undefined; openSimulator(); }), jump));
  form.addEventListener("invalid", revealInvalidField, true);
  for (const {control} of dimensions) control.addEventListener("change", () => {
    preset.value = Object.entries(ASSIGNMENT_PRESETS).find(([, option]) =>
      dimensions.every(({control}, i) => control.value === option.dimensions[i]))?.[0] ?? "custom";
  });
  preset.addEventListener("change", () => {
    dimensions.forEach(({control}, index) => { control.value = ASSIGNMENT_PRESETS[preset.value].dimensions[index]; });
  });
  const controls = [preset, ...dimensions.map(item => item.control), category, effort, exactCategory, premium, model,
    plan, surface, admin, retention, failure, previous, failedModel, failedEffort];
  if (savedSimulation) {
    controls.forEach((control, index) => {
      control[control.type === "checkbox" ? "checked" : "value"] = savedSimulation.values[index];
    });
    category.dispatchEvent(new Event("change"));
    failure.dispatchEvent(new Event("change"));
  }
  function remember({target}) {
    if (target.name && usage.node.contains(target)) overrides[target.name] = usage.read()[target.name];
    describeUsage();
    savedSimulation = {
      values: controls.map(control => control.type === "checkbox" ? control.checked : control.value),
      overrides,
    };
  }
  form.addEventListener("input", remember);
  form.addEventListener("change", remember);
  showDialog("Simulate route", [form]);
  preset.focus();
  if (form.matches(":valid")) form.requestSubmit();
  else form.reportValidity();
}

function startBrowser() {
  priceTooltip = el("div", {class: "price-tooltip", id: "price-tooltip", role: "tooltip", hidden: ""});
  document.body.append(priceTooltip);
  narrowInspector = matchMedia("(max-width: 1000px)");
  narrowInspector.addEventListener("change", syncInspectorModal);

  window.addEventListener("pagehide", () => {
    clearInterval(discoveryPoll);
    clearTimeout(discoveryTimer);
    discoveryCompare?.abort();
  });

  $("#simulate").addEventListener("click", openSimulator);
  $("#workload").addEventListener("click", openWorkload);
  document.querySelectorAll("[data-mode]").forEach(button => button.addEventListener("click", () => {
    view = {...view, comparison_mode: button.dataset.mode};
    renderPreferences();
    renderBoard();
    persistView();
  }));
  window.addEventListener("resize", positionPriceDetail);
  window.addEventListener("scroll", positionPriceDetail, {capture: true, passive: true});

  $("#search").addEventListener("input", () => renderBoard());
  $("#clear-active").addEventListener("click", () => { $("#filters button").click(); $("#filter").focus(); });
  $("#filter").addEventListener("click", () => {
    const area = $("#filters");
    area.hidden = !area.hidden;
    $("#filter").setAttribute("aria-expanded", String(!area.hidden));
    if (!area.hidden) renderFilters();
    renderBoard();
  });
  $("#theme").addEventListener("click", () => {
    const themes = matchMedia("(prefers-color-scheme: dark)").matches ?
      ["system", "light", "dark"] : ["system", "dark", "light"];
    view = {...view, theme: themes[(themes.indexOf(view.theme) + 1) % themes.length]};
    renderPreferences();
    if (token) persistView();
  });
  $("#undo").addEventListener("click", () => travel(before, after, "Undid"));
  $("#redo").addEventListener("click", () => travel(after, before, "Redid"));
  $("#updates").addEventListener("click", showUpdates);
  $("#add").addEventListener("click", () => openInspector());
  $("#review").addEventListener("click", reviewDraft);
  $("#validation-summary").addEventListener("click", () => $("#issues").click());
  $("#issues").addEventListener("click", () => showDialog("Catalog validation",
    preview?.issues?.length ? [issueList(preview.issues)] : [el("p", {}, preview?.failed ? "Validation failed. Retry to check the draft." :
      preview ? "No validation issues. New memberships inherit their category effort. Unassigned models are never selected automatically." :
        "Checking the catalog…"), preview?.failed ? button("Retry validation", () => {
          closeDialog();
          lastPreview = requestPreview();
        }) : el("span")]));
  $("#retired").addEventListener("click", () => showRetired());
  $("#discard").addEventListener("click", () => confirmAction("Discard draft?", pendingInspector() ? "Discard unapplied edits too and return to the saved catalog." : "Return to the last saved catalog.", "Discard draft", () => {
    closeInspector(false);
    draft = base;
    clearDraftHistory();
    refreshDraft();
    announce("Draft discarded.");
    $("#search").focus();
  }));
  $("#dialog").addEventListener("cancel", event => {
    event.preventDefault();
    if (!saving) closeDialog();
  });
  window.addEventListener("beforeunload", event => {
    if (!dirty() && !pendingInspector()) return;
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
      if (tooltipTrigger && !event.target.closest("#inspector")) hidePriceDetail();
      else if (drag) cancelDrag();
      else if (!$("#dialog").open && !inspector.hidden) {
        event.preventDefault();
        dismissInspector();
      }
    }
    if ($("#dialog").open || event.target.closest("input, textarea, [contenteditable]") ||
        event.target.matches("select:not(.lane-head select)")) return;
    if (event.key === "/" && !$("#toolbar").hidden && $("#inspector").hidden) {
      event.preventDefault();
      $("#search").focus();
    }
    const redoKey = (event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "y";
    if (!readOnly && (redoKey || ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "z"))) {
      event.preventDefault();
      if (redoKey || event.shiftKey) travel(after, before, "Redid");
      else travel(before, after, "Undid");
    }
  });

  for (const [selector, name] of Object.entries({
    "#lock-key": "lock", "#theme": "theme", "#updates span": "updates", "#undo": "undo", "#redo": "redo",
    "#review span": "check", "#filter span": "filter", "#add span": "add", "#simulate span": "play",
  })) $(selector).replaceChildren(icon(name));

  init();
}

if (typeof document !== "undefined") startBrowser();

// OutageWatch web page. Plain JavaScript, no build step.
// All user text is inserted with textContent, never innerHTML, so a note cannot inject HTML.
"use strict";

const API = "/api";
const REFRESH_MS = 30_000;
const CONFIRM_THRESHOLD = 3;
const RESTORE_THRESHOLD = 3;
const LABEL = { power: "Power", water: "Water" };

const $ = (id) => document.getElementById(id);
const SVG_NS = "http://www.w3.org/2000/svg";
const phone = window.matchMedia("(max-width: 859px)");

const state = {
  utility: "",
  timer: null,
  areas: [],
  incidents: [], // everything open, confirmed and pending; the board filters it
  loaded: false,
  voted: new Set(load("ow-voted", [])),
  openNotes: new Set(), // keep "notes" folds open across the 30 s refresh
  showQuiet: false, // the folded list of areas with no outages
};

function load(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? fallback;
  } catch {
    return fallback;
  }
}

function save(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* private mode: the page still works, the limit falls back to the IP */
  }
}

// A random id per browser, so the per-device limit works without accounts.
function deviceId() {
  let id = load("ow-device", null);
  if (!id) {
    id = crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2);
    save("ow-device", id);
  }
  return id;
}

async function call(path, options = {}) {
  const response = await fetch(API + path, {
    ...options,
    headers: { "Content-Type": "application/json", "X-Device-Id": deviceId(), ...options.headers },
  });
  let body = null;
  try {
    body = await response.json();
  } catch {
    /* empty or non-JSON body */
  }
  return { ok: response.ok, status: response.status, body, headers: response.headers };
}

// One of the icon shapes defined at the top of index.html.
function icon(name) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");
  const use = document.createElementNS(SVG_NS, "use");
  use.setAttribute("href", `#i-${name}`);
  svg.append(use);
  return svg;
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function formatDuration(minutes) {
  if (minutes < 1) return "less than a minute";
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  if (h === 0) return `${m} min`;
  return m === 0 ? `${h} h` : `${h} h ${m} min`;
}

function shortDuration(minutes) {
  if (minutes < 60) return `${Math.max(minutes, 1)} min`;
  return `${Math.floor(minutes / 60)} h`;
}

function formatTime(iso) {
  return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

// ---- area overview ----------------------------------------------------------------------
// For each area and utility: the open incident, preferring a confirmed one over a pending one.
function areaStatus() {
  const map = new Map();
  for (const incident of state.incidents) {
    const key = `${incident.area}|${incident.utility}`;
    const current = map.get(key);
    if (!current || (current.status === "pending" && incident.status === "confirmed")) {
      map.set(key, incident);
    }
  }
  return map;
}

function renderOverview() {
  const list = $("area-list");
  const status = areaStatus();
  let outAreas = 0;
  let pendingAreas = 0;

  const rows = state.areas.map((area, index) => {
    const row = el("li", "row");
    const pills = el("span", "row-pills");
    const open = [];
    let rank = 2; // 0 = confirmed outage, 1 = only unconfirmed reports, 2 = normal
    for (const utility of ["power", "water"]) {
      const incident = status.get(`${area}|${utility}`);
      const pill = el("span", `pill ${utility}`);
      pill.append(el("span", "sr-only", `${LABEL[utility]} `), icon(utility));
      if (incident?.status === "confirmed") {
        rank = 0;
        pill.classList.add("out");
        pill.append(el("span", "", `Out ${shortDuration(incident.duration_minutes)}`));
      } else if (incident) {
        rank = Math.min(rank, 1);
        pill.classList.add("pending");
        pill.append(el("span", "", "Reported"));
      } else {
        // Normal is the quiet case: just a grey icon, with the word kept for screen readers.
        pill.classList.add("ok");
        pill.append(el("span", "sr-only", "on"));
      }
      if (incident) open.push(incident);
      pill.title = `${LABEL[utility]}: ${incident ? pill.lastChild.textContent : "on"}`;
      pills.append(pill);
    }

    let sub = "No active outages";
    if (open.length) {
      const reports = open.reduce((n, i) => n + i.report_count, 0);
      const latest = open.map((i) => i.last_report_at).sort().at(-1);
      sub = rank === 0
        ? `${plural(reports, "report")}, latest ${formatTime(latest)}`
        : `${plural(reports, "report")}, not confirmed yet`;
    }
    if (rank === 0) outAreas += 1;
    else if (rank === 1) pendingAreas += 1;

    row.classList.toggle("has-out", rank === 0);
    row.classList.toggle("has-pending", rank === 1);
    const text = el("span", "row-text");
    text.append(el("span", "row-name", area), el("span", "row-sub", sub));
    row.append(text, pills);
    return { row, rank, index };
  });

  // Areas with outages first, in the configured order. Areas with nothing going on fold into
  // one line, so on a phone the board is not pushed a whole screen down.
  rows.sort((x, y) => x.rank - y.rank || x.index - y.index);
  const busy = rows.filter((r) => r.rank < 2).map((r) => r.row);
  const quiet = rows.filter((r) => r.rank === 2).map((r) => r.row);
  const items = [...busy];
  if (quiet.length) {
    const more = el("li", "row-more");
    const fold = document.createElement("details");
    fold.open = state.showQuiet;
    fold.addEventListener("toggle", () => { state.showQuiet = fold.open; });
    const summary = document.createElement("summary");
    const label = busy.length
      ? `${plural(quiet.length, "more area")} with no outages`
      : `All ${quiet.length} areas: no outages`;
    summary.append(el("span", "", label), icon("chevron"));
    const inner = el("ul", "quiet-list");
    inner.append(...quiet);
    fold.append(summary, inner);
    more.append(fold);
    items.push(more);
  }
  list.replaceChildren(...items);
  list.setAttribute("aria-busy", "false");

  const total = state.areas.length;
  let text = outAreas
    ? `Outages in ${outAreas} of ${total} areas`
    : `No confirmed outages in any of the ${total} areas`;
  if (pendingAreas) text += `, ${pendingAreas} more with unconfirmed reports`;
  $("overview-summary").textContent = `${text}.`;
  $("overview-summary").dataset.kind = outAreas ? "out" : "clear";
}

// ---- live board and "It's back" ----------------------------------------------------------
function renderIncident(incident) {
  const node = $("incident-template").content.firstElementChild.cloneNode(true);
  node.classList.add(incident.utility, incident.status);
  const pending = incident.status === "pending";

  node.querySelector(".area").textContent = incident.area;
  const badge = node.querySelector(".badge");
  badge.replaceChildren(icon(incident.utility), LABEL[incident.utility] ?? incident.utility);
  if (pending) badge.append(el("span", "badge-state", "Unconfirmed"));

  node.querySelector(".duration").textContent =
    `Out for ${formatDuration(incident.duration_minutes)}, since ${formatTime(incident.started_at)}`;
  const reports = plural(incident.report_count, "report");
  node.querySelector(".sub").textContent = pending
    ? `${reports} so far, needs ${CONFIRM_THRESHOLD} to confirm`
    : `${reports}, latest at ${formatTime(incident.last_report_at)}`;

  const notes = node.querySelector(".notes");
  if (incident.notes.length) {
    notes.querySelector(".notes-label").textContent =
      incident.notes.length === 1 ? "1 note from a neighbour" : `${incident.notes.length} notes from neighbours`;
    const list = notes.querySelector("ul");
    for (const note of incident.notes) list.append(el("li", "", `“${note}”`));
    notes.open = state.openNotes.has(incident.id);
    notes.addEventListener("toggle", () => {
      if (notes.open) state.openNotes.add(incident.id);
      else state.openNotes.delete(incident.id);
    });
  } else {
    notes.remove();
  }

  const button = node.querySelector(".back");
  const count = node.querySelector(".back-count");
  const voted = state.voted.has(incident.id);
  button.disabled = voted;
  button.replaceChildren(icon("check"), voted ? "You said it's back" : "It's back");
  count.textContent = incident.restored_count
    ? `${incident.restored_count} of ${RESTORE_THRESHOLD} say it's back`
    : "";
  button.addEventListener("click", () => markRestored(incident.id, button, count));
  return node;
}

async function markRestored(id, button, count) {
  button.disabled = true;
  const { ok, status, body } = await call(`/incidents/${id}/restored`, { method: "POST" });
  if (ok || status === 409) {
    state.voted.add(id);
    save("ow-voted", [...state.voted].slice(-50));
    button.replaceChildren(icon("check"), "You said it's back");
    if (body?.restored_count) {
      count.textContent = `${body.restored_count} of ${RESTORE_THRESHOLD} say it's back`;
    }
    if (body?.status === "closed" || status === 409) setTimeout(refreshBoard, 800);
  } else if (status === 429) {
    button.disabled = false;
    count.textContent = "Too many actions from this device. Try later.";
  } else {
    button.disabled = false;
  }
}

function renderBoard() {
  const showPending = $("show-pending").checked;
  const shown = state.incidents.filter(
    (i) => (!state.utility || i.utility === state.utility) && (showPending || i.status !== "pending"),
  );
  const list = $("incidents");
  list.replaceChildren(...shown.map(renderIncident));
  list.setAttribute("aria-busy", "false");

  const empty = $("empty");
  empty.hidden = shown.length > 0;
  if (!shown.length) {
    const what = state.utility ? `${state.utility} outages` : "outages";
    empty.querySelector("h3").textContent = `No ${what} reported right now`;
  }
}

async function refreshBoard() {
  const status = $("board-status");
  try {
    // One request feeds both the overview and the board; filters are applied in the page.
    const { ok, body } = await call("/incidents?include_pending=true");
    if (!ok) throw new Error("bad status");
    state.incidents = body.incidents;
    state.loaded = true;
    if (state.areas.length) renderOverview();
    renderBoard();
    status.textContent = `Updated ${formatTime(body.generated_at)}`;
    status.dataset.kind = "";
  } catch {
    status.textContent = state.loaded
      ? "Could not refresh. Showing the last list we had; retrying in 30 s."
      : "Could not load outages. Retrying in 30 s.";
    status.dataset.kind = "error";
  }
}

function startTimer() {
  clearInterval(state.timer);
  state.timer = setInterval(refreshBoard, REFRESH_MS);
}

function setFilter(button) {
  state.utility = button.dataset.utility;
  for (const b of document.querySelectorAll(".filter")) {
    b.setAttribute("aria-pressed", String(b === button));
  }
  if (state.loaded) renderBoard();
}

// ---- report form ---------------------------------------------------------------------------
async function loadAreas() {
  const chips = $("area-chips");
  const { ok, body } = await call("/areas").catch(() => ({ ok: false }));
  if (!ok) {
    chips.replaceChildren(el("p", "chips-error", "Could not load areas. Refresh the page."));
    $("overview-summary").textContent = "Could not load the list of areas.";
    return;
  }
  state.areas = body.areas;
  const saved = load("ow-area", "");
  chips.replaceChildren(
    ...state.areas.map((area) => {
      const label = el("label", "chip");
      const input = document.createElement("input");
      input.type = "radio";
      input.name = "area";
      input.value = area;
      input.checked = area === saved;
      label.append(input, el("span", "", area));
      return label;
    }),
  );
  if (state.loaded) renderOverview();
}

function showMessage(text, kind) {
  const message = $("report-message");
  message.textContent = text;
  message.dataset.kind = kind;
}

// Uses the board as it was before this report arrived: the refresh comes a moment later.
function showSent(area, utility) {
  const match = (i) => i.area === area && i.utility === utility;
  const confirmed = state.incidents.some((i) => match(i) && i.status === "confirmed");
  const pending = state.incidents.find((i) => match(i) && i.status === "pending");
  $("sent-title").textContent = `${LABEL[utility]} out in ${area}: sent`;

  const progress = $("sent-progress");
  if (confirmed) {
    $("sent-text").textContent = "This outage is already on the board. Your report keeps it up to date.";
    progress.hidden = true;
  } else {
    const count = Math.min((pending?.report_count ?? 0) + 1, CONFIRM_THRESHOLD);
    $("sent-text").textContent = count >= CONFIRM_THRESHOLD
      ? `That makes ${CONFIRM_THRESHOLD} reports, so it goes on the board in a moment.`
      : `It goes on the board once ${CONFIRM_THRESHOLD} people in ${area} report it within 2 hours. ` +
        "Ask a neighbour to report too.";
    const segments = progress.querySelectorAll(".segments span");
    segments.forEach((seg, i) => seg.classList.toggle("filled", i < count));
    $("sent-progress-label").textContent = `${count} of ${CONFIRM_THRESHOLD} reports`;
    progress.hidden = false;
  }
  $("report-form").hidden = true;
  $("sent").hidden = false;
  $("sent").focus();
}

function resetForm() {
  $("sent").hidden = true;
  $("report-form").hidden = false;
  showMessage("", "");
  const first = document.querySelector('#report-form input[name="utility"]:checked');
  first?.focus();
}

async function submitReport(event) {
  event.preventDefault();
  const form = event.target;
  const chosen = form.querySelector('input[name="area"]:checked');
  if (!chosen) {
    showMessage("Choose your area first.", "error");
    form.querySelector('input[name="area"]')?.focus();
    return;
  }
  const area = chosen.value;
  const utility = form.querySelector('input[name="utility"]:checked').value;
  const payload = { area, utility, note: form.note.value.trim() || null };

  const submit = $("submit");
  submit.disabled = true;
  submit.textContent = "Sending…";
  try {
    const { ok, status, body, headers } = await call("/reports", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    if (ok) {
      save("ow-area", area);
      form.note.value = "";
      updateCounter();
      showMessage("", "");
      showSent(area, utility);
      setTimeout(refreshBoard, 2500); // the worker groups reports a moment later
    } else if (status === 429) {
      const minutes = Math.ceil(Number(headers.get("Retry-After") || 3600) / 60);
      showMessage(`You have sent 5 reports this hour. Try again in about ${minutes} min.`, "error");
    } else {
      showMessage(body?.detail?.toString() || "Something went wrong. Please try again.", "error");
    }
  } catch {
    showMessage("No connection. Check your data and try again.", "error");
  } finally {
    submit.disabled = false;
    submit.textContent = "Send report";
  }
}

function updateCounter() {
  $("note-count").textContent = `${$("note").value.length} / 140`;
}

// ---- phone: the form as a sheet --------------------------------------------------------------
// On a phone the form sits off screen until the button at the bottom opens it. While it is
// open the rest of the page is inert, so keyboard and screen-reader focus stays in the sheet.
function behind() {
  return [document.querySelector(".site-header"), document.querySelector(".overview"),
    document.querySelector(".board"), document.querySelector(".site-footer"), $("open-report")];
}

function setSheet(open) {
  const report = $("report");
  const onPhone = phone.matches;
  report.classList.toggle("open", onPhone && open);
  document.body.classList.toggle("sheet-open", onPhone && open);
  $("sheet-backdrop").hidden = !(onPhone && open);
  $("open-report").setAttribute("aria-expanded", String(onPhone && open));
  report.inert = onPhone && !open;
  if (onPhone) {
    report.setAttribute("role", "dialog");
    report.setAttribute("aria-modal", "true");
  } else {
    report.removeAttribute("role");
    report.removeAttribute("aria-modal");
  }
  for (const node of behind()) node.inert = onPhone && open;
}

function openSheet() {
  setSheet(true);
  const target = $("sent").hidden
    ? document.querySelector('#report-form input[name="utility"]:checked')
    : $("sent");
  target?.focus();
}

function closeSheet() {
  if (!$("report").classList.contains("open")) return;
  setSheet(false);
  if (!$("sent").hidden) resetForm();
  $("open-report").focus();
}

document.addEventListener("DOMContentLoaded", () => {
  $("report-form").addEventListener("submit", submitReport);
  $("note").addEventListener("input", updateCounter);
  $("show-pending").addEventListener("change", () => state.loaded && renderBoard());
  for (const b of document.querySelectorAll(".filter")) {
    b.addEventListener("click", () => setFilter(b));
  }
  $("send-another").addEventListener("click", resetForm);
  $("sent-done").addEventListener("click", closeSheet);
  $("open-report").addEventListener("click", openSheet);
  $("sheet-close").addEventListener("click", closeSheet);
  $("sheet-backdrop").addEventListener("click", closeSheet);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeSheet();
  });
  phone.addEventListener("change", () => setSheet(false));
  setSheet(false);

  // Stop polling while the tab is hidden; refresh at once when it comes back.
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      clearInterval(state.timer);
    } else {
      refreshBoard();
      startTimer();
    }
  });
  loadAreas();
  refreshBoard();
  startTimer();
});

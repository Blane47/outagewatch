// OutageWatch web page. Plain JavaScript, no build step.
// All user text is inserted with textContent, never innerHTML, so a note cannot inject HTML.
"use strict";

const API = "/api";
const REFRESH_MS = 30_000;
const RESTORE_THRESHOLD = 3;

const $ = (id) => document.getElementById(id);
const state = { utility: "", timer: null, voted: new Set(load("ow-voted", [])) };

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

function formatDuration(minutes) {
  if (minutes < 1) return "Out for less than a minute";
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  if (h === 0) return `Out for ${m} min`;
  return m === 0 ? `Out for ${h} h` : `Out for ${h} h ${m} min`;
}

function formatTime(iso) {
  return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

// ---- report form (F1) -----------------------------------------------------------------
async function loadAreas() {
  const select = $("area");
  const { ok, body } = await call("/areas");
  if (!ok) {
    select.innerHTML = "";
    select.append(new Option("Could not load areas, refresh the page", ""));
    return;
  }
  select.innerHTML = "";
  select.append(new Option("Choose your area", ""));
  for (const area of body.areas) select.append(new Option(area, area));
  select.value = load("ow-area", "");
}

function showMessage(text, kind) {
  const el = $("report-message");
  el.textContent = text;
  el.dataset.kind = kind;
}

async function submitReport(event) {
  event.preventDefault();
  const form = event.target;
  const area = form.area.value;
  if (!area) {
    showMessage("Please choose your area.", "error");
    form.area.focus();
    return;
  }
  const payload = {
    area,
    utility: form.utility.value,
    note: form.note.value.trim() || null,
  };
  $("submit").disabled = true;
  try {
    const { ok, status, body, headers } = await call("/reports", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    if (ok) {
      save("ow-area", area);
      form.note.value = "";
      updateCounter();
      showMessage("Thanks, your report is in. It shows on the board once 3 people report it.", "ok");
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
    $("submit").disabled = false;
  }
}

function updateCounter() {
  $("note-count").textContent = `${$("note").value.length} / 140`;
}

// ---- live board (F3) and "It's back" (F4) ---------------------------------------------
function renderIncident(incident) {
  const node = $("incident-template").content.firstElementChild.cloneNode(true);
  node.classList.add(incident.utility, incident.status);
  node.querySelector(".badge").textContent = incident.utility === "power" ? "⚡ Power" : "💧 Water";
  node.querySelector(".area").textContent = incident.area;
  node.querySelector(".state").textContent = incident.status === "pending" ? "Unconfirmed" : "";
  node.querySelector(".duration").textContent = formatDuration(incident.duration_minutes);
  const reports = `${incident.report_count} report${incident.report_count === 1 ? "" : "s"}`;
  node.querySelector(".meta").textContent =
    `Since ${formatTime(incident.started_at)} · ${reports} · last at ${formatTime(incident.last_report_at)}`;

  const notes = node.querySelector(".notes");
  for (const note of incident.notes) {
    const li = document.createElement("li");
    li.textContent = `“${note}”`;
    notes.append(li);
  }

  const button = node.querySelector(".back");
  const count = node.querySelector(".back-count");
  const voted = state.voted.has(incident.id);
  button.disabled = voted;
  button.textContent = voted ? "You said it's back" : "It's back";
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
    button.textContent = "You said it's back";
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

async function refreshBoard() {
  const params = new URLSearchParams();
  if (state.utility) params.set("utility", state.utility);
  if ($("show-pending").checked) params.set("include_pending", "true");
  const list = $("incidents");
  const status = $("board-status");
  try {
    const { ok, body } = await call(`/incidents?${params}`);
    if (!ok) throw new Error("bad status");
    list.replaceChildren(...body.incidents.map(renderIncident));
    status.textContent = body.incidents.length
      ? `Updated ${formatTime(body.generated_at)}`
      : `No outages reported right now. Updated ${formatTime(body.generated_at)}`;
    status.dataset.kind = "";
  } catch {
    status.textContent = "Could not refresh. Showing the last list we had; retrying in 30 s.";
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
  refreshBoard();
}

document.addEventListener("DOMContentLoaded", () => {
  $("report-form").addEventListener("submit", submitReport);
  $("note").addEventListener("input", updateCounter);
  $("show-pending").addEventListener("change", refreshBoard);
  for (const b of document.querySelectorAll(".filter")) {
    b.addEventListener("click", () => setFilter(b));
  }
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

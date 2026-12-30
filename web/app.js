const $ = (id) => document.getElementById(id);
const resultEl = $("result");

const state = { shown: null, running: false, history: [], pickDates: [] };

/** el("p", {class: "x"}, "text", child) — text is always set as text, never HTML. */
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== null && value !== undefined && value !== false) node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
}

async function api(path, options) {
  let response;
  try {
    response = await fetch(`api/${path}`, options);
  } catch {
    throw new Error("Can't reach the app. Check that app.py is still running.");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new Error(data?.error ?? "Something went wrong. Try again.");
  return data;
}

const announce = (text) => { $("status").textContent = text; };

/* ── Dates ─────────────────────────────────────────────── */

// Dates stay as YYYY-MM-DD text, so the viewer's time zone can't shift them.
const isoDay = (d) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

function daysBefore(day, count) {
  const d = new Date(`${day}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() - count);
  return d.toISOString().slice(0, 10);
}

function longRange(start, end) {
  const format = (day, options) =>
    new Date(`${day}T00:00:00Z`).toLocaleDateString("en-US", { timeZone: "UTC", ...options });
  const last = format(end, { month: "short", day: "numeric", year: "numeric" });
  return start === end ? last : `${format(start, { month: "short", day: "numeric" })} to ${last}`;
}

/* ── Timeframe ─────────────────────────────────────────── */

function setTimeframe(start, end) {
  $("start").value = start;
  $("end").value = end;
  markPick();
}

function markPick() {
  [...$("picks").children].forEach((button, i) => {
    const [start, end] = state.pickDates[i];
    button.setAttribute("aria-pressed", $("start").value === start && $("end").value === end);
  });
}

function buildPicks(season) {
  const later = (day) => (day < season.start ? season.start : day);
  const word = season.over ? "Final" : "Last";
  const picks = [
    [`${season.start.slice(0, 4)} season`, season.start],
    [`${word} 30 days`, later(daysBefore(season.end, 29))],
    [`${word} 14 days`, later(daysBefore(season.end, 13))],
  ];
  state.pickDates = picks.map(([, start]) => [start, season.end]);
  $("picks").replaceChildren(...picks.map(([label, start]) =>
    el("button", { type: "button", "aria-pressed": "false", onclick: () => { showError(""); setTimeframe(start, season.end); } }, label)));
}

function showError(message, inputs = []) {
  $("error").textContent = message;
  $("error").hidden = !message;
  for (const id of ["start", "end"]) $(id).toggleAttribute("aria-invalid", false);
  for (const id of inputs) $(id).setAttribute("aria-invalid", "true");
}

function checkTimeframe(start, end) {
  if (!start || !end) return ["Enter a start and an end date.", [!start && "start", !end && "end"].filter(Boolean)];
  if (start > end) return ["The start date is after the end date.", ["start", "end"]];
  if (start.slice(0, 4) !== end.slice(0, 4)) return ["Pick two dates in the same season.", ["start", "end"]];
  return null;
}

async function run(event) {
  event.preventDefault();
  if (state.running) return;
  const start = $("start").value;
  const end = $("end").value;
  const problem = checkTimeframe(start, end);
  showError(...(problem ?? [""]));
  if (problem) { $(problem[1][0]).focus(); return; }

  const before = state.shown;
  state.running = true;
  state.shown = null;
  $("run").disabled = true;
  $("run").textContent = "Running…";
  markHistory();
  showLoading(longRange(start, end), "Getting stats for 30 teams");
  announce("Running rankings");

  try {
    const result = await api("results", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ start, end }),
    });
    await loadHistory();
    // Leave the page alone if a past result was opened during the run.
    if (!state.shown) {
      showResult(result);
      history.pushState(null, "", `?result=${result.id}`);
    }
    announce(`Rankings ready for ${result.title}`);
  } catch (error) {
    showError(error.message);
    if (!state.shown) before ? showResult(before) : showEmpty();
  } finally {
    state.running = false;
    $("run").disabled = false;
    $("run").textContent = "Run rankings";
  }
}

/* ── Past results ──────────────────────────────────────── */

async function loadHistory() {
  state.history = await api("results");
  $("history-list").replaceChildren(...state.history.map((item) =>
    el("li", {},
      el("a", { href: `?result=${item.id}`, "data-id": item.id, onclick: openPast },
        item.title,
        el("small", {}, `${item.leader} first`)))));
  document.querySelector(".history").hidden = !state.history.length;
  markHistory();
}

function markHistory() {
  for (const link of $("history-list").querySelectorAll("a")) {
    if (link.dataset.id === state.shown?.id) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
}

function toggleHistory(open) {
  $("history-toggle").setAttribute("aria-expanded", open);
}

function openPast(event) {
  if (event.metaKey || event.ctrlKey || event.shiftKey) return;
  event.preventDefault();
  const id = event.currentTarget.dataset.id;
  history.pushState(null, "", `?result=${id}`);
  toggleHistory(false);
  openResult(id);
}

async function openResult(id) {
  state.opening = id;
  try {
    const result = await api(`results/${encodeURIComponent(id)}`);
    if (state.opening !== id) return;
    showError("");
    showResult(result);
    if (result.start && !state.running) setTimeframe(result.start, result.end);
  } catch (error) {
    if (state.opening !== id) return;
    showError(error.message);
    if (!state.shown && !state.running) showEmpty();
  }
}

function openFromAddress() {
  const id = new URLSearchParams(location.search).get("result") ?? state.history[0]?.id;
  if (id) return openResult(id);
  showEmpty();
}

/* ── Result ────────────────────────────────────────────── */

function showEmpty() {
  state.shown = null;
  resultEl.setAttribute("aria-busy", "false");
  resultEl.replaceChildren(el("p", {}, "No rankings yet. Pick a timeframe and run them."));
}

const cellClass = { Rank: "rank", Team: "team", SBPI: "sbpi" };

function table(columns, rows, attrs) {
  return el("table", attrs,
    el("thead", {}, el("tr", {}, ...columns.map((c) =>
      el("th", { scope: "col", class: cellClass[c.key] }, c.name, c.points ? el("span", {}, `of ${c.points}`) : null)))),
    el("tbody", {}, ...rows.map((row) => el("tr", {}, ...row.map((value, i) => {
      const key = columns[i].key;
      return el(key === "Team" ? "th" : "td", { scope: key === "Team" ? "row" : null, class: cellClass[key] }, value);
    })))));
}

const RANK_COLUMNS = ["Rank", "Team", "W-L", "SBPI"];

function rankingsTable(result) {
  // SBPI sits next to the team so it shows on a phone without scrolling.
  const order = result.columns.map((c, i) => i);
  const wl = result.columns.findIndex((c) => c.key === "W-L");
  if (wl >= 0) {
    order.splice(order.indexOf(wl), 1);
    order.splice(order.indexOf(result.columns.findIndex((c) => c.key === "SBPI")) + 1, 0, wl);
  }
  const columns = order.map((i) => result.columns[i]);
  const rows = result.rows.map((row) => order.map((i) => {
    const number = Number(row[i]);
    return RANK_COLUMNS.slice(0, 3).includes(result.columns[i].key) || Number.isNaN(number) ? row[i] : number.toFixed(1);
  }));
  return el("div", { class: "scroll", tabindex: "0", role: "region", "aria-label": "Rankings" },
    table(columns, rows, { class: "rankings" }));
}

function section(data) {
  if (data.teams) {
    return el("section", {}, el("h3", {}, data.title),
      el("ol", {}, ...data.teams.map((t) => el("li", {}, el("span", {}, t.rank), t.team, el("small", {}, t.stats)))));
  }
  return el("section", {}, el("h3", {}, data.title), el("p", {}, data.caption),
    table(data.columns.map((name) => ({ key: name, name })), data.rows, {}));
}

function showResult(result) {
  state.shown = result;
  const caution = result.notes.filter((n) => n.startsWith("Small sample") || n.startsWith("Missing teams") || n.startsWith("RISP"));
  let notes = result.notes.filter((n) => !caution.includes(n));
  // The scoring key below says which stats those are.
  if (result.current_model) notes = notes.map((n) => (n.startsWith("FanGraphs") ? "Scored without FanGraphs stats." : n));
  else notes.unshift("Scored with an earlier version of the index, so don't compare it with later results.");

  resultEl.setAttribute("aria-busy", "false");
  resultEl.replaceChildren(
    el("div", { class: "result-head" },
      el("h2", {}, result.title),
      el("button", { type: "button", onclick: copyReport }, "Copy report")),
    ...caution.map((n) => el("p", { class: "caution" }, n.replace(" — ", ": "))),
    rankingsTable(result),
    el("div", { class: "sections" }, ...result.sections.map(section)),
    notes.length ? el("div", { class: "notes" }, ...notes.map((n) => el("p", {}, n.replace(" — ", ": ")))) : "",
    result.current_model ? $("scoring").content.cloneNode(true) : "",
  );
  document.title = `${result.title} | Small Ball Power Index`;
  markHistory();
}

function showLoading(title, detail) {
  const bone = (width) => el("span", { class: "bone", style: `width:${width}` });
  const columns = ["Rank", "Team", "SBPI", "W-L", "Baserunning", "Situational", "Discipline", "Manufacturing", "Contact"];
  const points = { Baserunning: 30, Situational: 25, Discipline: 20, Manufacturing: 15, Contact: 10 };
  const rows = Array.from({ length: 30 }, (_, i) =>
    columns.map((c) => (c === "Rank" ? String(i + 1) : bone(c === "Team" ? "7.5rem" : "2.25rem"))));
  resultEl.setAttribute("aria-busy", "true");
  resultEl.replaceChildren(
    el("div", { class: "result-head" },
      el("div", {}, el("h2", {}, title), detail ? el("p", {}, detail) : null),
      el("button", { type: "button", disabled: true }, "Copy report")),
    el("div", { class: "scroll", "aria-hidden": "true" },
      table(columns.map((name) => ({ key: name, name, points: points[name] })), rows, { class: "rankings" })));
}

/* ── Copy ──────────────────────────────────────────────── */

async function copyText(text) {
  // The clipboard API only exists on https and localhost, so a phone opening
  // the app over Wi-Fi needs the older command.
  if (navigator.clipboard && window.isSecureContext) {
    try { await navigator.clipboard.writeText(text); return true; } catch { /* use the older command */ }
  }
  const box = el("textarea", { readonly: true, style: "position:fixed;top:0;opacity:0;font-size:16px" });
  box.value = text;
  document.body.append(box);
  box.select();
  box.setSelectionRange(0, text.length);
  let copied = false;
  try { copied = document.execCommand("copy"); } catch { /* reported by the caller */ }
  box.remove();
  return copied;
}

async function copyReport(event) {
  const button = event.currentTarget;
  if (await copyText(state.shown.report)) {
    button.focus();
    button.textContent = "Copied";
    announce("Report copied");
    clearTimeout(button.timer);
    button.timer = setTimeout(() => { button.textContent = "Copy report"; }, 2000);
    return;
  }
  if (resultEl.querySelector(".copy-fallback")) return;
  const box = el("textarea", { class: "copy-fallback", readonly: true, "aria-label": "Report text" });
  box.value = state.shown.report;
  button.parentElement.after(el("p", { class: "caution" }, "Your browser blocked copying. Copy the text below instead."), box);
  box.focus();
  box.select();
}

/* ── Start ─────────────────────────────────────────────── */

async function start() {
  const today = isoDay(new Date());
  setTimeframe(`${today.slice(0, 4)}-03-01`, today);
  $("start").max = $("end").max = today;
  $("run-form").addEventListener("submit", run);
  for (const id of ["start", "end"]) {
    $(id).addEventListener("input", () => { showError(""); markPick(); });
  }
  $("history-toggle").addEventListener("click", () =>
    toggleHistory($("history-toggle").getAttribute("aria-expanded") !== "true"));
  window.addEventListener("popstate", openFromAddress);

  const slow = setTimeout(() => showLoading("Loading", null), 200);
  try {
    await loadHistory();
    await openFromAddress();
  } catch (error) {
    showError(error.message);
    showEmpty();
  } finally {
    clearTimeout(slow);
  }

  const season = await api("season").catch(() => null);
  if (!season) { $("picks").hidden = true; return; }
  buildPicks(season);
  if (state.shown?.start) markPick();
  else if ($("start").value === `${today.slice(0, 4)}-03-01` && $("end").value === today) setTimeframe(season.start, season.end);
}

start();

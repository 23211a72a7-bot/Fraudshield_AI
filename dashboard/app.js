"use strict";
const $ = (s) => document.querySelector(s);
const icons = {
  grid: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  swap: "M3 7h17l-4-4 M21 17H4l4 4",
  network:
    "M9 5a3 3 0 1 0 6 0 3 3 0 1 0-6 0 M2 18a3 3 0 1 0 6 0 3 3 0 1 0-6 0 M16 18a3 3 0 1 0 6 0 3 3 0 1 0-6 0 M10 8l-4 7 M14 8l4 7 M8 18h8",
  bars: "M4 3v17h17 M9 15v-4 M14 15V5 M19 15V8",
  play: "M6 4l13 8-13 8z",
  pause: "M8 5v14M16 5v14",
  next: "M4 5l11 7-11 7z M19 5v14",
  x: "M6 6l12 12M18 6 6 18",
  menu: "M3 6h18M3 12h18M3 18h18",
  calendar:
    "M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2 M3 10h18M7 3v4M17 3v4",
  plus: "M12 5v14 M5 12h14",
  check: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M7.5 12l3 3 6-6",
  flag: "M5 21V4c5-5 9 5 15 0v10c-6 5-10-5-15 0",
  block: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M5 5l14 14",
  arrow: "M4 12h16M14 6l6 6-6 6",
  right: "M9 6l6 6-6 6",
  search: "M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0 M16 16l6 6",
  download: "M12 3v12M7 10l5 5 5-5M4 16v5h16v-5",
  CARD: "M3 5h18v14H3zM3 10h18M6 15h3",
  UPI: "M7 2h10v20H7zM11 18h2",
  ATM: "M2 5h20v14H2zM9 12a3 3 0 1 1 6 0 3 3 0 1 1-6 0M6 12h.1M18 12h.1",
  TRANSFER: "M2 9l10-6 10 6zM6 12v6M12 12v6M18 12v6M3 21h18",
};
function icon(name) {
  return `<svg class="icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><path d="${icons[name]}"/></svg>`;
}
document
  .querySelectorAll("[data-icon]")
  .forEach((el) => el.insertAdjacentHTML("afterbegin", icon(el.dataset.icon)));
const decision = { APPROVE: "Approved", FLAG: "Flagged", BLOCK: "Blocked" };
const colors = {
  APPROVE: "#10ac83",
  FLAG: "#eea228",
  BLOCK: "#ed5068",
  ALL: "#6559ef",
};
const channels = {
  UPI: "#6659ed",
  CARD: "#22b5b1",
  TRANSFER: "#f6b650",
  ATM: "#eb779b",
};
const titles = {
  overview: "Overview",
  transactions: "Transactions",
  network: "Device network",
  model: "Model results",
};
const fmt = (n) => n.toLocaleString("en-IN");
const money = (n) =>
  n.toLocaleString("en-IN", { style: "currency", currency: "INR" });
const pct = (n) => (n * 100).toFixed(1) + "%";
const esc = (v) =>
  String(v)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const day = 86400000,
  zone = 19800000;
const dateFmt = (options) =>
  new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Kolkata", ...options });
const short = dateFmt({ day: "numeric", month: "short" }),
  full = dateFmt({ day: "numeric", month: "short", year: "numeric" }),
  clock = dateFmt({ hour: "2-digit", minute: "2-digit", second: "2-digit" }),
  hour = dateFmt({ hour: "2-digit", minute: "2-digit" });
const when = (t) => short.format(t) + ", " + clock.format(t);
const badge = (a) => `<span class="badge ${a}">${decision[a]}</span>`;
const panel = $("#content"),
  drawer = $("#drawer");
let data,
  all = [],
  rows = [],
  view = "overview",
  filter = "ALL",
  channel = "ALL",
  query = "",
  page = 0,
  mode = "Volume",
  selected = null;
let running = false,
  busy = false,
  timer,
  toastTimer,
  reportRequest = 0,
  reviewOnly = false;
function unpack([
  id,
  stamp,
  customer,
  device,
  amount,
  type,
  city,
  score,
  action,
  count,
]) {
  return {
    id,
    t: Date.parse(stamp),
    customer,
    device,
    amount,
    type,
    city,
    score,
    action,
    count,
  };
}
async function api(path, body) {
  const res = await fetch(
    "/api/" + path,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-FraudShield": "demo",
          },
          body: JSON.stringify(body),
        },
  );
  if (!res.ok) {
    const e = await res.json().catch(() => ({}));
    throw Error(
      Array.isArray(e.detail)
        ? e.detail.map((x) => x.loc.at(-1) + ": " + x.msg).join(" · ")
        : e.detail || "Could not complete request.",
    );
  }
  return res.json();
}
function error(e) {
  $("#error").textContent = e.message;
  $("#error").hidden = false;
  stop();
}
function toast(text) {
  $("#toast").textContent = text;
  $("#toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("#toast").hidden = true), 2400);
}
function route() {
  const name = location.hash.slice(1);
  view = Object.hasOwn(titles, name) ? name : "overview";
  page = 0;
  selected = null;
  query = "";
  filter = channel = "ALL";
  document.body.classList.remove("open");
  document
    .querySelectorAll("nav a")
    .forEach((a) => a.classList.toggle("active", a.hash === "#" + view));
  $("#title").textContent = titles[view];
  document.title = titles[view] + " · FraudShield AI";
  $("#period").hidden = view === "model";
  window.scrollTo(0, 0);
  if (data) render();
}
function render() {
  const days = Number($("#range").value),
    end = all[0].t;
  const start =
    days === 1
      ? end - day
      : days === 7
        ? Math.floor((end + zone) / day) * day - zone - 6 * day
        : all.at(-1).t;
  rows = all.filter((x) => x.t >= start);
  $("#date").textContent =
    view === "model"
      ? "Held-out evaluation · 11–22 Dec 2026 · Synthetic data"
      : (days === 1
          ? when(start) + " – " + when(end)
          : short.format(start) + " – " + full.format(end)) + " · IST";
  if (view === "overview") overview();
  if (view === "transactions") transactions();
  if (view === "network") network();
  if (view === "model") results();
  replayState();
}
function bins(group) {
  const hourly = $("#range").value === "1",
    step = hourly ? day / 24 : day;
  const last = Math.floor((all[0].t + zone) / step);
  const n = hourly
    ? 24
    : $("#range").value === "7"
      ? 7
      : last - Math.floor((rows.at(-1).t + zone) / step) + 1;
  const start = hourly ? all[0].t - day : (last - n + 1) * step - zone;
  const points = Array.from({ length: n }, (_, i) => ({
    time: start + i * step,
    value: 0,
  }));
  for (const r of group)
    points[Math.min(n - 1, Math.floor((r.t - start) / step))].value++;
  return points;
}
function pathFor(points) {
  return points
    .map(([x, y], i) => {
      if (!i) return `M${x},${y}`;
      const [px, py] = points[i - 1],
        mid = (px + x) / 2;
      return `C${mid},${py} ${mid},${y} ${x},${y}`;
    })
    .join(" ");
}
function spark(group, id) {
  const values = bins(group).map((x) => x.value);
  const min = Math.min(...values),
    scale = Math.max(...values) - min || 1;
  const line = pathFor(
    values.map((v, i) => [
      (100 * i) / (values.length - 1 || 1),
      33 - (28 * (v - min)) / scale,
    ]),
  );
  return `<svg class="spark" aria-hidden="true" viewBox="0 0 100 40" preserveAspectRatio="none">
    <defs><linearGradient id="${id}" x2="0" y2="1"><stop stop-color="${colors[id]}" stop-opacity=".18"/><stop offset="1" stop-color="${colors[id]}" stop-opacity="0"/></linearGradient></defs>
    <path d="${line} L100 40 H0Z" fill="url(#${id})"/><path d="${line}" stroke="${colors[id]}" stroke-width="2.1" fill="none"/></svg>`;
}
function stat(label, ico, value, sub, id = "", graph = "") {
  return `<div class="stat"><div class="label"><span class="chip ${id}">${icon(ico)}</span>${label}</div>
    <strong>${value}</strong><small>${sub}</small>${graph}</div>`;
}
function overview() {
  const cards = ["ALL", ...Object.keys(decision)]
    .map((id, i) => {
      const group = i ? rows.filter((x) => x.action === id) : rows;
      const total = group.reduce((a, r) => a + r.amount, 0);
      const sub = i
        ? pct(group.length / rows.length) + " of total"
        : (total >= 1e7
            ? "₹" + (total / 1e7).toFixed(2) + " Cr"
            : total >= 1e5
              ? "₹" + (total / 1e5).toFixed(2) + " L"
              : money(total)) + " in volume";
      return stat(
        decision[id] || "Transactions",
        ["swap", "check", "flag", "block"][i],
        fmt(group.length),
        sub,
        id,
        spark(group, id),
      );
    })
    .join("");
  let progress = 0;
  const stops = [],
    legends = Object.entries(channels)
      .map(([name, color]) => {
        const count = rows.filter((x) => x.type === name).length,
          share = count / rows.length;
        if (count)
          stops.push(`${color} ${progress}% ${(progress += 100 * share)}%`);
        return `<div class="legend"><span><i class="key" style="background:${color}"></i>${name}</span><b>${fmt(count)}</b><span>${pct(share)}</span></div>`;
      })
      .join("");
  panel.innerHTML = `<div class="stats">${cards}</div>
    <div class="split"><section class="panel"><div class="inline chartHead"><h2>Transaction activity</h2><div class="segments">
    ${["Volume", "Flagged", "Blocked"].map((s) => `<button data-mode="${s}" class="${mode === s ? "selected" : ""}">${s}</button>`).join("")}
    </div></div><div id="plot"></div></section>
    <section class="panel channels"><h2>Payment channels</h2><div class="mix">
    <div class="donut" style="background:conic-gradient(${stops.join(",")})"><div><strong>${fmt(rows.length)}</strong><small>Transactions</small></div></div>
    <div class="legends">${legends}</div></div></section></div>
    <section class="panel tablePanel"><div class="inline sectionHead"><h2>Recent transactions</h2>
    <div class="row"><label class="review"><input id="review" type="checkbox" ${reviewOnly ? "checked" : ""}>Flagged only</label>
    <a class="link" href="#transactions">View all ${icon("arrow")}</a></div></div>
    ${table((reviewOnly ? rows.filter((x) => x.action === "FLAG") : rows).slice(0, 7))}</section>`;
  $("#review").onchange = (e) => {
    reviewOnly = e.target.checked;
    overview();
    $("#review").focus({ preventScroll: true });
  };
  drawChart();
}
function drawChart() {
  const target = $("#plot");
  if (!target) return;
  const key =
      mode === "Flagged" ? "FLAG" : mode === "Blocked" ? "BLOCK" : "ALL",
    c = colors[key];
  const points = bins(
    key === "ALL" ? rows : rows.filter((x) => x.action === key),
  );
  const w = target.clientWidth,
    h = target.clientHeight,
    l = 34,
    r = w - 24,
    b = h - 28;
  const max = Math.max(...points.map((x) => x.value), 1);
  const step =
    [
      1, 2, 3, 4, 5, 6, 8, 10, 15, 20, 25, 30, 50, 75, 100, 125, 150, 200, 250,
      500, 1000,
    ].find((v) => v * 4 >= max) || Math.ceil(max / 4);
  const coords = points.map((p, i) => [
    l + (r - l) * (points.length > 1 ? i / (points.length - 1) : 0.5),
    b - (p.value / (4 * step)) * (b - 10),
  ]);
  const d = pathFor(coords);
  const label = (t) =>
    $("#range").value === "1" ? hour.format(t) : short.format(t);
  const stride =
    Math.ceil((points.length - 1) / Math.max(1, Math.floor((r - l) / 51))) || 1;
  target.innerHTML = `<svg width="${w}" height="${h}" role="img" aria-label="${mode} · ${points.map((p) => label(p.time) + " " + p.value).join(", ")}">
    <defs><linearGradient id="fill" x2="0" y2="1"><stop stop-color="${c}" stop-opacity=".23"/><stop offset="1" stop-color="${c}" stop-opacity=".015"/></linearGradient></defs>
    ${[0, 1, 2, 3, 4].map((i) => `<g transform="translate(0 ${b - ((b - 10) * i) / 4})"><text x="0" y="4">${i * step}</text><path d="M${l} 0H${r}" stroke="#e5e8f1" stroke-dasharray="4 4"/></g>`).join("")}
    <path d="${d} V${b} H${l}Z" fill="url(#fill)"/><path d="${d}" stroke="${c}" stroke-width="3" fill="none"/>
    ${coords.map(([x, y], i) => `<circle cx="${x}" cy="${y}" r="4.5" fill="${c}" stroke="#fff" stroke-width="2"/>${i % stride === 0 ? `<text x="${x}" y="${h - 3}" text-anchor="middle">${label(points[i].time)}</text>` : ""}`).join("")}</svg><div id="tip" hidden></div>`;
  target.onpointermove = (e) => {
    const offset = e.clientX - target.getBoundingClientRect().left;
    const i = Math.max(
      0,
      Math.min(
        points.length - 1,
        Math.round(((offset - l) / (r - l)) * (points.length - 1)),
      ),
    );
    const tip = $("#tip");
    tip.hidden = false;
    tip.textContent =
      label(points[i].time) + " · " + points[i].value + " payments";
    tip.style.left = Math.max(70, Math.min(w - 70, coords[i][0])) + "px";
    tip.style.top = coords[i][1] - 10 + "px";
  };
  target.onpointerleave = () => ($("#tip").hidden = true);
}
function table(items) {
  if (!items.length)
    return '<div class="empty">No transactions match these filters.</div>';
  return `<div class="scroll"><table><thead><tr><th>Transaction</th><th>Date & time</th><th>Customer</th><th>Channel</th><th>Amount</th><th>Risk score</th><th>Decision</th><th></th></tr></thead><tbody>
    ${items
      .map(
        (
          x,
        ) => `<tr data-id="${x.id}" tabindex="0" aria-label="Inspect ${x.id}"><td>${x.id}</td>
    <td class="muted">${when(x.t)}</td><td>${x.customer}</td><td><div class="row"><span class="chip">${icon(x.type)}</span>${x.type}</div></td>
    <td class="money">${money(x.amount)}</td><td><div class="row"><div class="bar"><div style="width:${x.score}%;background:${colors[x.action]}"></div></div>${x.score.toFixed(2)}</div></td>
    <td>${badge(x.action)}</td><td>${icon("right")}</td></tr>`,
      )
      .join("")}</tbody></table></div>`;
}
function filtered() {
  return rows.filter(
    (x) =>
      (filter === "ALL" || x.action === filter) &&
      (channel === "ALL" || x.type === channel) &&
      [x.id, x.device, x.customer, x.city].some((v) =>
        v.toLowerCase().includes(query.toLowerCase().trim()),
      ),
  );
}
function transactions() {
  panel.innerHTML = `<section class="panel tablePanel"><div class="row filters">
    <label class="search">${icon("search")}<input type="search" id="search" aria-label="Search" placeholder="Search transaction, customer, device or city"></label>
    <select id="action" aria-label="Decision"><option value="ALL">All decisions</option>${Object.entries(
      decision,
    )
      .map(([k, v]) => `<option value="${k}">${v}</option>`)
      .join("")}</select>
    <select id="channel" aria-label="Channel"><option value="ALL">All channels</option>${Object.keys(
      channels,
    )
      .map((k) => `<option>${k}</option>`)
      .join("")}</select>
    <button id="export">${icon("download")}Export CSV</button></div><div id="list"></div></section>`;
  $("#search").value = query;
  $("#action").value = filter;
  $("#channel").value = channel;
  $("#search").oninput = (e) => {
    query = e.target.value;
    page = 0;
    list();
  };
  $("#action").onchange = (e) => {
    filter = e.target.value;
    page = 0;
    list();
  };
  $("#channel").onchange = (e) => {
    channel = e.target.value;
    page = 0;
    list();
  };
  $("#export").onclick = exportCsv;
  list();
}
function list() {
  const items = filtered();
  page = Math.max(0, Math.min(page, Math.ceil(items.length / 15) - 1));
  const offset = page * 15;
  $("#export").disabled = !items.length;
  $("#list").innerHTML =
    table(items.slice(offset, offset + 15)) +
    `<div class="inline pagefoot"><small>${items.length ? offset + 1 : 0}–${Math.min(offset + 15, items.length)} of ${fmt(items.length)}</small>
    <div class="row"><button data-page="-1" ${page === 0 ? "disabled" : ""}>Previous</button><button data-page="1" ${offset + 15 >= items.length ? "disabled" : ""}>Next</button></div></div>`;
}
function exportCsv() {
  const csv = [
    "transaction_id,timestamp_utc,customer,device,amount_inr,channel,city,risk,decision",
    ...filtered().map((x) =>
      [
        x.id,
        new Date(x.t).toISOString(),
        x.customer,
        x.device,
        x.amount,
        x.type,
        x.city,
        x.score,
        x.action,
      ].join(","),
    ),
  ].join("\r\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  link.download = "fraudshield.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
function network() {
  const devices = new Map();
  for (const row of rows) {
    if (row.count > (devices.get(row.device)?.count || 0))
      devices.set(row.device, row);
  }
  const shared = [...devices.values()]
    .filter((r) => r.count > 1)
    .sort((a, b) => b.count - a.count);
  if (!shared.length) {
    panel.innerHTML =
      '<div class="panel empty">No shared devices in this period.</div>';
    return;
  }
  if (!shared.some((x) => x.id === selected)) selected = shared[0].id;
  panel.innerHTML = `<div class="network"><section class="panel tablePanel"><div class="sectionHead"><h2>Shared devices · ${shared.length}</h2>
    <p>Peak unique accounts in a rolling 24-hour window.</p></div>
    <div class="scroll" style="max-height:540px"><table><thead><tr><th>Device</th><th>Peak accounts</th><th>Peak time</th></tr></thead><tbody>
    ${shared.map((x) => `<tr data-device="${x.id}" tabindex="0" class="${x.id === selected ? "chosen" : ""}"><td>${x.device}</td><td><span class="badge ${x.count >= 5 ? "BLOCK" : x.count >= 3 ? "FLAG" : "APPROVE"}">${x.count}</span></td><td>${when(x.t)}</td></tr>`).join("")}</tbody></table></div></section>
    <section class="panel" id="map">Loading connections…</section></div>`;
  deviceDetails(selected).catch(error);
}
async function deviceDetails(id) {
  const report = await api("reports/" + id);
  if (!$("#map") || selected !== id) return;
  const n = report.network,
    peers = n.accounts.slice(0, 10);
  const coords = peers.map((v, i) => {
    const a = (i * 2 * Math.PI) / peers.length;
    return [180 + 125 * Math.cos(a), 146 + 108 * Math.sin(a)];
  });
  $("#map").innerHTML =
    `<div class="inline"><h2>${n.device_id}</h2><small>Device risk · ${n.network_risk}/100</small></div>
    <p>${n.accounts.length} accounts at ${when(Date.parse(report.transaction.timestamp))} IST</p>
    <div class="map"><svg viewBox="0 0 360 292" role="img" aria-label="Device and linked customers">
    ${coords.map(([x, y]) => `<path d="M180 146L${x} ${y}" stroke="#9d98ef" stroke-width="2"/>`).join("")}
    ${coords.map(([x, y], i) => `<g transform="translate(${x} ${y})"><rect x="-35" y="-16" width="70" height="32" rx="12" fill="#eeecff" stroke="#bfb8fc"/><text text-anchor="middle" y="4" fill="#3f3894">${peers[i].slice(0, 8)}</text></g>`).join("")}
    <circle cx="180" cy="146" r="34" fill="#584bea"/><text x="180" y="150" text-anchor="middle" fill="white">${n.device_id.slice(0, 8)}</text></svg></div>
    <p>${peers.length < n.accounts.length ? "Showing 10 accounts. " : ""}${n.alerts.join(". ") || "Two accounts can share a household device without a risk penalty."}</p>
    <button class="link noteLink" data-id="${id}" style="margin-top:16px">Inspect payment ${icon("arrow")}</button>`;
}
function results() {
  const m = data.metrics,
    [[tn, fp], [fn, tp]] = m.policy_matrix;
  panel.innerHTML = `<div class="stats">
    ${stat("Test payments", "swap", fmt(m.test_size), m.frauds + " confirmed frauds")}
    ${stat("Policy recall", "check", pct(tp / (tp + fn)), tp + " frauds caught", "APPROVE")}
    ${stat("Policy precision", "flag", pct(tp / (tp + fp)), fp + " false alerts", "FLAG")}
    ${stat("Missed fraud", "block", fn, "Approved by policy", "BLOCK")}
    </div><div class="split"><section class="panel tablePanel"><div class="sectionHead"><h2>Decisions vs. synthetic labels</h2><p>Alerts include both flags and blocks.</p></div>
    <div class="scroll"><table><thead><tr><th>Decision</th><th>Legitimate</th><th>Fraudulent</th><th>Total</th></tr></thead><tbody>
    ${Object.entries(m.actions)
      .map(
        ([a, [l, f]]) =>
          `<tr><td>${badge(a)}</td><td>${fmt(l)}</td><td>${fmt(f)}</td><td>${fmt(l + f)}</td></tr>`,
      )
      .join("")}
    </tbody></table></div></section><section class="panel"><h2>Gradient boosting</h2><p>${data.version}</p><br>
    ${details({ "Model precision": pct(m.model.precision), "Model recall": pct(m.model.recall), "Model F1": pct(m.model.f1), "ROC AUC": m.roc_auc.toFixed(3), "Average precision": pct(m.average_precision), "Training payments": fmt(data.train_size) })}</section></div>
    <section class="panel"><h2>How to read the scores</h2><p class="note">The model marks scores of 0.5 or higher as suspicious. Policy metrics count both review and block recommendations after applying the rules and device signals. Three chronological validation periods within the first 48 days guided training. Only the final 12 days count toward test results. All payments are fictional and the scores are uncalibrated.</p>
    <p>Decision score = 65% model + 15% monitoring rules + 20% device risk. A score of 40 triggers review and 75 triggers a block recommendation. The dashboard never moves funds.</p></section>`;
}
function details(object) {
  return `<dl>${Object.entries(object)
    .map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`)
    .join("")}</dl>`;
}
function show(title, html) {
  stop();
  $("#panelTitle").textContent = title;
  $("#body").innerHTML = html;
  if (!drawer.open) drawer.showModal();
  drawer.scrollTop = 0;
}
async function inspect(id) {
  const ticket = ++reportRequest;
  show(id, "Loading report…");
  const report = await api("reports/" + id);
  if (ticket === reportRequest && drawer.open) showReport(report);
}
function showReport(report) {
  const {
    transaction: x,
    response: a,
    risk: r,
    pattern: p,
    network: n,
    monitoring: m,
    reporting: s,
  } = report;
  const alerts = [...m.alerts, ...n.alerts];
  show(
    x.transaction_id,
    `<section class="hero"><div class="inline"><strong>${money(x.amount)}</strong>${badge(a.action)}</div>
    <p>${a.reason}</p></section>
    <section><h3>Payment details</h3>${details({ "Payment time": when(Date.parse(x.timestamp)) + " IST", Customer: x.customer_id, Channel: x.transaction_type, City: x.location, Merchant: x.merchant_id || "—", Device: x.device_id, "Failed attempts": x.failed_attempts })}</section>
    <section><div class="inline"><h3>Risk breakdown</h3><h3>${r.risk_score.toFixed(2)} / 100</h3></div>
    ${details({ "Model × 65%": r.ml_score.toFixed(2), "Rules × 15%": r.monitoring_score, "Network × 20%": r.network_score })}
    <p>Review from 40 · Block from 75</p></section>
    <section><h3>Monitoring & device signals</h3>
    ${alerts.length ? `<ul>${alerts.map((v) => `<li>${esc(v)}</li>`).join("")}</ul>` : "<p>No rule or device alerts triggered.</p>"}<br>
    ${details({ "Prior payments · 5 min": m.prior_5m, "Accounts · 24 h": n.connected_accounts, "Linked accounts": n.accounts.join(", ") })}</section>
    <section><h3>Audit record</h3>${details({ Model: p.model_version, Policy: s.policy, Status: s.status, "Processed (UTC)": new Date(s.processed_at).toISOString().slice(0, 19).replace("T", " ") })}</section>`,
  );
}
function form() {
  reportRequest++;
  show(
    "Analyze payment",
    `<p>Run all six agents on a synthetic payment. The result will be saved to this local demo.</p>
    <form id="payment">
    <div class="row"><label>Customer ID<input name="customer_id" required value="C0042" maxlength="64"></label><label>Device ID<input name="device_id" required value="D0042" maxlength="64"></label></div>
    <div class="row"><label>Amount (₹)<input type="number" name="amount" step=".01" min=".01" max="9999999999.99" required value="2500"></label><label>Channel<select name="transaction_type">${Object.keys(
      channels,
    )
      .map((s) => `<option>${s}</option>`)
      .join("")}</select></label></div>
    <label>City<input name="location" required value="Mumbai" maxlength="80"></label>
    <div class="row"><label>Device status<select name="new_device"><option value="0">Recognized</option><option value="1">Unfamiliar</option></select></label><label>Failed attempts<input name="failed_attempts" type="number" min="0" max="1000" value="0" required></label></div>
    <p class="note">The demo assigns the next transaction ID and event time. Use fictional details only. No payment will be sent.</p>
    <p id="formError" role="alert" hidden></p>
    <button class="primary" type="submit">Run analysis ${icon("arrow")}</button></form>`,
  );
  $("#payment").onsubmit = async (e) => {
    e.preventDefault();
    const f = e.currentTarget,
      values = Object.fromEntries(new FormData(f));
    values.new_device = Number(values.new_device);
    values.failed_attempts = Number(values.failed_attempts);
    const submit = f.querySelector("button");
    submit.disabled = true;
    try {
      const result = await api("analyze", values);
      append(result);
      if (drawer.open && f.isConnected) showReport(result.report);
    } catch (err) {
      submit.disabled = false;
      if (!f.isConnected) return error(err);
      $("#formError").hidden = false;
      $("#formError").textContent = err.message;
    }
  };
}
function append(result) {
  all.unshift(unpack(result.row));
  data.remaining = result.remaining;
  $("#error").hidden = true;
  if (view === "transactions") {
    const focused = document.activeElement === $("#search"),
      pos = $("#search").selectionStart;
    render();
    if (focused) {
      $("#search").focus();
      $("#search").setSelectionRange(pos, pos);
    }
  } else render();
}
function replayState() {
  const left = data?.remaining || 0;
  $("#state").textContent = !left ? "Complete" : running ? "Playing" : "Paused";
  $("#state").classList.toggle("live", running);
  $("#play").innerHTML =
    icon(running ? "pause" : "play") + (running ? "Pause" : "Start replay");
  $("#play").disabled = !left;
  $("#step").disabled = running || busy || !left;
  $("#replayText").textContent =
    fmt(left) + " payments remaining" + (running ? " · every 3s" : "");
}
function stop() {
  clearTimeout(timer);
  running = false;
  if (data) replayState();
}
async function advance() {
  if (busy || !data?.remaining) return;
  busy = true;
  replayState();
  try {
    const result = await api("replay", {});
    append(result);
    if (!running) toast("Processed " + result.row[0]);
    if (!data.remaining) stop();
  } catch (e) {
    error(e);
  } finally {
    busy = false;
    replayState();
    if (running) timer = setTimeout(advance, 3000);
  }
}
panel.addEventListener("click", (e) => {
  const item = e.target.closest(
    "[data-id],[data-mode],[data-page],[data-device]",
  );
  if (!item) return;
  const d = item.dataset;
  if (d.id)
    inspect(d.id).catch((err) => {
      drawer.close();
      error(err);
    });
  if (d.mode) {
    mode = d.mode;
    overview();
  }
  if (d.page) {
    page += Number(d.page);
    list();
  }
  if (d.device) {
    selected = d.device;
    network();
  }
});
panel.addEventListener("keydown", (e) => {
  if (
    (e.key === "Enter" || e.key === " ") &&
    e.target.matches("tr[tabindex]")
  ) {
    e.preventDefault();
    e.target.click();
  }
});
$("#range").onchange = () => {
  page = 0;
  selected = null;
  render();
};
$("#menu").onclick = () => document.body.classList.add("open");
$("#shade").onclick = $("nav").onclick = () =>
  document.body.classList.remove("open");
$("#close").onclick = () => drawer.close();
$("#add").onclick = form;
$("#play").onclick = () => {
  if (running) stop();
  else {
    running = true;
    advance();
  }
};
$("#step").onclick = advance;
window.addEventListener("resize", drawChart);
window.addEventListener("hashchange", route);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) stop();
});
$("#add").disabled =
  $("#play").disabled =
  $("#step").disabled =
  $("#range").disabled =
    true;
api("activity")
  .then((value) => {
    data = value;
    all = data.rows.map(unpack);
    $("#add").disabled = $("#range").disabled = false;
    route();
  })
  .catch((e) => {
    panel.textContent = "Refresh to try again.";
    error(e);
  });

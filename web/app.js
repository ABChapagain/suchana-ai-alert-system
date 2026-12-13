import { request, logout, connect } from "./api.js";
const $ = (s) => document.querySelector(s);
const view = $("#view"),
  login = $("#login"),
  dialog = $("dialog"),
  notice = $("#notice");
const pages = ["Dashboard", "Alerts", "History", "Settings"];
let current = "Dashboard",
  page = 1,
  revision = 0,
  user;
const escape = (value) =>
  String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
const date = (value) => (value ? new Date(value).toLocaleString() : "Never");
const score = (d) => (100 * d.confidence).toFixed(1) + "%";
function message(text) {
  notice.hidden = false;
  notice.textContent = text;
  const close = document.createElement("button");
  close.textContent = "Dismiss";
  close.onclick = () => (notice.hidden = true);
  notice.append(close);
}
function image(d) {
  if (!/^\/api\/v1\/media\/[a-f0-9]{32}\.jpg$/.test(d.image_url))
    return "Image unavailable";
  return (
    '<img alt="Elephant capture" data-path="' + d.image_url.slice(8) + '">'
  );
}
function loadImages(root) {
  root.querySelectorAll("img").forEach(async (img) => {
    try {
      const blob = await request(img.dataset.path);
      if (!img.isConnected) return;
      img.onload = img.onerror = () => URL.revokeObjectURL(img.src);
      img.src = URL.createObjectURL(blob);
    } catch {
      img.alt = "Image unavailable";
    }
  });
}
function detection(d) {
  return (
    image(d) +
    "<span><b>Elephant · " +
    score(d) +
    "</b><br>" +
    date(d.detected_at) +
    "<br>" +
    escape(d.camera_source) +
    '</span><button data-detail="' +
    escape(d.id) +
    '">View details</button>'
  );
}
function dashboard(s) {
  return (
    '<section class="card"><b>Detector ' +
    (s.detector_online ? "online" : "offline") +
    " · Monitoring " +
    (s.monitoring_active ? "active" : "inactive") +
    "</b><br>" +
    escape(s.model_name || "Waiting for detector") +
    " · Last heartbeat " +
    date(s.last_heartbeat) +
    '</section><div class="stats">' +
    [
      ["Detections", s.total_detections],
      ["Today (UTC)", s.detections_today],
      ["Alerts", s.total_alerts],
      ["Unread", s.unread_alerts],
    ]
      .map(
        ([label, n]) =>
          '<div class="card">' + label + "<b>" + Number(n) + "</b></div>",
      )
      .join("") +
    '</div><h3>Latest detection</h3><div class="card">' +
    (s.latest_detection
      ? detection(s.latest_detection)
      : "No elephants detected yet.") +
    "</div>"
  );
}
function list(result, alerts) {
  const rows = result.items.map((item) => {
    const d = alerts ? item.detection : item;
    return (
      '<div class="row">' +
      (d ? detection(d) : "Capture unavailable") +
      (alerts
        ? "<span>" +
          escape(item.message) +
          "<br>" +
          escape(item.status) +
          "</span>" +
          (item.status === "unread"
            ? '<button data-ack="' + escape(item.id) + '">Acknowledge</button>'
            : "")
        : d.alert_generated
          ? "Alert generated"
          : "No alert") +
      "</div>"
    );
  });
  return (
    (rows.join("") || "No records on this page.") +
    '<footer><button data-step="-1" ' +
    (page === 1 ? "disabled" : "") +
    ">Previous</button>Page " +
    page +
    '<button data-step="1" ' +
    (page * 10 >= result.total ? "disabled" : "") +
    ">Next</button></footer>"
  );
}
function settings(s) {
  return (
    '<form class="card" id="settings"><h3>Detection settings</h3><label>Confidence threshold (0.10–0.99)<input required name="confidence_threshold" type="number" min=".1" max=".99" step="any" value="' +
    Number(s.confidence_threshold) +
    '"></label><label>Cooldown in seconds (1–3600)<input required type="number" name="alert_cooldown_seconds" min="1" max="3600" value="' +
    Number(s.alert_cooldown_seconds) +
    '"></label><button>Save settings</button></form><h3>Account</h3>' +
    escape(user.name) +
    " · " +
    escape(user.email) +
    " · " +
    escape(user.role)
  );
}
async function refresh() {
  const id = ++revision;
  const path = {
    Dashboard: "dashboard/summary",
    Settings: "settings",
    History: "detections",
    Alerts: "alerts",
  }[current];
  try {
    const data = await request(path + "?page=" + page + "&page_size=10");
    if (id !== revision) return;
    view.innerHTML =
      current === "Dashboard"
        ? dashboard(data)
        : current === "Settings"
          ? settings(data)
          : list(data, current === "Alerts");
    loadImages(view);
  } catch (e) {
    if (id === revision) {
      view.innerHTML = "Unable to load data. <button data-retry>Retry</button>";
      message(e.message);
    }
  }
}
function go(name) {
  current = name;
  page = 1;
  $("#title").textContent = name;
  for (const b of $("nav").children)
    b.setAttribute("aria-current", b.textContent === name);
  view.textContent = "Loading…";
  refresh();
}
for (const name of pages) {
  const b = document.createElement("button");
  b.textContent = name;
  b.onclick = () => go(name);
  $("nav").append(b);
}
view.onclick = async (e) => {
  const { step, detail, ack, retry } = e.target.dataset;
  try {
    if (step) {
      page += Number(step);
      refresh();
    }
    if (retry !== undefined) refresh();
    if (ack) {
      await request("alerts/" + ack + "/acknowledge", "PATCH");
      refresh();
    }
    if (detail) {
      const d = await request("detections/" + detail);
      $("article").innerHTML =
        "<h3>Elephant · " +
        score(d) +
        "</h3>" +
        image(d) +
        date(d.detected_at) +
        "<p>Camera · " +
        escape(d.camera_source) +
        "</p>Model · " +
        escape(d.model_name) +
        "<p>Alert · " +
        escape(d.alert?.status || "None") +
        "</p>";
      loadImages(dialog);
      dialog.showModal();
    }
  } catch (err) {
    message(err.message);
  }
};
view.onsubmit = async (e) => {
  e.preventDefault();
  const values = Object.fromEntries(new FormData(e.target));
  for (const key in values) values[key] = Number(values[key]);
  try {
    await request("settings", "PATCH", values);
    message("Settings saved. The detector will update on its next check.");
  } catch (err) {
    message(err.message);
  }
};
$("#exit").onclick = logout;
async function start() {
  try {
    user = await request("auth/me");
    $("#welcome").hidden = true;
    $("#shell").hidden = false;
    go("Dashboard");
    connect($("#live"), (event) => {
      if (event.type === "elephant_alert") {
        if (dialog.open) dialog.close();
        message(
          "Warning! Elephant detected · " +
            score(event.data) +
            " confidence · " +
            date(event.data.detected_at),
        );
        if (current === "Alerts" || current === "History") page = 1;
      }
      if (current !== "Settings" && event.type !== "settings_changed")
        refresh();
    });
    setInterval(() => {
      if (!document.hidden && current === "Dashboard") refresh();
    }, 15000);
  } catch (e) {
    sessionStorage.removeItem("suchana");
    $("output").textContent = e.message;
  }
}
login.onsubmit = async (e) => {
  e.preventDefault();
  const button = login.querySelector("button");
  button.disabled = true;
  try {
    const data = await request(
      "auth/login",
      "POST",
      Object.fromEntries(new FormData(login)),
    );
    sessionStorage.suchana = data.access_token;
    login.reset();
    await start();
  } catch (err) {
    $("output").textContent = err.message;
  } finally {
    button.disabled = false;
  }
};
if (sessionStorage.suchana) start();

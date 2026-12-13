import { request } from "./api.js";
const formatter = new Intl.DateTimeFormat("en-GB", {
  day: "2-digit",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  timeZoneName: "short",
});
export const date = (value) =>
  value ? formatter.format(new Date(value)) : "Never";
const camera = document.querySelector("#camera"),
  feed = document.querySelector("#feed"),
  toggle = document.querySelector("#toggle"),
  state = document.querySelector("#feedState");
let watching = false,
  generation = 0,
  timer,
  expiry;
function clearFrame(label) {
  clearTimeout(expiry);
  feed.hidden = true;
  if (feed.src) URL.revokeObjectURL(feed.src);
  feed.removeAttribute("src");
  state.textContent = label;
}
async function poll(id) {
  try {
    const frame = await request("camera/frame");
    if (id !== generation) return;
    if (!frame) clearFrame("Waiting for camera…");
    else {
      clearFrame("● Live");
      feed.src = URL.createObjectURL(frame);
      feed.hidden = false;
      expiry = setTimeout(() => clearFrame("Signal lost · Retrying…"), 2500);
    }
  } catch {
    if (id === generation) clearFrame("Camera unavailable · Retrying…");
  }
  if (id === generation) timer = setTimeout(() => poll(id), 250);
}
function sync() {
  generation++;
  clearTimeout(timer);
  clearFrame(watching ? "Connecting…" : "Preview off");
  toggle.textContent = watching ? "Stop preview" : "Watch live";
  if (watching && !document.hidden) poll(generation);
}
toggle.onclick = () => {
  watching = !watching;
  sync();
};
document.addEventListener("visibilitychange", sync);
export function cameraVisible(visible) {
  camera.hidden = !visible;
  if (!visible) {
    watching = false;
    sync();
  }
}
const sound = document.querySelector("#sound");
const audio = document.querySelector("#alert-audio");
const soundKey = "suchana.alertSound";
const retryAudio = document.createElement("button");
retryAudio.textContent = "Audio unavailable · Retry";
retryAudio.hidden = true;
retryAudio.onclick = chime;
sound.after(retryAudio);
let enabled = false;
try {
  setSound(localStorage.getItem(soundKey) === "true");
} catch {
  // Storage may be unavailable in restricted browser sessions.
  setSound(false);
}
window.addEventListener("storage", (event) => {
  if (event.key === soundKey) setSound(event.newValue === "true");
});
function setSound(on) {
  enabled = on;
  retryAudio.hidden = true;
  if (!on) audio.pause();
  sound.textContent = on ? "Mute alerts" : "Enable sound";
  sound.setAttribute("aria-pressed", String(on));
}
export async function chime() {
  if (!enabled) return;
  try {
    if (audio.error) audio.load();
    audio.currentTime = 0;
    await audio.play();
    retryAudio.hidden = true;
  } catch {
    if (!enabled) return;
    retryAudio.hidden = false;
  }
}
sound.onclick = () => {
  setSound(!enabled);
  try {
    localStorage.setItem(soundKey, String(enabled));
  } catch {
    // Keep the current choice for this page even if persistence fails.
  }
  if (enabled) chime();
};

const power = document.querySelector("#power");
const feedback = document.querySelector("#powerStatus");
let desired,
  pending = false,
  checkTimer;
export function cameraStatus(status) {
  if (pending) return;
  clearTimeout(checkTimer);
  desired = status.camera_enabled;
  power.textContent = desired ? "Disable camera" : "Enable camera";
  power.disabled = false;
  toggle.disabled = !desired;
  if (!desired && watching) {
    watching = false;
    sync();
  }
  const waiting = status.monitoring_active !== desired;
  feedback.textContent = !status.detector_online
    ? "Detector offline · Camera set to " + (desired ? "enabled" : "disabled")
    : waiting
      ? desired
        ? "Waiting for the camera to start…"
        : "Waiting for the detector to stop…"
      : desired
        ? "Camera active · Disabling pauses detection for everyone."
        : "Camera disabled · Detection paused.";
  if (waiting && status.detector_online && !camera.hidden) {
    checkTimer = setTimeout(checkStatus, 2000);
  }
}
async function checkStatus() {
  try {
    const status = await request("system/status");
    cameraStatus(status);
  } catch {
    feedback.textContent = "Unable to confirm camera status. Refresh to retry.";
  }
}
power.onclick = async () => {
  pending = true;
  power.disabled = true;
  feedback.textContent = "Saving camera setting…";
  try {
    await request("camera", "PATCH", { enabled: !desired });
    pending = false;
    await checkStatus();
  } catch (e) {
    feedback.textContent = "Camera change failed. " + e.message;
  } finally {
    pending = false;
    power.disabled = false;
  }
};

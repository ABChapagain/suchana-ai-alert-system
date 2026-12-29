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
const pauseBanner = document.querySelector("#pauseBanner");
const pauseControls = document.querySelector("#pauseControls");
const pauseDuration = document.querySelector("#pauseDuration");
const pauseReason = document.querySelector("#pauseReason");
let desired,
  maintenanceLocked = false,
  pending = false,
  checkTimer;

export function formatStateLabel(status) {
  if (!status?.detector_online || status.detector_state === "offline")
    return "offline";
  return status.detector_state || (status.monitoring_active ? "active" : "paused");
}

export function formatPauseText(status) {
  if (status.maintenance_lock) {
    return (
      "Maintenance lock active · Reason: " +
      (status.maintenance_reason || "Unspecified")
    );
  }
  if (status.pause_active) {
    const mins = Math.max(
      1,
      Math.ceil((Number(status.pause_remaining_seconds) || 0) / 60),
    );
    return (
      "Detection paused · Reason: " +
      (status.pause_reason || "Unspecified") +
      " · By: " +
      (status.paused_by || "Admin") +
      " · Resumes " +
      date(status.pause_until) +
      " (~" +
      mins +
      " min left)"
    );
  }
  if (!status.camera_enabled) return "Detection paused";
  return "";
}

export function cameraStatus(status) {
  if (pending) return;
  clearTimeout(checkTimer);
  desired = status.camera_enabled;
  maintenanceLocked = Boolean(status.maintenance_lock);
  if (pauseDuration && status.max_pause_minutes) {
    pauseDuration.max = String(status.max_pause_minutes);
  }
  power.textContent = desired
    ? "Pause camera"
    : maintenanceLocked
      ? "Unlock maintenance"
      : "Resume camera";
  power.disabled = false;
  toggle.disabled = !desired;
  if (pauseControls) pauseControls.hidden = !desired;
  if (pauseBanner) {
    const text = formatPauseText(status);
    pauseBanner.textContent = text;
    pauseBanner.hidden = !text;
  }
  if (!desired && watching) {
    watching = false;
    sync();
  }
  const stateLabel = formatStateLabel(status);
  const waiting = status.detector_online && status.monitoring_active !== desired;
  feedback.textContent = !status.detector_online
    ? "Detector offline · Policy: " + (desired ? "enabled" : "paused")
    : waiting
      ? desired
        ? "Waiting for the camera to start…"
        : "Waiting for the detector to pause…"
      : desired
        ? "Camera " + stateLabel + " · Pausing stops detection for everyone."
        : "Camera paused · Pending queued events continue delivering.";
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
  if (desired) {
    const reason = pauseReason?.value.trim() || "";
    const duration = Number(pauseDuration?.value || 15);
    if (!reason) {
      feedback.textContent = "Enter a pause reason before pausing.";
      pauseReason?.focus();
      return;
    }
    pending = true;
    power.disabled = true;
    feedback.textContent = "Saving timed pause…";
    try {
      await request("camera/pause", "POST", {
        duration_minutes: duration,
        reason,
      });
      if (pauseReason) pauseReason.value = "";
      pending = false;
      await checkStatus();
    } catch (e) {
      feedback.textContent = "Pause failed. " + e.message;
    } finally {
      pending = false;
      power.disabled = false;
    }
    return;
  }
  pending = true;
  power.disabled = true;
  feedback.textContent = "Resuming camera…";
  try {
    await request("camera/resume", "POST", {
      unlock_maintenance: maintenanceLocked,
    });
    pending = false;
    await checkStatus();
  } catch (e) {
    feedback.textContent = "Resume failed. " + e.message;
  } finally {
    pending = false;
    power.disabled = false;
  }
};

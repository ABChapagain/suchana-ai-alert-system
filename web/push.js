import { request } from "./api.js";
const button = document.querySelector("#push"),
  status = document.querySelector("#pushState"),
  install = document.querySelector("#install");
let registration,
  key,
  active = false;
window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  install.hidden = false;
  install.onclick = () => {
    event.prompt();
    install.hidden = true;
  };
});
function render(on) {
  active = on;
  button.disabled = false;
  button.textContent = on ? "Disable notifications" : "Enable notifications";
  status.textContent = on
    ? "Notifications enabled on this device."
    : "On iPhone or iPad, add Suchana to your Home Screen and open it there first.";
}
async function save(sub) {
  const result = await request("push/subscription", "PUT", sub.toJSON());
  localStorage.setItem("suchanaPush", result.id);
  render(true);
}
export async function stopPush() {
  const reg =
    registration || (await navigator.serviceWorker?.getRegistration("/"));
  const sub = await reg?.pushManager?.getSubscription();
  if (sub) await sub.unsubscribe();
  const id = localStorage.getItem("suchanaPush");
  if (id) await request("push/subscription/" + id, "DELETE");
  localStorage.removeItem("suchanaPush");
  render(false);
}
export async function initPush() {
  if (!isSecureContext) {
    status.textContent =
      "Open Suchana over HTTPS or localhost for notifications.";
    return;
  }
  if (!window.PushManager || !window.Notification || !navigator.serviceWorker) {
    status.textContent =
      "Web Push unavailable. On iPhone or iPad use Add to Home Screen and open Suchana there.";
    return;
  }
  try {
    await navigator.serviceWorker.register("/sw.js");
    registration = await navigator.serviceWorker.ready;
    key = (await request("push/key")).key;
    const sub = await registration.pushManager.getSubscription();
    if (sub && localStorage.getItem("suchanaPush")) await save(sub);
    else render(false);
  } catch {
    status.textContent = "Could not prepare notifications. Reload to retry.";
  }
}
button.onclick = async () => {
  button.disabled = true;
  try {
    if (active) return await stopPush();
    if ((await Notification.requestPermission()) !== "granted") throw Error();
    const sub = await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: key,
    });
    await save(sub);
  } catch {
    status.textContent =
      "Could not change notifications. Check site permissions and your connection, then retry.";
  } finally {
    button.disabled = false;
  }
};

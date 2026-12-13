export function logout() {
  sessionStorage.removeItem("suchana");
  location.reload();
}
export async function request(path, method = "GET", data) {
  const token = sessionStorage.getItem("suchana");
  const response = await fetch("/api/v1/" + path, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: "Bearer " + token } : {}),
    },
    body: JSON.stringify(data),
    signal: AbortSignal.timeout(12000),
  });
  if (response.status === 401 && token) logout();
  if (response.status === 204) return null;
  if (!response.ok)
    throw Error((await response.json()).error?.message || "Request failed");
  return path === "camera/frame" || path.startsWith("media/")
    ? response.blob()
    : response.json();
}
export function connect(status, update) {
  let delay = 1000;
  function open() {
    const ws = new WebSocket(
      "/ws/alerts".replace(
        /^\//,
        (location.protocol === "https:" ? "wss://" : "ws://") +
          location.host +
          "/",
      ),
    );
    status.textContent = "Connecting…";
    let last = Date.now();
    const timer = setInterval(() => {
      if (Date.now() - last > 45000) ws.close();
      else if (ws.readyState === 1) ws.send(JSON.stringify({ type: "ping" }));
    }, 15000);
    ws.onopen = () =>
      ws.send(
        JSON.stringify({ type: "authenticate", token: sessionStorage.suchana }),
      );
    ws.onmessage = (e) => {
      last = Date.now();
      const event = JSON.parse(e.data);
      if (event.type === "connected") {
        status.textContent = "● Live alerts";
        delay = 1000;
      }
      if (event.type !== "pong") update(event);
    };
    ws.onclose = (e) => {
      clearInterval(timer);
      if (e.code === 4401) return logout();
      status.textContent = "Reconnecting…";
      setTimeout(open, delay);
      delay = Math.min(30000, delay * 2);
    };
  }
  open();
}

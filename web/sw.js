self.addEventListener("install", (event) =>
  event.waitUntil(self.skipWaiting()),
);
self.addEventListener("activate", (event) =>
  event.waitUntil(self.clients.claim()),
);
self.addEventListener("fetch", (event) => {
  if (
    event.request.mode === "navigate" &&
    new URL(event.request.url).pathname === "/"
  ) {
    event.respondWith(
      fetch(event.request).catch(
        () =>
          new Response(
            "Suchana is offline. Reconnect and reload to see alerts.",
            { headers: { "Content-Type": "text/plain" } },
          ),
      ),
    );
  }
});
self.addEventListener("push", (event) => {
  const data = event.data.json();
  const time = new Date(data.time).toLocaleString();
  const label = data.count
    ? data.count + " elephant" + (data.count === 1 ? "" : "s") + " detected"
    : "Elephant detected";
  const prefix = data.delayed ? "Delayed alert · Detected " : "";
  event.waitUntil(
    self.registration.showNotification(label, {
      body:
        prefix +
        time +
        " · " +
        Math.round(data.confidence * 100) +
        "% peak confidence",
      icon: "/icon-192.png",
      tag: "suchana-" + data.id,
    }),
  );
});
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(self.clients.openWindow("/#alerts"));
});

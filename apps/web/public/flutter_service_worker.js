// Retirement worker for the old Flutter website. The native apps are unaffected.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) =>
  event.waitUntil(
    (async () => {
      const legacy = [
        "flutter-app-cache",
        "flutter-temp-cache",
        "flutter-app-manifest",
      ];
      await Promise.all(
        (await caches.keys())
          .filter((key) => legacy.includes(key))
          .map((key) => caches.delete(key)),
      );
      const windows = await self.clients.matchAll({
        type: "window",
        includeUncontrolled: true,
      });
      await self.registration.unregister();
      for (const client of windows) {
        if (new URL(client.url).origin === self.location.origin)
          await client.navigate(client.url);
      }
    })(),
  ),
);

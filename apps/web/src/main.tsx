import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import "./style.css";
import "./citizen.css";
import "./portal.css";
import "./intake.css";
import "./tracking.css";
// Retire only the old Flutter web worker on this citizen origin. Flutter apps are untouched.
if ("serviceWorker" in navigator) {
  void navigator.serviceWorker
    .getRegistrations()
    .then(async (registrations) => {
      for (const registration of registrations) {
        const worker =
          registration.active ||
          registration.waiting ||
          registration.installing;
        if (
          worker &&
          new URL(worker.scriptURL).pathname === "/flutter_service_worker.js"
        )
          await registration.unregister();
      }
    })
    .catch(() => {});
}
ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </React.StrictMode>,
);

// Remove only legacy Flutter caches on the citizen website origin.
if ("caches" in window) {
  const legacy = [
    "flutter-app-cache",
    "flutter-temp-cache",
    "flutter-app-manifest",
  ];
  void caches
    .keys()
    .then((keys) =>
      Promise.all(
        keys
          .filter((key) => legacy.includes(key))
          .map((key) => caches.delete(key)),
      ),
    )
    .catch(() => {});
}

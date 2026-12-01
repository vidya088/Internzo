import { app, auth, db } from "./firebase_config.js";

document.addEventListener("DOMContentLoaded", () => {
    const statusEl = document.getElementById("firebase-web-status");
    if (statusEl && app && auth && db) {
        statusEl.textContent = `Connected (${app.options.projectId})`;
        statusEl.className = "badge badge-approved";
    }
});

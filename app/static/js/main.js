import { app, auth, db } from "./firebase_config.js";

// main.js – Client-side helpers for Youth Profile & Discovery Module

document.addEventListener("DOMContentLoaded", function () {
    const statusEl = document.getElementById("firebase-web-status");
    if (statusEl && app && auth && db) {
        statusEl.textContent = `Connected (${app.options.projectId})`;
        statusEl.className = "badge badge-approved";
    }

    // Toggle youth profile section visibility based on selected role on /register
    const roleSelect = document.getElementById("role");
    const youthFields = document.getElementById("youth-profile-fields");

    function syncRoleFields() {
        if (!roleSelect || !youthFields) return;
        youthFields.style.display = roleSelect.value === "youth" ? "block" : "none";
    }

    if (roleSelect && youthFields) {
        syncRoleFields();
        roleSelect.addEventListener("change", syncRoleFields);
    }

    // Live preview pills for comma-separated Skills and Interests inputs
    const tagInputs = document.querySelectorAll("input[data-tag-preview]");
    tagInputs.forEach(function (input) {
        const targetId = input.getAttribute("data-tag-preview");
        const container = document.getElementById(targetId);
        if (!container) return;

        const isInterest = input.name === "interests";

        function renderTags() {
            const raw = input.value || "";
            const parts = raw
                .split(",")
                .map(function (s) { return s.trim(); })
                .filter(Boolean);

            container.innerHTML = "";
            parts.forEach(function (item) {
                const pill = document.createElement("span");
                pill.className = isInterest ? "tag-pill tag-pill-interest" : "tag-pill";
                pill.textContent = item;
                container.appendChild(pill);
            });
        }

        renderTags();
        input.addEventListener("input", renderTags);
    });
});

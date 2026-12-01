// Client-side enhancements for the Provider Registration & Opportunity Posting module

document.addEventListener("DOMContentLoaded", () => {
    // Password confirmation validation on provider registration
    const registerForm = document.getElementById("provider-register-form");
    if (registerForm) {
        registerForm.addEventListener("submit", (event) => {
            const password = document.getElementById("password")?.value || "";
            const confirm = document.getElementById("confirm_password")?.value || "";
            if (password !== confirm) {
                event.preventDefault();
                alert("Passwords do not match. Please re-enter your password.");
            }
        });
    }

    // Live skill tag preview on the opportunity submission form
    const skillsInput = document.getElementById("skills");
    const skillsPreview = document.getElementById("skills-preview");
    if (skillsInput && skillsPreview) {
        const renderSkills = () => {
            skillsPreview.innerHTML = "";
            const seen = new Set();
            skillsInput.value
                .split(",")
                .map((s) => s.trim())
                .filter((s) => s.length > 0)
                .forEach((skill) => {
                    const key = skill.toLowerCase();
                    if (seen.has(key)) return;
                    seen.add(key);
                    const badge = document.createElement("span");
                    badge.className = "skill-tag";
                    badge.textContent = skill;
                    skillsPreview.appendChild(badge);
                });
        };
        skillsInput.addEventListener("input", renderSkills);
        renderSkills();
    }

    // Enforce minimum deadline date of today (local calendar date) on the date picker
    const deadlineInput = document.getElementById("deadline");
    if (deadlineInput && !deadlineInput.min) {
        const now = new Date();
        const year = now.getFullYear();
        const month = String(now.getMonth() + 1).padStart(2, "0");
        const day = String(now.getDate()).padStart(2, "0");
        deadlineInput.min = `${year}-${month}-${day}`;
    }

    // Confirm before marking a listing as removed
    document.querySelectorAll(".remove-listing-form").forEach((form) => {
        form.addEventListener("submit", (event) => {
            const confirmed = window.confirm(
                "Mark this opportunity as removed? It will no longer appear as active."
            );
            if (!confirmed) {
                event.preventDefault();
            }
        });
    });
});

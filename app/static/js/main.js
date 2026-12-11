// main.js — Shared navigation, auth form helpers, FAQ accordion, and GSAP/Lenis motion

import { initializePremiumMotion } from "./animations.js";
import { initializeHeroScene } from "./hero-scene.js";

const STEP_PREVIEWS = [
    {
        eyebrow: "Step 01 · Profile",
        title: "Your skills & location in one place",
        body: "Store your education, technical and soft skills, interests, and preferred work location securely in Firestore.",
        tags: ["Python", "Flask", "SQL", "Remote"],
    },
    {
        eyebrow: "Step 02 · Discover",
        title: "Browse verified opportunities",
        body: "Filter approved internships, apprenticeships, workshops, and courses by location, skills, eligibility, and duration.",
        tags: ["Approved Only", "Unexpired", "Filterable"],
    },
    {
        eyebrow: "Step 03 · Match",
        title: "Transparent rule-based fit",
        body: "See why an opportunity matches your profile with clear skill overlap, interest alignment, and location scoring.",
        tags: ["Skills Overlap", "Interest Fit", "Location"],
    },
    {
        eyebrow: "Step 04 · Apply & Track",
        title: "Save and follow every deadline",
        body: "Bookmark promising listings, submit applications without duplicates, and keep upcoming deadlines in view.",
        tags: ["Saved", "Applications", "Deadlines"],
    },
];

document.addEventListener("DOMContentLoaded", function () {
    const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    initializePremiumMotion();
    if (document.getElementById("hero-scene")) initializeHeroScene();

    // 1. Mobile nav toggle
    const navToggle = document.getElementById("nav-toggle");
    const navMenu = document.getElementById("primary-nav");
    if (navToggle && navMenu) {
        navToggle.addEventListener("click", function () {
            const expanded = navToggle.getAttribute("aria-expanded") === "true";
            navToggle.setAttribute("aria-expanded", String(!expanded));
            navMenu.classList.toggle("is-open", !expanded);
        });
    }

    // 2. Transparent header -> solid on scroll
    const siteHeader = document.getElementById("site-header");
    if (siteHeader && document.body.classList.contains("has-hero")) {
        const updateHeader = () => {
            siteHeader.classList.toggle("is-scrolled", window.scrollY > 36);
        };
        updateHeader();
        window.addEventListener("scroll", updateHeader, { passive: true });
    }

    // 3. Toggle youth profile section visibility based on selected role on /register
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

    // 4. Live preview pills for comma-separated Skills and Interests inputs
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

    // 5. How-it-works interactive mock card
    const stepItems = document.querySelectorAll(".step-item[data-step]");
    const mockEyebrow = document.getElementById("mock-step-eyebrow");
    const mockTitle = document.getElementById("mock-step-title");
    const mockBody = document.getElementById("mock-step-body");
    const mockTags = document.getElementById("mock-step-tags");

    function activateStep(index) {
        const data = STEP_PREVIEWS[index];
        if (!data || !mockEyebrow || !mockTitle || !mockBody || !mockTags) return;
        stepItems.forEach((btn, idx) => btn.classList.toggle("is-active", idx === index));
        mockEyebrow.textContent = data.eyebrow;
        mockTitle.textContent = data.title;
        mockBody.textContent = data.body;
        mockTags.innerHTML = "";
        data.tags.forEach((t) => {
            const span = document.createElement("span");
            span.className = "tag-pill";
            span.textContent = t;
            mockTags.appendChild(span);
        });
    }

    if (stepItems.length) {
        stepItems.forEach((btn) => {
            btn.addEventListener("click", () => {
                const idx = Number(btn.getAttribute("data-step") || 0);
                activateStep(idx);
            });
        });
    }

    // 6. Keyboard-accessible FAQ accordion
    const faqTriggers = document.querySelectorAll(".faq-trigger");
    faqTriggers.forEach((btn) => {
        btn.addEventListener("click", () => {
            const panelId = btn.getAttribute("aria-controls");
            const panel = panelId ? document.getElementById(panelId) : null;
            if (!panel) return;
            const expanded = btn.getAttribute("aria-expanded") === "true";
            btn.setAttribute("aria-expanded", String(!expanded));
            panel.hidden = expanded;
            const icon = btn.querySelector(".faq-icon");
            if (icon) icon.textContent = expanded ? "+" : "−";
        });
    });

    // 7. Lenis smooth scroll + GSAP ScrollTrigger (homepage scroll story only)
    if (prefersReducedMotion || !document.body.classList.contains("has-hero")) {
        return;
    }

    if (window.Lenis && window.gsap) {
        const lenis = new window.Lenis({
            duration: 1.05,
            smoothWheel: true,
        });
        function raf(time) {
            lenis.raf(time);
            requestAnimationFrame(raf);
        }
        requestAnimationFrame(raf);
        if (window.ScrollTrigger) {
            lenis.on("scroll", window.ScrollTrigger.update);
        }
    }

    if (window.gsap && window.ScrollTrigger) {
        const gsap = window.gsap;
        gsap.registerPlugin(window.ScrollTrigger);

        // Gentle mountain layer parallax
        document.querySelectorAll(".mountain-layer[data-depth]").forEach((layer) => {
            const depth = Number(layer.getAttribute("data-depth") || 0.2);
            gsap.to(layer, {
                yPercent: depth * 28,
                ease: "none",
                scrollTrigger: {
                    trigger: ".hero-cinematic",
                    start: "top top",
                    end: "bottom top",
                    scrub: true,
                },
            });
        });

        // Statement lines: blurred & dim -> sharp & bright
        gsap.utils.toArray(".statement-line").forEach((line) => {
            gsap.fromTo(
                line,
                { opacity: 0.22, filter: "blur(7px)", y: 18 },
                {
                    opacity: 1,
                    filter: "blur(0px)",
                    y: 0,
                    duration: 0.75,
                    ease: "power2.out",
                    scrollTrigger: {
                        trigger: line,
                        start: "top 82%",
                        end: "top 48%",
                        scrub: 0.4,
                    },
                }
            );
        });

        // Update How-it-works mock card as user scrolls through steps
        stepItems.forEach((btn, idx) => {
            window.ScrollTrigger.create({
                trigger: btn,
                start: "top 62%",
                end: "bottom 42%",
                onEnter: () => activateStep(idx),
                onEnterBack: () => activateStep(idx),
            });
        });
    }
});

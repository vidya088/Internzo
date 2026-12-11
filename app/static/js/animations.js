export function initializePremiumMotion() {
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (window.lucide) window.lucide.createIcons();
    if (reducedMotion) return;

    const gsap = window.gsap;
    if (!gsap) return;

    if (window.ScrollTrigger) gsap.registerPlugin(window.ScrollTrigger);

    if (document.body.classList.contains("has-hero")) {
        const intro = gsap.timeline({ defaults: { ease: "power3.out" } });
        intro.from(".hero-copy > *", { y: 28, opacity: 0, duration: 0.8, stagger: 0.12 });
    }

    if (window.ScrollTrigger) {
        gsap.utils.toArray(".reveal-on-scroll").forEach((element) => {
            gsap.fromTo(element, { y: 26, opacity: 0 }, {
                y: 0,
                opacity: 1,
                duration: 0.75,
                ease: "power2.out",
                scrollTrigger: { trigger: element, start: "top 88%", once: true },
            });
        });

        gsap.utils.toArray("[data-count-up]").forEach((element) => {
            const target = Number(element.getAttribute("data-count-up"));
            if (!Number.isFinite(target)) return;
            const value = { count: 0 };
            gsap.to(value, {
                count: target,
                duration: 1.1,
                ease: "power2.out",
                snap: { count: 1 },
                onUpdate: () => { element.textContent = String(value.count); },
                scrollTrigger: { trigger: element, start: "top 90%", once: true },
            });
        });
    }

    document.querySelectorAll(".card-lift, .opportunity-card, .listing-card").forEach((card) => {
        card.addEventListener("pointermove", (event) => {
            const bounds = card.getBoundingClientRect();
            const x = (event.clientX - bounds.left) / bounds.width - 0.5;
            const y = (event.clientY - bounds.top) / bounds.height - 0.5;
            card.style.setProperty("--tilt-x", `${-y * 2}deg`);
            card.style.setProperty("--tilt-y", `${x * 2}deg`);
        }, { passive: true });
        card.addEventListener("pointerleave", () => {
            card.style.setProperty("--tilt-x", "0deg");
            card.style.setProperty("--tilt-y", "0deg");
        }, { passive: true });
    });
}

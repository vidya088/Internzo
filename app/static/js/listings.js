/**
 * Client-side enhancements for the Catalogue & Listing Module.
 */
document.addEventListener("DOMContentLoaded", () => {
    const filterForm = document.getElementById("listings-filter-form");
    const typeSelect = document.getElementById("filter-type");

    if (filterForm) {
        // Strip empty inputs before submitting so the query URL stays clean
        filterForm.addEventListener("submit", (event) => {
            event.preventDefault();
            const params = new URLSearchParams();
            const fields = filterForm.querySelectorAll("input[name], select[name]");

            fields.forEach((field) => {
                const value = field.value.trim();
                if (value) {
                    params.set(field.name, value);
                }
            });

            const queryString = params.toString();
            const targetUrl = queryString
                ? `${filterForm.action}?${queryString}`
                : filterForm.action;

            window.location.assign(targetUrl);
        });

        // Apply filter immediately when the opportunity type dropdown changes
        if (typeSelect) {
            typeSelect.addEventListener("change", () => {
                filterForm.requestSubmit();
            });
        }
    }

    // Copy shareable link on the opportunity details page
    const copyButton = document.getElementById("copy-listing-link");
    if (copyButton) {
        copyButton.addEventListener("click", async () => {
            try {
                await navigator.clipboard.writeText(window.location.href);
                const originalText = copyButton.textContent;
                copyButton.textContent = "Link Copied!";
                setTimeout(() => {
                    copyButton.textContent = originalText;
                }, 1800);
            } catch {
                copyButton.textContent = "Copy Unavailable";
            }
        });
    }
});

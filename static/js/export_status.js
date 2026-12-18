(() => {
    const panel = document.getElementById("export-status");
    const refreshLink = document.getElementById("export-status-refresh");

    if (!panel || panel.dataset.active !== "true") {
        return;
    }

    const statusUrl = new URL(panel.dataset.statusUrl, window.location.href);
    statusUrl.searchParams.set("wait", "20");
    const initialStatus = panel.dataset.status;

    function showRefreshLink() {
        if (refreshLink) {
            refreshLink.classList.remove("d-none");
        }
    }

    async function fetchStatus() {
        const response = await fetch(statusUrl, {
            headers: { Accept: "application/json" },
            credentials: "same-origin",
        });
        const contentType = response.headers.get("Content-Type") || "";
        // A login redirect or an error page is not JSON; stop polling.
        if (!response.ok || !contentType.includes("application/json")) {
            throw new Error(`Unexpected status response: ${response.status}`);
        }
        return response.json();
    }

    async function poll() {
        // Each request waits on the server until the status changes or 20 seconds pass.
        for (;;) {
            let data;
            try {
                data = await fetchStatus();
            } catch (error) {
                showRefreshLink();
                return;
            }
            if (data.status !== initialStatus) {
                // The server renders the new state, including the download button.
                window.location.reload();
                return;
            }
        }
    }

    poll();
})();

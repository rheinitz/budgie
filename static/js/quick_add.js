(() => {
    const modalElement = document.getElementById("quick-add-modal");
    const form = document.getElementById("quick-add-form");
    const feedback = document.getElementById("quick-add-feedback");

    if (!modalElement || !form || !feedback) {
        return;
    }

    const dateField = form.elements.date;
    const typeField = form.elements.type;
    const amountField = form.elements.amount;
    const descriptionField = form.elements.description;
    const tagsField = form.elements.tags;
    const errorElement = document.getElementById("quick-add-error");
    const submitButton = document.getElementById("quick-add-submit");
    const fieldNames = ["date", "type", "amount", "description", "tags"];
    let lookupsLoaded = false;
    let lookupsLoading = false;

    function showError(message) {
        errorElement.textContent = message;
        errorElement.classList.remove("d-none");
    }

    function clearError() {
        errorElement.textContent = "";
        errorElement.classList.add("d-none");
    }

    function clearFieldErrors() {
        fieldNames.forEach((name) => {
            const field = form.elements[name];
            const feedbackElement = form.querySelector(`[data-error-for="${name}"]`);
            field.classList.remove("is-invalid");
            field.removeAttribute("aria-invalid");
            feedbackElement.textContent = "";
        });
    }

    function messageFromError(value) {
        if (Array.isArray(value)) {
            return value.map(messageFromError).filter(Boolean).join(" ");
        }
        if (value && typeof value === "object") {
            return Object.values(value).map(messageFromError).filter(Boolean).join(" ");
        }
        return value == null ? "" : String(value);
    }

    function showValidationErrors(errors) {
        clearFieldErrors();
        let hasTopLevelError = false;
        Object.entries(errors).forEach(([name, value]) => {
            const message = messageFromError(value);
            if (name === "non_field_errors" || name === "detail" || !fieldNames.includes(name)) {
                if (message) {
                    showError(message);
                    hasTopLevelError = true;
                }
                return;
            }
            const field = form.elements[name];
            const feedbackElement = form.querySelector(`[data-error-for="${name}"]`);
            field.classList.add("is-invalid");
            field.setAttribute("aria-invalid", "true");
            feedbackElement.textContent = message;
        });
        if (Object.keys(errors).length === 0) {
            showError("Please correct the highlighted fields and try again.");
            hasTopLevelError = true;
        }
        if (!hasTopLevelError) {
            clearError();
        }
    }

    function today() {
        const now = new Date();
        const month = String(now.getMonth() + 1).padStart(2, "0");
        const day = String(now.getDate()).padStart(2, "0");
        return `${now.getFullYear()}-${month}-${day}`;
    }

    function unpackList(data) {
        if (Array.isArray(data)) {
            return data;
        }
        if (data && Array.isArray(data.results)) {
            return data.results;
        }
        throw new Error("The lookup response was not a list.");
    }

    async function fetchLookup(url, label) {
        if (!url) {
            throw new Error(`${label} URL is not configured.`);
        }
        const response = await fetch(url, { credentials: "same-origin" });
        if (!response.ok) {
            throw new Error(`Could not load ${label.toLowerCase()} (${response.status}).`);
        }
        return unpackList(await response.json());
    }

    function fillTypes(types) {
        const categoryLabels = {
            income: "Income",
            expense: "Expenses",
            savings: "Savings",
            investments: "Investments",
        };
        const groups = new Map();
        types.forEach((type) => {
            const key = type.category || "other";
            if (!groups.has(key)) {
                const group = document.createElement("optgroup");
                group.label = type.category_label || categoryLabels[key] || "Other";
                groups.set(key, group);
            }
            const option = document.createElement("option");
            option.value = type.id;
            option.textContent = type.name;
            groups.get(key).append(option);
        });
        typeField.replaceChildren(new Option("Choose a type", ""));
        groups.forEach((group) => typeField.append(group));
    }

    function fillTags(tags) {
        tagsField.replaceChildren();
        tags.forEach((tag) => {
            const option = document.createElement("option");
            option.value = tag.id;
            option.textContent = tag.name;
            tagsField.append(option);
        });
    }

    async function loadLookups() {
        if (lookupsLoaded || lookupsLoading) {
            return;
        }
        lookupsLoading = true;
        clearError();
        const requests = await Promise.allSettled([
            fetchLookup(modalElement.dataset.typeUrl, "Types"),
            fetchLookup(modalElement.dataset.tagUrl, "Tags"),
        ]);
        const failures = [];
        if (requests[0].status === "fulfilled") {
            fillTypes(requests[0].value);
        } else {
            failures.push(requests[0].reason.message || "Could not load types.");
        }
        if (requests[1].status === "fulfilled") {
            fillTags(requests[1].value);
        } else {
            failures.push(requests[1].reason.message || "Could not load tags.");
        }
        lookupsLoaded = failures.length === 0;
        lookupsLoading = false;
        if (failures.length) {
            showError(`${failures.join(" ")} Reopen the dialog to try again.`);
        }
    }

    function csrfToken() {
        const input = form.querySelector('input[name="csrfmiddlewaretoken"]');
        if (input && input.value) {
            return input.value;
        }
        const cookie = document.cookie.split("; ").find((item) => item.startsWith("csrftoken="));
        return cookie ? decodeURIComponent(cookie.slice("csrftoken=".length)) : "";
    }

    async function responseData(response) {
        try {
            return await response.json();
        } catch (_error) {
            return {};
        }
    }

    function monthPathFor(dateString) {
        const [year, month] = dateString.split("-").map(Number);
        const baseUrl = new URL(modalElement.dataset.monthUrl, window.location.href);
        const segments = baseUrl.pathname.split("/").filter(Boolean);
        segments.splice(-2, 2, String(year), String(month));
        baseUrl.pathname = `/${segments.join("/")}/`;
        return { year, month, url: baseUrl.toString() };
    }

    function summaryUrlFor(year, month) {
        const value = modalElement.dataset.summaryUrl;
        if (!value) {
            throw new Error("The summary URL is not configured.");
        }
        const url = new URL(value, window.location.href);
        const segments = url.pathname.split("/").filter(Boolean);
        if (segments.length < 2) {
            throw new Error("The summary URL is invalid.");
        }
        segments.splice(-2, 2, String(year), String(month));
        url.pathname = `/${segments.join("/")}/`;
        return url.toString();
    }

    function formatMoney(value) {
        const match = String(value).trim().match(/^(-?)(\d+)(?:\.(\d+))?$/);
        if (!match) {
            throw new Error("The summary returned an invalid amount.");
        }
        const integer = match[2].replace(/\B(?=(\d{3})+(?!\d))/g, ",");
        const fraction = (match[3] || "").padEnd(2, "0").slice(0, 2);
        const symbol = modalElement.dataset.currencySymbol || "";
        return `${match[1]}${integer}.${fraction}${symbol ? ` ${symbol}` : ""}`;
    }

    function updateTotals(summary) {
        ["income", "expenses", "savings", "investments", "net"].forEach((name) => {
            const element = document.querySelector(`[data-total="${name}"]`);
            if (element) {
                element.textContent = formatMoney(summary[name]);
            }
        });
        const netElement = document.querySelector('[data-total="net"]');
        if (netElement) {
            netElement.classList.toggle("amount-negative", Number(summary.net) < 0);
        }
        const savingsRateElement = document.querySelector('[data-total="savings_rate"]');
        if (savingsRateElement) {
            savingsRateElement.textContent = summary.savings_rate == null
                ? "-"
                : `${summary.savings_rate}%`;
        }
        const income = Number(summary.income);
        ["expenses", "savings", "investments"].forEach((name) => {
            const bar = document.querySelector(`[data-share="${name}"]`);
            if (!bar) {
                return;
            }
            const amount = Number(summary[name]);
            const ratio = Number.isFinite(income) && income > 0 && Number.isFinite(amount)
                ? amount / income * 100 : 0;
            const lower = Math.floor(ratio);
            // Match Django's widthratio rounding, including ties to even.
            const percentage = ratio - lower === 0.5 && lower % 2 === 0
                ? lower : Math.round(ratio);
            bar.style.width = `${percentage}%`;
        });
    }

    async function refreshSummary(year, month) {
        const response = await fetch(summaryUrlFor(year, month), { credentials: "same-origin" });
        if (!response.ok) {
            throw new Error(`Totals could not be refreshed (${response.status}).`);
        }
        updateTotals(await response.json());
    }

    async function refreshTransactions() {
        const response = await fetch(window.location.href, {
            credentials: "same-origin",
            headers: { "X-Requested-With": "XMLHttpRequest" },
        });
        if (!response.ok) {
            throw new Error(`The transaction list could not be refreshed (${response.status}).`);
        }
        const refreshedPage = new DOMParser().parseFromString(await response.text(), "text/html");
        const freshContainer = refreshedPage.getElementById("month-transactions");
        const currentContainer = document.getElementById("month-transactions");
        if (!freshContainer || !currentContainer) {
            throw new Error("The refreshed transaction list was not found.");
        }
        currentContainer.replaceWith(freshContainer);
    }

    function showMonthSuccess(year, month, url) {
        const monthName = new Date(year, month - 1, 1).toLocaleDateString(undefined, {
            month: "long",
            year: "numeric",
        });
        const alert = document.createElement("div");
        alert.className = "alert alert-success";
        alert.setAttribute("role", "status");
        alert.append(document.createTextNode("Transaction added. "));
        const link = document.createElement("a");
        link.href = url;
        link.textContent = `View ${monthName}`;
        alert.append(link);
        feedback.replaceChildren(alert);
    }

    function showRefreshResult(failures) {
        const alert = document.createElement("div");
        alert.className = failures.length ? "alert alert-warning" : "alert alert-success";
        alert.setAttribute("role", failures.length ? "alert" : "status");
        alert.textContent = failures.length
            ? `Transaction added, but ${failures.join(" and ")}. Reload the page to see the latest data.`
            : "Transaction added.";
        feedback.replaceChildren(alert);
    }

    async function submitTransaction(event) {
        event.preventDefault();
        clearError();
        clearFieldErrors();

        if (!form.reportValidity()) {
            return;
        }
        if (!modalElement.dataset.transactionUrl) {
            showError("The transaction API URL is not configured.");
            return;
        }

        submitButton.disabled = true;
        const payload = {
            date: dateField.value,
            type: Number(typeField.value),
            amount: amountField.value,
            description: descriptionField.value,
            tags: Array.from(tagsField.selectedOptions, (option) => Number(option.value)),
        };

        try {
            const response = await fetch(modalElement.dataset.transactionUrl, {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": csrfToken(),
                },
                body: JSON.stringify(payload),
            });
            const data = await responseData(response);
            if (response.status === 400) {
                showValidationErrors(data);
                return;
            }
            if (response.status >= 500) {
                showError("The server could not add the transaction. Your entries have been kept.");
                return;
            }
            if (response.status !== 201) {
                showError(messageFromError(data.detail) || `The transaction could not be added (${response.status}).`);
                return;
            }

            const createdMonth = monthPathFor(payload.date);
            const shownYear = Number(modalElement.dataset.monthYear);
            const shownMonth = Number(modalElement.dataset.monthNumber);
            form.reset();
            clearFieldErrors();
            bootstrap.Modal.getOrCreateInstance(modalElement).hide();

            if (createdMonth.year !== shownYear || createdMonth.month !== shownMonth) {
                showMonthSuccess(createdMonth.year, createdMonth.month, createdMonth.url);
                return;
            }

            const refreshes = await Promise.allSettled([
                refreshSummary(createdMonth.year, createdMonth.month),
                refreshTransactions(),
            ]);
            const failures = [];
            if (refreshes[0].status === "rejected") {
                failures.push("the totals could not be refreshed");
            }
            if (refreshes[1].status === "rejected") {
                failures.push("the transaction list could not be refreshed");
            }
            showRefreshResult(failures);
        } catch (_error) {
            showError("A network error prevented the transaction from being added. Your entries have been kept.");
        } finally {
            submitButton.disabled = false;
        }
    }

    modalElement.addEventListener("show.bs.modal", () => {
        if (!dateField.value) {
            dateField.value = today();
        }
    });
    modalElement.addEventListener("shown.bs.modal", loadLookups);
    form.addEventListener("input", (event) => {
        const fieldName = event.target.name;
        if (fieldNames.includes(fieldName)) {
            event.target.classList.remove("is-invalid");
            event.target.removeAttribute("aria-invalid");
            form.querySelector(`[data-error-for="${fieldName}"]`).textContent = "";
        }
        clearError();
    });
    form.addEventListener("change", (event) => {
        const fieldName = event.target.name;
        if (fieldNames.includes(fieldName)) {
            event.target.classList.remove("is-invalid");
            event.target.removeAttribute("aria-invalid");
            form.querySelector(`[data-error-for="${fieldName}"]`).textContent = "";
        }
    });
    form.addEventListener("submit", submitTransaction);
})();

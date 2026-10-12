const TRANSACTION_KEY = "pallitharaTransaction";

function getTransactionData() {
    try {
        return JSON.parse(sessionStorage.getItem(TRANSACTION_KEY) || "{}");
    } catch (error) {
        console.error("Unable to read transaction data:", error);
        return {};
    }
}

function setTransactionData(data) {
    const current = getTransactionData();
    const merged = { ...current, ...data };
    const serialized = JSON.stringify(merged);
    sessionStorage.setItem(TRANSACTION_KEY, serialized);

    // Notify pages that are currently open so they can update immediately
    // without requiring a manual page refresh.
    window.dispatchEvent(new CustomEvent("pallitharaTransactionUpdated", {
        detail: merged
    }));

    return merged;
}

function clearTransactionData() {
    sessionStorage.removeItem(TRANSACTION_KEY);
    window.dispatchEvent(new CustomEvent("pallitharaTransactionUpdated", {
        detail: {}
    }));
}

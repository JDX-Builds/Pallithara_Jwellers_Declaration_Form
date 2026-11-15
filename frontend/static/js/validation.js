/**
 * Shared input validation for the Pallithara frontend.
 * Rules mirror the backend (app/models/schemas.py) so invalid data is stopped
 * in the browser before it can be saved or printed.
 */
window.PallitharaValidation = (function () {
    const MOBILE_RE = /^[6-9][0-9]{9}$/;
    const PAN_RE = /^[A-Z]{5}[0-9]{4}[A-Z]$/;
    const POSITIVE_NUMBER_RE = /^[0-9]+(\.[0-9]+)?$/;

    const D = [
        [0,1,2,3,4,5,6,7,8,9],[1,2,3,4,0,6,7,8,9,5],[2,3,4,0,1,7,8,9,5,6],
        [3,4,0,1,2,8,9,5,6,7],[4,0,1,2,3,9,5,6,7,8],[5,9,8,7,6,0,4,3,2,1],
        [6,5,9,8,7,1,0,4,3,2],[7,6,5,9,8,2,1,0,4,3],[8,7,6,5,9,3,2,1,0,4],
        [9,8,7,6,5,4,3,2,1,0]
    ];
    const P = [
        [0,1,2,3,4,5,6,7,8,9],[1,5,7,6,2,8,3,0,9,4],[5,8,0,3,7,9,6,1,4,2],
        [8,9,1,6,0,4,3,5,2,7],[9,4,5,3,1,2,6,8,7,0],[4,2,8,6,5,7,3,9,0,1],
        [2,7,9,3,8,0,6,4,1,5],[7,0,4,6,9,1,3,2,5,8]
    ];

    function verhoeffValid(digits) {
        let c = 0;
        const reversed = String(digits).split("").reverse();
        for (let i = 0; i < reversed.length; i++) {
            c = D[c][P[i % 8][Number(reversed[i])]];
        }
        return c === 0;
    }

    const digitsOnly = (value) => String(value ?? "").replace(/\D/g, "");

    /** Returns an error message, or "" when valid. Empty input is valid unless required. */
    function mobileError(value, required = false) {
        const v = String(value ?? "").replace(/[\s-]/g, "");
        if (!v) return required ? "Mobile number is required." : "";
        return MOBILE_RE.test(v) ? "" : "Mobile must be 10 digits starting with 6-9.";
    }

    function aadhaarError(value) {
        const v = String(value ?? "").replace(/[\s-]/g, "");
        if (!v) return "Aadhaar number is required.";
        if (!/^[2-9][0-9]{11}$/.test(v)) return "Aadhaar must be 12 digits and cannot start with 0 or 1.";
        if (!verhoeffValid(v)) return "Aadhaar number failed checksum. Check the digits.";
        return "";
    }

    function aadhaarLast4Error(value, fullAadhaar) {
        const v = String(value ?? "").trim();
        if (!/^[0-9]{4}$/.test(v)) return "Aadhaar last 4 digits must be exactly 4 digits.";
        const full = digitsOnly(fullAadhaar);
        if (full.length === 12 && full.slice(-4) !== v) {
            return "Aadhaar last 4 digits do not match the verified Aadhaar number.";
        }
        return "";
    }

    function panError(value) {
        const v = String(value ?? "").trim().toUpperCase();
        if (!v) return "";
        return PAN_RE.test(v) ? "" : "PAN must look like ABCDE1234F.";
    }

    function positiveNumberError(value, label, required = true) {
        const v = String(value ?? "").trim();
        if (!v) return required ? `${label} is required.` : "";
        if (!POSITIVE_NUMBER_RE.test(v)) return `${label} must be a positive number, e.g. 12.5.`;
        return Number(v) > 0 ? "" : `${label} must be greater than 0.`;
    }

    function netVsGrossError(net, gross) {
        const n = Number(net), g = Number(gross);
        if (String(net ?? "").trim() === "" || String(gross ?? "").trim() === "") return "";
        if (Number.isFinite(n) && Number.isFinite(g) && n > g) {
            return "Net weight cannot be greater than gross weight.";
        }
        return "";
    }

    /** Show an error on a field (native bubble) and focus it. */
    function flag(field, message) {
        if (!field) return;
        field.setCustomValidity(message);
        field.reportValidity();
        field.focus();
        field.addEventListener("input", () => field.setCustomValidity(""), { once: true });
    }

    /** Keep only digits as the user types (paste included), capped at maxLen. */
    function restrictToDigits(field, maxLen) {
        if (!field) return;
        field.addEventListener("input", () => {
            let v = field.value.replace(/\D/g, "");
            if (maxLen) v = v.slice(0, maxLen);
            if (v !== field.value) field.value = v;
        });
    }

    /** Keep only a positive decimal number (digits and one dot) as the user types. */
    function restrictToDecimal(field) {
        if (!field) return;
        field.addEventListener("input", () => {
            let v = field.value.replace(/[^0-9.]/g, "");
            const firstDot = v.indexOf(".");
            if (firstDot !== -1) v = v.slice(0, firstDot + 1) + v.slice(firstDot + 1).replace(/\./g, "");
            if (v !== field.value) field.value = v;
        });
    }

    return {
        digitsOnly, mobileError, aadhaarError, aadhaarLast4Error, panError,
        positiveNumberError, netVsGrossError, flag, restrictToDigits, restrictToDecimal
    };
})();

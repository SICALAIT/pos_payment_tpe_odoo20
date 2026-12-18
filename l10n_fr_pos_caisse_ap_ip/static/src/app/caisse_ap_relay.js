import { browser } from "@web/core/browser/browser";
import { getLNATargetAddressSpace, initLNA } from "@point_of_sale/app/utils/init_lna";

// Always longer than the delays of the relay itself, so that its answer ("the
// terminal does not answer") arrives before the browser gives up ("the relay
// does not answer"). Relay: 5 s for a test; 10 s to connect and 10 s to send
// before the answer delay for a payment.
const HELLO_TIMEOUT_MS = 5000;
const TEST_TIMEOUT_MS = 15000;
const SEND_MARGIN_MS = 25000;

/**
 * Warn when the browser blocks Local Network Access. Without HTTPS, Chrome
 * always answers "denied" even when the request is accepted: no warning then.
 */
export async function checkLocalNetworkAccess(
    notification,
    isSecureContext = window.isSecureContext
) {
    if (isSecureContext) {
        await initLNA(notification);
    }
}

/**
 * Error raised when the relay cannot be used.
 * `stage` is "unreachable" (network error, timeout, unreadable answer) or
 * "origin" (HTTP 403: the Odoo origin is not listed in relais_caisse_ap.ini).
 */
export class CaisseApRelayError extends Error {
    constructor(stage, message) {
        super(message);
        this.name = "CaisseApRelayError";
        this.stage = stage;
    }
}

/**
 * Client of the local Caisse-AP relay (relais_windows/relais_caisse_ap.py).
 *
 * `fetch` is used instead of `rpc()` because XMLHttpRequest cannot carry the
 * `targetAddressSpace` option required by Chromium Local Network Access.
 * This file must stay free of POS-only imports: it is also loaded in the backend.
 */
export class CaisseApRelay {
    constructor(baseUrl) {
        this.baseUrl = (baseUrl || "").trim().replace(/\/+$/, "");
    }

    async hello() {
        return this._request("GET", "/hello", undefined, HELLO_TIMEOUT_MS);
    }

    async send({ host, port, message, timeout }) {
        return this._request(
            "POST",
            "/caisse_ap/send",
            { host, port, message, timeout },
            timeout + SEND_MARGIN_MS
        );
    }

    async test({ host, port }) {
        return this._request("POST", "/caisse_ap/test", { host, port }, TEST_TIMEOUT_MS);
    }

    async _request(method, path, payload, timeoutMs) {
        const url = this.baseUrl + path;
        const options = {
            method,
            signal: AbortSignal.timeout(timeoutMs),
            targetAddressSpace: getLNATargetAddressSpace(url),
        };
        if (payload !== undefined) {
            options.headers = { "Content-Type": "application/json" };
            options.body = JSON.stringify(payload);
        }
        let response;
        try {
            response = await browser.fetch(url, options);
        } catch {
            throw new CaisseApRelayError("unreachable", "Caisse-AP relay unreachable");
        }
        if (response.status === 403) {
            throw new CaisseApRelayError("origin", "Origin not allowed by the Caisse-AP relay");
        }
        try {
            return await response.json();
        } catch {
            throw new CaisseApRelayError("unreachable", "Invalid answer from the Caisse-AP relay");
        }
    }
}

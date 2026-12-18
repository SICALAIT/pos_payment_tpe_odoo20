import { browser } from "@web/core/browser/browser";
import { getLNATargetAddressSpace } from "@point_of_sale/app/utils/init_lna";

const TIMEOUT_MS = 5000;

/**
 * Client of the hw_proxy HTTP/JSON-RPC API exposed by the payment terminal proxy.
 *
 * `fetch` is used instead of `rpc()` on purpose: `rpc()` relies on XMLHttpRequest,
 * which cannot carry the `targetAddressSpace` option required by Chromium
 * Local Network Access.
 */
export class OcaTerminalProxy {
    constructor(baseUrl, { useLna = false } = {}) {
        this.useLna = useLna;
        let url = (baseUrl || "").trim().replace(/\/+$/, "");
        if (url && useLna) {
            url = url.replace(/^https:/i, "http:");
        }
        this._url = url;
        this._nextId = 1;
    }

    get isConfigured() {
        return Boolean(this._url);
    }

    get url() {
        return this._url;
    }

    async message(name, params) {
        if (!this.isConfigured) {
            throw new Error("OCA payment terminal proxy URL is not configured");
        }
        let response;
        try {
            response = await browser.fetch(`${this._url}/hw_proxy/${name}`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    jsonrpc: "2.0",
                    method: "call",
                    params,
                    id: this._nextId++,
                }),
                signal: AbortSignal.timeout(TIMEOUT_MS),
                targetAddressSpace: this.useLna ? getLNATargetAddressSpace(this._url) : undefined,
            });
        } catch {
            throw new Error("Payment terminal proxy unreachable");
        }
        if (!response.ok) {
            throw new Error(`Payment terminal proxy error (HTTP ${response.status})`);
        }
        let json;
        try {
            json = await response.json();
        } catch {
            throw new Error("Payment terminal proxy returned an invalid response");
        }
        if (json.error) {
            const error = json.error;
            throw new Error(error.data?.message || error.message || "Payment terminal proxy error");
        }
        return json.result;
    }
}

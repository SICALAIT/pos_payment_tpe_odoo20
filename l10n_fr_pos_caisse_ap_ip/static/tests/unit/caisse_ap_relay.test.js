import { describe, expect, test } from "@odoo/hoot";
import { browser } from "@web/core/browser/browser";
import { patchWithCleanup } from "@web/../tests/web_test_helpers";
import {
    CaisseApRelay,
    CaisseApRelayError,
    checkLocalNetworkAccess,
} from "@l10n_fr_pos_caisse_ap_ip/app/caisse_ap_relay";

const mockFetch = (handler) => {
    const calls = [];
    patchWithCleanup(browser, {
        async fetch(url, options) {
            calls.push({ url, options });
            return handler(url, options);
        },
    });
    return calls;
};

describe("CaisseApRelay", () => {
    test("hello returns the parsed JSON", async () => {
        const calls = mockFetch(() => ({
            status: 200,
            json: async () => ({ ok: true, version: "1.0", origin_allowed: true }),
        }));
        const relay = new CaisseApRelay("http://localhost:8099/");

        const result = await relay.hello();

        expect(result.origin_allowed).toBe(true);
        expect(calls[0].url).toBe("http://localhost:8099/hello");
        expect(calls[0].options.method).toBe("GET");
    });

    test("send posts the JSON body", async () => {
        const calls = mockFetch(() => ({ status: 200, json: async () => ({ ok: true, answer: "AE01" }) }));
        const relay = new CaisseApRelay("http://localhost:8099");

        const result = await relay.send({ host: "h", port: 1, message: "CZ0300", timeout: 1000 });

        expect(result.answer).toBe("AE01");
        expect(calls[0].url).toBe("http://localhost:8099/caisse_ap/send");
        expect(JSON.parse(calls[0].options.body)).toEqual({
            host: "h",
            port: 1,
            message: "CZ0300",
            timeout: 1000,
        });
    });

    test("network error gives stage unreachable", async () => {
        mockFetch(() => {
            throw new TypeError("Failed to fetch");
        });
        const relay = new CaisseApRelay("http://localhost:8099");

        let error;
        try {
            await relay.test({ host: "h", port: 1 });
        } catch (e) {
            error = e;
        }

        expect(error).toBeInstanceOf(CaisseApRelayError);
        expect(error.stage).toBe("unreachable");
    });

    test("the browser waits longer than the relay", async () => {
        // Relay: 5 s for a test; 10 s to connect + 10 s to send before the
        // answer delay for a payment. Giving up earlier gives a wrong diagnosis.
        const delays = [];
        patchWithCleanup(AbortSignal, {
            timeout(delay) {
                delays.push(delay);
                return new AbortController().signal;
            },
        });
        mockFetch(() => ({ status: 200, json: async () => ({ ok: true }) }));
        const relay = new CaisseApRelay("http://localhost:8099");

        await relay.test({ host: "h", port: 1 });
        await relay.send({ host: "h", port: 1, message: "CZ0300", timeout: 180000 });

        expect(delays[0]).toBeGreaterThan(5000);
        expect(delays[1]).toBeGreaterThan(200000);
    });

    test("no permission warning on a page without HTTPS", async () => {
        // Chrome always answers "denied" there, even when the request works.
        const added = [];
        const notification = { add: (message) => added.push(message) };
        patchWithCleanup(navigator.permissions, {
            query: async () => ({ state: "denied" }),
        });

        await checkLocalNetworkAccess(notification, false);
        expect(added).toHaveLength(0);

        await checkLocalNetworkAccess(notification, true);
        expect(added).toHaveLength(1);
    });

    test("HTTP 403 gives stage origin", async () => {
        mockFetch(() => ({ status: 403, json: async () => ({}) }));
        const relay = new CaisseApRelay("http://localhost:8099");

        let error;
        try {
            await relay.test({ host: "h", port: 1 });
        } catch (e) {
            error = e;
        }

        expect(error.stage).toBe("origin");
    });
});

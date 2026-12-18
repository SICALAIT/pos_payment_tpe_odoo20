import { advanceTime, beforeEach, describe, expect, test, waitUntil } from "@odoo/hoot";
import { getFilledOrder, setupPosEnv } from "@point_of_sale/../tests/unit/utils";
import { definePosModels } from "@point_of_sale/../tests/unit/data/generate_model_definitions";
import { browser } from "@web/core/browser/browser";
import { patchWithCleanup } from "@web/../tests/web_test_helpers";
import { PaymentCaisseAPIP } from "@l10n_fr_pos_caisse_ap_ip/app/payment_caisse_ap_ip";

definePosModels();

const SUCCESS = {
    payment_status: "success",
    card_type: "CB - VISA",
    transaction_id: "TX42",
    ticket: "Card type: VISA",
};

let lastError = null;
let errorCount = 0;
let events = [];
let fetchCalls = [];
let handlers = {};
let fetchHandler = null;

const jsonResponse = (body, status = 200) => ({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
});

beforeEach(() => {
    lastError = null;
    errorCount = 0;
    events = [];
    fetchCalls = [];
    handlers = {};
    fetchHandler = (url) => {
        if (url.endsWith("/hello")) {
            return jsonResponse({ ok: true, version: "1.0", origin_allowed: true });
        }
        throw new Error(`Unexpected fetch ${url}`);
    };
    patchWithCleanup(PaymentCaisseAPIP.prototype, {
        _showError(msg) {
            lastError = msg;
            errorCount++;
        },
    });
});

const setup = async (transport) => {
    const store = await setupPosEnv();
    const order = await getFilledOrder(store);
    const paymentMethod = store.models["pos.payment.method"].find(
        (pm) =>
            pm.payment_provider === "fr-caisse_ap_ip" &&
            pm.fr_caisse_ap_ip_transport === transport
    );
    const terminal = paymentMethod.payment_interface;
    // Patched once the POS is loaded: setupPosEnv needs the real fetch.
    const realFetch = browser.fetch;
    patchWithCleanup(browser, {
        async fetch(url, options) {
            if (!url.startsWith(RELAY_URL)) {
                return realFetch(...arguments);
            }
            fetchCalls.push({ url, options });
            events.push(`fetch ${url}`);
            return fetchHandler(url, options);
        },
    });
    const record = (name) => async (model, method, args) => {
        events.push(method);
        const handler = handlers[method];
        if (!handler) {
            throw new Error(`Unexpected ${name} ${method}`);
        }
        return handler(args);
    };
    patchWithCleanup(store.data, { call: record("call"), silentCall: record("silentCall") });
    const line = order.addPaymentline(paymentMethod).data;
    return { store, order, terminal, line };
};

const trackSettled = (promise) => {
    const state = { settled: false };
    promise.then(
        () => (state.settled = true),
        () => (state.settled = true)
    );
    return state;
};

const RELAY_URL = "http://localhost:8099";
const PREPARED = { message: "CZ0300", host: "172.17.240.136", port: 8888, timeout: 180000 };

describe("PaymentCaisseAPIP, transport server", () => {
    test("success", async () => {
        const { terminal, line } = await setup("server");
        expect(terminal).toBeInstanceOf(PaymentCaisseAPIP);
        let sent = null;
        handlers.fr_caisse_ap_ip_send_payment = ([data]) => {
            sent = data;
            return SUCCESS;
        };

        const result = await terminal.sendPaymentRequest(line);

        expect(result).toBe(true);
        expect(line.transaction_id).toBe("TX42");
        expect(line.ticket).toBe("Card type: VISA");
        expect(line.card_type).toBe("CB - VISA");
        expect(sent.payment_id).toBe(line.uuid);
        expect(sent.timeout).toBe(180000);
        expect(sent.amount).toBe(line.amount);
        expect(fetchCalls.length).toBe(0);
    });

    test("unknown leaves the promise pending and forces done", async () => {
        const { terminal, line } = await setup("server");
        handlers.fr_caisse_ap_ip_send_payment = () => ({
            payment_status: "unknown",
            error_message: "No answer",
        });

        const state = trackSettled(terminal.sendPaymentRequest(line));
        await advanceTime(1000);

        expect(state.settled).toBe(false);
        expect(line.getPaymentStatus()).toBe("force_done");
        expect(errorCount).toBe(1);
    });

    test("failed silentCall is treated as unknown", async () => {
        const { terminal, line } = await setup("server");
        handlers.fr_caisse_ap_ip_send_payment = () => false;

        const state = trackSettled(terminal.sendPaymentRequest(line));
        await advanceTime(1000);

        expect(state.settled).toBe(false);
        expect(line.getPaymentStatus()).toBe("force_done");
    });

    test("failure returns false with the message", async () => {
        const { terminal, line } = await setup("server");
        handlers.fr_caisse_ap_ip_send_payment = () => ({
            payment_status: "failure",
            error_message: "Declined",
        });

        expect(await terminal.sendPaymentRequest(line)).toBe(false);
        expect(lastError).toBe("Declined");
    });

    test("cancel shows a dialog and returns true", async () => {
        const { terminal, line } = await setup("server");
        expect(await terminal.sendPaymentCancel(line)).toBe(true);
        expect(errorCount).toBe(1);
    });

    test("force done during the server call keeps done and ignores the answer", async () => {
        const { terminal, line } = await setup("server");
        let resolveCall;
        handlers.fr_caisse_ap_ip_send_payment = () =>
            new Promise((resolve) => (resolveCall = resolve));

        const result = terminal.sendPaymentRequest(line);
        const state = trackSettled(result);
        await waitUntil(() => events.includes("fr_caisse_ap_ip_send_payment"));
        line.setPaymentStatus("done");
        resolveCall(SUCCESS);
        await advanceTime(1000);

        expect(state.settled).toBe(false);
        expect(line.getPaymentStatus()).toBe("done");
        expect(line.transaction_id).not.toBe("TX42");
        expect(errorCount).toBe(0);
    });

    test("success after cancel is reported and not written to the line", async () => {
        const { terminal, line } = await setup("server");
        let resolveCall;
        handlers.fr_caisse_ap_ip_send_payment = () =>
            new Promise((resolve) => (resolveCall = resolve));

        const result = terminal.sendPaymentRequest(line);
        await waitUntil(() => events.includes("fr_caisse_ap_ip_send_payment"));
        line.setPaymentStatus("retry");
        resolveCall(SUCCESS);

        expect(await result).toBe(false);
        expect(line.getPaymentStatus()).toBe("retry");
        expect(line.transaction_id).not.toBe("TX42");
        expect(errorCount).toBe(1);
        expect(lastError).toMatch(/accepted the payment after/);
    });
});

describe("PaymentCaisseAPIP, transport relay", () => {
    test("success: hello, prepare_request, send, process_answer", async () => {
        const { terminal, line } = await setup("relay");
        handlers.fr_caisse_ap_ip_prepare_request = () => PREPARED;
        handlers.fr_caisse_ap_ip_process_answer = () => SUCCESS;
        fetchHandler = (url) =>
            url.endsWith("/hello")
                ? jsonResponse({ ok: true, version: "1.0", origin_allowed: true })
                : jsonResponse({ ok: true, answer: "AE01" });

        const result = await terminal.sendPaymentRequest(line);

        expect(result).toBe(true);
        expect(events).toEqual([
            "fetch http://localhost:8099/hello",
            "fr_caisse_ap_ip_prepare_request",
            "fetch http://localhost:8099/caisse_ap/send",
            "fr_caisse_ap_ip_process_answer",
        ]);
        const body = JSON.parse(fetchCalls[1].options.body);
        expect(body.host).toBe("172.17.240.136");
        expect(body.port).toBe(8888);
        expect(body.message).toBe("CZ0300");
        expect(line.transaction_id).toBe("TX42");
    });

    test("relay unreachable: simple error, nothing sent", async () => {
        const { terminal, line } = await setup("relay");
        fetchHandler = () => {
            throw new TypeError("Failed to fetch");
        };

        expect(await terminal.sendPaymentRequest(line)).toBe(false);
        expect(errorCount).toBe(1);
        expect(events).toEqual(["fetch http://localhost:8099/hello"]);
    });

    test("force done during the relay hello stops before preparing", async () => {
        const { terminal, line } = await setup("relay");
        let resolveHello;
        fetchHandler = () => new Promise((resolve) => (resolveHello = resolve));

        const result = terminal.sendPaymentRequest(line);
        const state = trackSettled(result);
        await waitUntil(() => fetchCalls.length === 1);
        line.setPaymentStatus("done");
        resolveHello(jsonResponse({ ok: true, version: "1.0", origin_allowed: true }));
        await advanceTime(1000);

        expect(state.settled).toBe(false);
        expect(events).toEqual(["fetch http://localhost:8099/hello"]);
        expect(line.getPaymentStatus()).toBe("done");
        expect(errorCount).toBe(0);
    });

    test("origin not allowed: error names the ini setting, nothing sent", async () => {
        const { terminal, line } = await setup("relay");
        fetchHandler = () => jsonResponse({ ok: true, version: "1.0", origin_allowed: false });

        expect(await terminal.sendPaymentRequest(line)).toBe(false);
        expect(lastError).toInclude("RelaisCaisseAP-Setup.exe");
        expect(lastError).toInclude(window.location.origin);
        expect(events).toEqual(["fetch http://localhost:8099/hello"]);
    });

    test("exchange error after sending is unknown", async () => {
        const { terminal, line } = await setup("relay");
        handlers.fr_caisse_ap_ip_prepare_request = () => PREPARED;
        fetchHandler = (url) =>
            url.endsWith("/hello")
                ? jsonResponse({ ok: true, version: "1.0", origin_allowed: true })
                : jsonResponse({ ok: false, stage: "exchange", error: "timeout" });

        const state = trackSettled(terminal.sendPaymentRequest(line));
        await advanceTime(1000);

        expect(state.settled).toBe(false);
        expect(line.getPaymentStatus()).toBe("force_done");
        expect(events).not.toInclude("fr_caisse_ap_ip_process_answer");
    });

    test("relay busy (connect stage) returns false", async () => {
        const { terminal, line } = await setup("relay");
        handlers.fr_caisse_ap_ip_prepare_request = () => PREPARED;
        fetchHandler = (url) =>
            url.endsWith("/hello")
                ? jsonResponse({ ok: true, version: "1.0", origin_allowed: true })
                : jsonResponse({ ok: false, stage: "connect", error: "busy" });

        expect(await terminal.sendPaymentRequest(line)).toBe(false);
        expect(errorCount).toBe(1);
        expect(events).not.toInclude("fr_caisse_ap_ip_process_answer");
    });

    test("prepare_request issue returns false without sending", async () => {
        const { terminal, line } = await setup("relay");
        handlers.fr_caisse_ap_ip_prepare_request = () => ({
            payment_status: "issue",
            error_message: "Amount is zero",
        });

        expect(await terminal.sendPaymentRequest(line)).toBe(false);
        expect(lastError).toBe("Amount is zero");
        expect(events).not.toInclude("fetch http://localhost:8099/caisse_ap/send");
    });
});

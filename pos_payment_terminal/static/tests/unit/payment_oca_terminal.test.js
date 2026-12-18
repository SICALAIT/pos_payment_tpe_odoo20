import { advanceTime, beforeEach, describe, expect, test, waitUntil } from "@odoo/hoot";
import { getFilledOrder, setupPosEnv } from "@point_of_sale/../tests/unit/utils";
import { definePosModels } from "@point_of_sale/../tests/unit/data/generate_model_definitions";
import { patchWithCleanup } from "@web/../tests/web_test_helpers";
import { OcaTerminalProxy } from "@pos_payment_terminal/app/oca_terminal_proxy";
import { OCAPaymentTerminal } from "@pos_payment_terminal/app/payment_oca_terminal";

definePosModels();

const PENDING_STATUS = {
    drv: {
        is_terminal: true,
        transactions: { a: { transaction_id: "TX1", success: null, status: "pending" } },
    },
};
const SUCCESS_STATUS = {
    drv: {
        is_terminal: true,
        transactions: { a: { transaction_id: "TX1", success: true, status: "ok" } },
    },
};

let lastError = null;
let errorCount = 0;
let calls = [];
let handlers = {};
let notifications = [];

beforeEach(() => {
    lastError = null;
    errorCount = 0;
    calls = [];
    handlers = {};
    notifications = [];
    patchWithCleanup(OCAPaymentTerminal.prototype, {
        _showError(msg) {
            lastError = msg;
            errorCount++;
        },
    });
    patchWithCleanup(OcaTerminalProxy.prototype, {
        async message(name, params) {
            calls.push({ name, params });
            const handler = handlers[name];
            if (!handler) {
                throw new Error(`Unexpected proxy call: ${name}`);
            }
            return handler(params, calls.filter((c) => c.name === name).length);
        },
    });
});

const setupTerminal = async () => {
    const store = await setupPosEnv();
    const order = await getFilledOrder(store);
    const paymentMethod = store.models["pos.payment.method"].find(
        (pm) => pm.payment_provider === "oca_payment_terminal"
    );
    const terminal = paymentMethod.payment_interface;
    patchWithCleanup(terminal.notification, {
        add(message, options) {
            notifications.push({ message, options });
            return () => {};
        },
    });
    const line = order.addPaymentline(paymentMethod).data;
    return { store, order, terminal, paymentMethod, line };
};

const statusCalls = () => calls.filter((c) => c.name === "status_json").length;

/**
 * Starts a request whose start call returns a pending transaction TX1.
 * The pending request promise is wrapped: returning it directly from an async
 * function would make the caller await the whole payment.
 */
const startPolling = async (terminal, line) => {
    handlers.payment_terminal_transaction_start = () => ({ transaction_id: "TX1", success: null });
    const result = terminal.sendPaymentRequest(line);
    await waitUntil(() => line.getPaymentStatus() === "waitingCard");
    return { result };
};

/** Tracks whether `promise` settles: a forced-done request must stay pending. */
const trackSettled = (promise) => {
    const state = { settled: false };
    promise.then(
        () => (state.settled = true),
        () => (state.settled = true)
    );
    return state;
};

describe("OCAPaymentTerminal", () => {
    test("sends payment data", async () => {
        const { store, terminal, line } = await setupTerminal();
        expect(terminal).toBeInstanceOf(OCAPaymentTerminal);
        let paymentInfo = null;
        handlers.payment_terminal_transaction_start = (params) => {
            paymentInfo = JSON.parse(params.payment_info);
            return true;
        };

        const result = await terminal.sendPaymentRequest(line);

        expect(result).toBe(true);
        expect(calls.map((c) => c.name)).toEqual(["payment_terminal_transaction_start"]);
        expect(paymentInfo).toMatchObject({
            amount: line.amount,
            currency_iso: store.currency.name,
            payment_mode: "card",
            payment_id: line.uuid,
            terminal_id: "T1",
        });
        expect(paymentInfo.order_id).toMatch(/^[^\s-]+$/);
        expect(lastError).toBe(null);
    });

    test("negative amount is refused without proxy call", async () => {
        const { terminal, line } = await setupTerminal();
        line.setAmount(-5);

        const result = await terminal.sendPaymentRequest(line);

        expect(result).toBe(false);
        expect(lastError).not.toBe(null);
        expect(calls.length).toBe(0);
    });

    test("proxy unreachable returns false", async () => {
        const { terminal, line } = await setupTerminal();
        handlers.payment_terminal_transaction_start = () => {
            throw new Error("Payment terminal proxy unreachable");
        };

        const result = await terminal.sendPaymentRequest(line);

        expect(result).toBe(false);
        expect(lastError).not.toBe(null);
        expect(Object.keys(terminal._pollTimers)).toEqual([]);
    });

    test("polling resolves with transaction success", async () => {
        const { terminal, line } = await setupTerminal();
        handlers.status_json = () => SUCCESS_STATUS;

        const { result } = await startPolling(terminal, line);
        await advanceTime(1000);

        await expect(result).resolves.toBe(true);
        expect(line.transaction_id).toBe("TX1");
        expect(calls.find((c) => c.name === "status_json").params).toEqual({ terminal_id: "T1" });
        expect(Object.keys(terminal._pollTimers)).toEqual([]);
        expect(lastError).toBe(null);
    });

    test("polling survives a status error then resolves", async () => {
        const { terminal, line } = await setupTerminal();
        handlers.status_json = (params, count) => {
            if (count === 1) {
                throw new Error("Payment terminal proxy unreachable");
            }
            return SUCCESS_STATUS;
        };

        const { result } = await startPolling(terminal, line);
        await advanceTime(1000);
        expect(lastError).not.toBe(null);
        expect(line.getPaymentStatus()).toBe("waitingCard");
        await advanceTime(1000);

        await expect(result).resolves.toBe(true);
        expect(errorCount).toBe(1);
        expect(statusCalls()).toBe(2);
        expect(Object.keys(terminal._pollTimers)).toEqual([]);
    });

    test("cancel stops polling", async () => {
        const { terminal, line } = await setupTerminal();
        handlers.status_json = () => PENDING_STATUS;

        const { result } = await startPolling(terminal, line);
        await advanceTime(1000);
        expect(statusCalls()).toBe(1);

        expect(await terminal.sendPaymentCancel(line)).toBe(true);

        await expect(result).resolves.toBe(false);
        expect(line.getPaymentStatus()).toBe("retry");
        await advanceTime(3000);
        expect(statusCalls()).toBe(1);
        expect(Object.keys(terminal._pollTimers)).toEqual([]);
        // The protocol has no cancel request: the cashier must cancel on the terminal.
        expect(notifications.length).toBe(1);
        expect(notifications[0].message).toMatch(/red button/);
        expect(notifications[0].options).toMatchObject({ type: "warning", sticky: true });
    });

    test("force done during polling stops polling and leaves the request pending", async () => {
        const { terminal, line } = await setupTerminal();
        handlers.status_json = () => PENDING_STATUS;

        const { result } = await startPolling(terminal, line);
        const request = trackSettled(result);
        await advanceTime(1000);
        const callsBefore = statusCalls();

        line.setPaymentStatus("done");
        await advanceTime(3000);

        expect(request.settled).toBe(false);
        expect(line.getPaymentStatus()).toBe("done");
        expect(statusCalls()).toBe(callsBefore);
        expect(Object.keys(terminal._pollTimers)).toEqual([]);
        expect(Object.keys(terminal._pollResolvers)).toEqual([]);
    });

    test("force done while a status request is in flight ignores its answer", async () => {
        const { terminal, line } = await setupTerminal();
        let resolveStatus;
        handlers.status_json = () => new Promise((resolve) => (resolveStatus = resolve));

        const { result } = await startPolling(terminal, line);
        const request = trackSettled(result);
        await advanceTime(1000);
        expect(statusCalls()).toBe(1);

        line.setPaymentStatus("done");
        resolveStatus(SUCCESS_STATUS);
        await advanceTime(3000);

        expect(request.settled).toBe(false);
        expect(line.getPaymentStatus()).toBe("done");
        expect(statusCalls()).toBe(1);
        expect(Object.keys(terminal._pollTimers)).toEqual([]);
    });

    test("line.pay() forced done does not validate the order a second time", async () => {
        const { store, terminal, line } = await setupTerminal();
        handlers.payment_terminal_transaction_start = () => ({
            transaction_id: "TX1",
            success: null,
        });
        handlers.status_json = () => PENDING_STATUS;
        let autoValidations = 0;
        patchWithCleanup(store, {
            async autoValidateOrder() {
                autoValidations++;
            },
        });

        // Same chain as PaymentScreen.sendPaymentRequest.
        const paid = line.pay().then(async (isPaymentSuccessful) => {
            if (isPaymentSuccessful) {
                await store.autoValidateOrder();
            }
        });
        const payment = trackSettled(paid);
        await waitUntil(() => line.getPaymentStatus() === "waitingCard");
        await advanceTime(1000);
        const callsBefore = statusCalls();

        // Same as PaymentScreen.sendForceDone.
        line.forceDone();
        await store.autoValidateOrder();
        await advanceTime(5000);

        expect(payment.settled).toBe(false);
        expect(autoValidations).toBe(1);
        expect(line.getPaymentStatus()).toBe("done");
        expect(statusCalls()).toBe(callsBefore);
        expect(Object.keys(terminal._pollTimers)).toEqual([]);
    });

    test("force done during the start call keeps done and does not poll", async () => {
        const { terminal, line } = await setupTerminal();
        let resolveStart;
        const startResponse = new Promise((resolve) => (resolveStart = resolve));
        handlers.payment_terminal_transaction_start = () => startResponse;
        handlers.status_json = () => PENDING_STATUS;
        line.setPaymentStatus("waiting");

        const result = terminal.sendPaymentRequest(line);
        await waitUntil(() => calls.length === 1);
        line.setPaymentStatus("done");
        resolveStart({ transaction_id: "TX1", success: null });

        const request = trackSettled(result);
        await advanceTime(3000);
        expect(request.settled).toBe(false);
        expect(line.getPaymentStatus()).toBe("done");
        expect(statusCalls()).toBe(0);
        expect(Object.keys(terminal._pollTimers)).toEqual([]);
    });

    test("force done while the start call fails keeps done without error", async () => {
        const { terminal, line } = await setupTerminal();
        let rejectStart;
        handlers.payment_terminal_transaction_start = () =>
            new Promise((resolve, reject) => (rejectStart = reject));
        line.setPaymentStatus("waiting");

        const result = terminal.sendPaymentRequest(line);
        const request = trackSettled(result);
        await waitUntil(() => calls.length === 1);
        line.setPaymentStatus("done");
        rejectStart(new Error("Payment terminal proxy unreachable"));
        await advanceTime(3000);

        expect(request.settled).toBe(false);
        expect(line.getPaymentStatus()).toBe("done");
        expect(lastError).toBe(null);
        expect(statusCalls()).toBe(0);
    });

    test("retry after cancel is not stopped by a stale status answer", async () => {
        const { terminal, line } = await setupTerminal();
        let resolveStale;
        handlers.status_json = (params, count) => {
            if (count === 1) {
                return new Promise((resolve) => (resolveStale = resolve));
            }
            return PENDING_STATUS;
        };

        const first = await startPolling(terminal, line);
        await advanceTime(1000);
        expect(statusCalls()).toBe(1);
        await terminal.sendPaymentCancel(line);
        await expect(first.result).resolves.toBe(false);

        // "Retry" goes through line.pay(), which sets the line waiting first.
        line.setPaymentStatus("waiting");
        const second = await startPolling(terminal, line);
        const request = trackSettled(second.result);
        await advanceTime(1000);
        expect(statusCalls()).toBe(2);
        // The answer to the first, cancelled polling arrives late.
        resolveStale(SUCCESS_STATUS);
        await advanceTime(1000);

        expect(request.settled).toBe(false);
        expect(line.getPaymentStatus()).toBe("waitingCard");
        expect(Object.keys(terminal._pollTimers)).toEqual([line.uuid]);
        expect(statusCalls()).toBe(3);

        handlers.status_json = () => SUCCESS_STATUS;
        await advanceTime(1000);
        await expect(second.result).resolves.toBe(true);
        expect(Object.keys(terminal._pollTimers)).toEqual([]);
    });

    test("refunds are not supported", async () => {
        const { terminal } = await setupTerminal();
        expect(terminal.supports_refunds).toBe(false);
    });

    test("LNA state is reported to the POS menu", async () => {
        const { store, paymentMethod } = await setupTerminal();
        store.config.oca_payment_terminal_use_lna = true;
        store.lnaState = { type: "info", message: "not configured" };

        // The hoot browser has no "local-network-access" permission: initLNA
        // reports it through its callback, as on a non-LNA browser.
        new OCAPaymentTerminal(store, paymentMethod);

        await waitUntil(() => store.lnaState.type !== "info");
        expect(store.lnaState.type).toBe("danger");
        expect(store.lnaState.message).not.toBe("not configured");
    });
});

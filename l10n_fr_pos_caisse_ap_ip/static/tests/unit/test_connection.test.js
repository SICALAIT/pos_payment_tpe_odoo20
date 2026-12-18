import { beforeEach, expect, test } from "@odoo/hoot";
import { mountWithCleanup, patchWithCleanup } from "@web/../tests/web_test_helpers";
import { definePosModels } from "@point_of_sale/../tests/unit/data/generate_model_definitions";
import { setupPosEnv } from "@point_of_sale/../tests/unit/utils";
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import {
    CaisseApTestConnection,
    CaisseApTestConnectionWidget,
} from "@l10n_fr_pos_caisse_ap_ip/backend/test_connection/test_connection";

definePosModels();

const BASE_DATA = {
    fr_caisse_ap_ip_transport: "server",
    fr_caisse_ap_ip_address: "172.17.240.136",
    fr_caisse_ap_ip_port: 8888,
    fr_caisse_ap_ip_relay_url: "http://localhost:8099",
};

const jsonResponse = (body, status = 200) => ({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
});

let notifications;
let ormCalls;
let fetchCalls;
let ormHandler;
let fetchHandler;

beforeEach(() => {
    notifications = [];
    ormCalls = [];
    fetchCalls = [];
    ormHandler = () => {
        throw new Error("Unexpected orm.call");
    };
    fetchHandler = () => {
        throw new Error("Unexpected fetch");
    };
});

const setupWidget = async (data = {}) => {
    await setupPosEnv();
    const record = {
        resId: 91,
        data: { ...BASE_DATA, ...data },
        saved: false,
        async save() {
            this.saved = true;
        },
    };
    const widget = await mountWithCleanup(CaisseApTestConnection, { props: { record } });
    patchWithCleanup(widget.notification, {
        add(message, options = {}) {
            notifications.push({ message, type: options.type });
        },
    });
    patchWithCleanup(widget.orm, {
        async call(model, method, args) {
            ormCalls.push({ model, method, args });
            return ormHandler(model, method, args);
        },
    });
    patchWithCleanup(browser, {
        async fetch(url, options) {
            fetchCalls.push({ url, options });
            return fetchHandler(url, options);
        },
    });
    return { widget, record };
};

const hasNotification = (type, text) =>
    notifications.some((n) => n.type === type && n.message.includes(text));

test("widget is registered and renders a Test connection button", async () => {
    expect(registry.category("view_widgets").get("caisse_ap_test_connection")).toBe(
        CaisseApTestConnectionWidget
    );
    await setupWidget();
    expect(".o_caisse_ap_test_connection").toHaveText("Test connection");
});

test("server transport: success notification after saving the record", async () => {
    const { widget, record } = await setupWidget();
    ormHandler = async () => ({
        ok: true,
        message: "Connection to 172.17.240.136 port 8888 succeeded.",
    });

    await widget.onClick();

    expect(record.saved).toBe(true);
    expect(ormCalls).toHaveLength(1);
    expect(ormCalls[0].model).toBe("pos.payment.method");
    expect(ormCalls[0].method).toBe("fr_caisse_ap_ip_test_connection");
    expect(ormCalls[0].args).toEqual([[91]]);
    expect(fetchCalls).toHaveLength(0);
    expect(notifications).toHaveLength(1);
    expect(hasNotification("success", "succeeded")).toBe(true);
});

test("server transport: failure notification", async () => {
    const { widget } = await setupWidget();
    ormHandler = async () => ({
        ok: false,
        message: "Cannot reach 172.17.240.136 port 8888 from the Odoo server.",
    });

    await widget.onClick();

    expect(hasNotification("warning", "Cannot reach 172.17.240.136")).toBe(true);
});

test("relay transport: unreachable relay gives a warning, no terminal call", async () => {
    const { widget } = await setupWidget({ fr_caisse_ap_ip_transport: "relay" });
    fetchHandler = () => {
        throw new TypeError("Failed to fetch");
    };

    await widget.onClick();

    expect(ormCalls).toHaveLength(0);
    expect(
        notifications.some(
            (n) =>
                n.type === "warning" &&
                n.message.includes("does not answer on this computer") &&
                n.message.includes("http://localhost:8099")
        )
    ).toBe(true);
});

test("relay transport: disallowed Odoo origin is explained", async () => {
    const { widget } = await setupWidget({ fr_caisse_ap_ip_transport: "relay" });
    fetchHandler = () => jsonResponse({ ok: true, version: "1.0", origin_allowed: false });

    await widget.onClick();

    expect(fetchCalls).toHaveLength(1);
    expect(fetchCalls[0].url).toBe("http://localhost:8099/hello");
    expect(
        notifications.some(
            (n) =>
                n.type === "warning" &&
                n.message.includes("refuses this Odoo address") &&
                n.message.includes(window.location.origin)
        )
    ).toBe(true);
});

test("relay transport: relay OK but terminal unreachable gives a warning", async () => {
    const { widget } = await setupWidget({ fr_caisse_ap_ip_transport: "relay" });
    fetchHandler = (url) => {
        if (url.endsWith("/hello")) {
            return jsonResponse({ ok: true, version: "1.0", origin_allowed: true });
        }
        if (url.endsWith("/caisse_ap/test")) {
            return jsonResponse({ ok: false, message: "Connection refused" });
        }
        throw new Error(`Unexpected fetch ${url}`);
    };

    await widget.onClick();

    expect(hasNotification("warning", "Relay OK, but the payment terminal 172.17.240.136:8888")).toBe(
        true
    );
    expect(hasNotification("warning", "Connection refused")).toBe(true);
});

test("relay transport: success when relay and terminal answer", async () => {
    const { widget } = await setupWidget({ fr_caisse_ap_ip_transport: "relay" });
    fetchHandler = (url) => {
        if (url.endsWith("/hello")) {
            return jsonResponse({ ok: true, version: "1.0", origin_allowed: true });
        }
        if (url.endsWith("/caisse_ap/test")) {
            return jsonResponse({ ok: true, message: "reachable" });
        }
        throw new Error(`Unexpected fetch ${url}`);
    };

    await widget.onClick();

    expect(hasNotification("success", "Relay OK and payment terminal 172.17.240.136:8888 reachable")).toBe(
        true
    );
    const testCall = fetchCalls.find((call) => call.url.endsWith("/caisse_ap/test"));
    expect(JSON.parse(testCall.options.body)).toEqual({
        host: "172.17.240.136",
        port: 8888,
    });
});

test("missing address: warning and no network call", async () => {
    const { widget } = await setupWidget({ fr_caisse_ap_ip_address: "" });

    await widget.onClick();

    expect(ormCalls).toHaveLength(0);
    expect(fetchCalls).toHaveLength(0);
    expect(hasNotification("warning", "Enter the address and the port first")).toBe(true);
});

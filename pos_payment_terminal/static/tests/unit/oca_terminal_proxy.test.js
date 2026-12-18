import { describe, expect, mockFetch, test } from "@odoo/hoot";
import { OcaTerminalProxy } from "@pos_payment_terminal/app/oca_terminal_proxy";

const mockProxy = (response = { result: { ok: true } }, status = 200) => {
    const calls = [];
    mockFetch((url, init) => {
        calls.push({ url, init });
        return new Response(JSON.stringify(response), { status });
    });
    return calls;
};

describe("OcaTerminalProxy", () => {
    test("builds hw_proxy url", async () => {
        const calls = mockProxy({ jsonrpc: "2.0", id: 1, result: { status: "connected" } });
        const proxy = new OcaTerminalProxy("https://px:8443/");
        expect(proxy.isConfigured).toBe(true);
        expect(proxy.url).toBe("https://px:8443");
        const result = await proxy.message("status_json", { terminal_id: "T1" });
        expect(result).toEqual({ status: "connected" });
        expect(calls.length).toBe(1);
        expect(calls[0].url).toBe("https://px:8443/hw_proxy/status_json");
        expect(calls[0].init.method).toBe("POST");
        expect(JSON.parse(calls[0].init.body).params.terminal_id).toBe("T1");
        expect(calls[0].init.targetAddressSpace).toBe(undefined);
    });

    test("lna forces http and local address space", async () => {
        const calls = mockProxy();
        const proxy = new OcaTerminalProxy("https://192.168.1.50:8069", { useLna: true });
        await proxy.message("status_json", {});
        expect(calls[0].url).toBe("http://192.168.1.50:8069/hw_proxy/status_json");
        expect(calls[0].init.targetAddressSpace).toBe("local");
    });

    test("lna loopback", async () => {
        const calls = mockProxy();
        const proxy = new OcaTerminalProxy("http://localhost:8069", { useLna: true });
        await proxy.message("status_json", {});
        expect(calls[0].init.targetAddressSpace).toBe("loopback");
    });

    test("json-rpc error rejects", async () => {
        mockProxy({ error: { message: "boom" } });
        const proxy = new OcaTerminalProxy("https://px:8443");
        await expect(proxy.message("status_json", {})).rejects.toThrow("boom");
    });

    test("rejects when not configured", async () => {
        const calls = mockProxy();
        const proxy = new OcaTerminalProxy("");
        expect(proxy.isConfigured).toBe(false);
        await expect(proxy.message("status_json", {})).rejects.toThrow(
            "OCA payment terminal proxy URL is not configured"
        );
        expect(calls.length).toBe(0);
    });
});

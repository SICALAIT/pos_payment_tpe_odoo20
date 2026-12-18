import { PosConfig } from "@point_of_sale/../tests/unit/data/pos_config.data";

PosConfig._records = PosConfig._records.map((record) => ({
    ...record,
    oca_payment_terminal_proxy_url: "https://px",
    // Keep LNA off: initLNA would query browser permissions during tests.
    oca_payment_terminal_use_lna: false,
    payment_method_ids: [...record.payment_method_ids, 90],
}));

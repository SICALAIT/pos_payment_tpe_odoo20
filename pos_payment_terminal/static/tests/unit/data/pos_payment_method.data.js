import { patch } from "@web/core/utils/patch";
import { PosPaymentMethod } from "@point_of_sale/../tests/unit/data/pos_payment_method.data";

patch(PosPaymentMethod.prototype, {
    _load_pos_data_fields() {
        return [
            ...super._load_pos_data_fields(),
            "oca_payment_terminal_mode",
            "oca_payment_terminal_id",
        ];
    },
});

PosPaymentMethod._records = [
    ...PosPaymentMethod._records,
    {
        id: 90,
        name: "OCA Terminal",
        type: "bank",
        image: false,
        sequence: 3,
        payment_method_type: "terminal",
        payment_provider: "oca_payment_terminal",
        oca_payment_terminal_mode: "card",
        oca_payment_terminal_id: "T1",
        default_qr: false,
        currency_ids: [1],
        write_date: "2025-01-01 10:00:00",
    },
];

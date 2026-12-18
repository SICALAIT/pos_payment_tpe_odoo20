import { patch } from "@web/core/utils/patch";
import { PosPaymentMethod } from "@point_of_sale/../tests/unit/data/pos_payment_method.data";

patch(PosPaymentMethod.prototype, {
    _load_pos_data_fields() {
        return [
            ...super._load_pos_data_fields(),
            "fr_caisse_ap_ip_mode",
            "fr_caisse_ap_ip_transport",
            "fr_caisse_ap_ip_relay_url",
            "fr_caisse_ap_ip_address",
            "fr_caisse_ap_ip_port",
        ];
    },
});

const caisseApMethod = (id, name, transport, sequence) => ({
    id,
    name,
    type: "bank",
    image: false,
    sequence,
    payment_method_type: "terminal",
    payment_provider: "fr-caisse_ap_ip",
    fr_caisse_ap_ip_mode: "card",
    fr_caisse_ap_ip_transport: transport,
    fr_caisse_ap_ip_relay_url: "http://localhost:8099",
    fr_caisse_ap_ip_address: "172.17.240.136",
    fr_caisse_ap_ip_port: 8888,
    default_qr: false,
    currency_ids: [1],
    write_date: "2025-01-01 10:00:00",
});

PosPaymentMethod._records = [
    ...PosPaymentMethod._records,
    caisseApMethod(91, "Caisse-AP server", "server", 4),
    caisseApMethod(92, "Caisse-AP relay", "relay", 5),
];

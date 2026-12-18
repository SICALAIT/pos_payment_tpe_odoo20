import { Component, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import {
    CaisseApRelay,
    CaisseApRelayError,
    checkLocalNetworkAccess,
} from "@l10n_fr_pos_caisse_ap_ip/app/caisse_ap_relay";

const DEFAULT_RELAY_URL = "http://localhost:8099";

/**
 * "Test connection" button on the payment method form.
 *
 * It only checks that the terminal is reachable; it never sends a payment.
 * Server transport: the Odoo server opens and closes a TCP connection.
 * Relay transport: the relay installed on the POS computer does it, so the
 * test runs from the computer where this browser is open.
 */
export class CaisseApTestConnection extends Component {
    static template = "l10n_fr_pos_caisse_ap_ip.CaisseApTestConnection";
    props = useProps(standardWidgetProps);

    setup() {
        super.setup();
        this.notification = useService("notification");
        this.orm = useService("orm");
    }

    get data() {
        return this.props.record.data;
    }

    get relayUrl() {
        return (this.data.fr_caisse_ap_ip_relay_url || DEFAULT_RELAY_URL).trim();
    }

    async onClick() {
        const host = (this.data.fr_caisse_ap_ip_address || "").trim();
        const port = this.data.fr_caisse_ap_ip_port;
        if (!host || !port) {
            this.notification.add(_t("Enter the address and the port first"), {
                type: "warning",
            });
            return;
        }
        if (this.data.fr_caisse_ap_ip_transport === "relay") {
            await this._testThroughRelay(host, port);
        } else {
            await this._testFromServer();
        }
    }

    async _testFromServer() {
        const record = this.props.record;
        await record.save();
        const result = await this.orm.call(
            "pos.payment.method",
            "fr_caisse_ap_ip_test_connection",
            [[record.resId]]
        );
        this.notification.add(result.message, {
            type: result.ok ? "success" : "warning",
        });
    }

    async _testThroughRelay(host, port) {
        const url = this.relayUrl;
        const terminal = `${host}:${port}`;
        await checkLocalNetworkAccess(this.notification);
        const relay = new CaisseApRelay(url);
        try {
            const hello = await relay.hello();
            if (hello.origin_allowed === false) {
                this._notifyRefusedOrigin();
                return;
            }
            const result = await relay.test({ host, port });
            if (result.ok) {
                this.notification.add(
                    _t("Relay OK and payment terminal %s reachable.", terminal),
                    { type: "success" }
                );
            } else {
                this.notification.add(
                    _t(
                        "Relay OK, but the payment terminal %s does not answer: %s",
                        terminal,
                        result.message
                    ),
                    { type: "warning" }
                );
            }
        } catch (error) {
            if (error instanceof CaisseApRelayError && error.stage === "origin") {
                this._notifyRefusedOrigin();
            } else {
                this.notification.add(
                    _t(
                        'The Relais Caisse-AP does not answer on this computer (%s). Check it is installed and running, and that Chrome allows "Local network access" for this site. The test runs from the computer where this browser is open.',
                        url
                    ),
                    { type: "warning" }
                );
            }
        }
    }

    _notifyRefusedOrigin() {
        this.notification.add(
            _t(
                "The relay refuses this Odoo address. On the POS computer, run RelaisCaisseAP-Setup.exe again and enter %s",
                window.location.origin
            ),
            { type: "warning" }
        );
    }
}

export const CaisseApTestConnectionWidget = {
    component: CaisseApTestConnection,
};

registry.category("view_widgets").add("caisse_ap_test_connection", CaisseApTestConnectionWidget);

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { PaymentInterface } from "@point_of_sale/app/utils/payment/payment_interface";
import {
    CaisseApRelay,
    CaisseApRelayError,
    checkLocalNetworkAccess,
} from "@l10n_fr_pos_caisse_ap_ip/app/caisse_ap_relay";

const TERMINAL_TIMEOUT_MS = 180000;
const MODEL = "pos.payment.method";

// The check must run once per POS, even with several Caisse-AP payment methods.
const lnaInitializedStores = new WeakSet();

export class PaymentCaisseAPIP extends PaymentInterface {
    setup() {
        super.setup(...arguments);
        this.transport = this.payment_method_id.fr_caisse_ap_ip_transport;
        if (this.transport === "relay") {
            this.relay = new CaisseApRelay(this.payment_method_id.fr_caisse_ap_ip_relay_url);
            if (!lnaInitializedStores.has(this.pos)) {
                lnaInitializedStores.add(this.pos);
                checkLocalNetworkAccess(this.env.services.notification);
            }
        }
    }

    /**
     * Resolves `true` on success and `false` when the payment can safely be
     * retried (nothing reached the terminal, or it answered with a failure).
     *
     * When the outcome is unknown (bytes sent, no usable answer) the line goes
     * to "force_done" and the promise is left pending for good: rejecting it
     * would make `pos_payment.pay()` put the line back in "retry", inviting a
     * second charge.
     */
    async sendPaymentRequest(line) {
        await super.sendPaymentRequest(...arguments);
        line.setPaymentStatus("waitingCard");
        const data = {
            amount: line.amount,
            currency_id: this.pos.currency.id,
            payment_method_id: this.payment_method_id.id,
            payment_id: line.uuid,
            timeout: TERMINAL_TIMEOUT_MS,
        };
        if (this.transport === "relay") {
            return this._payViaRelay(line, data);
        }
        const result = await this.pos.data.silentCall(MODEL, "fr_caisse_ap_ip_send_payment", [
            data,
        ]);
        return this._handleResult(line, result);
    }

    async sendPaymentCancel(line) {
        await super.sendPaymentCancel(...arguments);
        this._showError(
            _t(
                "Press the red button on the payment terminal to cancel the transaction, " +
                    "then try again."
            ),
            _t("Cancel payment")
        );
        return true;
    }

    async _payViaRelay(line, data) {
        try {
            const hello = await this.relay.hello();
            const forcedAfterHello = this._forcedOutcome(line);
            if (forcedAfterHello !== null) {
                return this._forcedResult(forcedAfterHello);
            }
            if (!hello?.ok) {
                throw new CaisseApRelayError("unreachable", "Invalid answer");
            }
            if (hello.origin_allowed === false) {
                this._showError(
                    _t(
                        "The relay refuses this Odoo address. On the POS computer, run " +
                            "RelaisCaisseAP-Setup.exe again and enter %s",
                        window.location.origin
                    )
                );
                return false;
            }
        } catch (error) {
            if (!(error instanceof CaisseApRelayError)) {
                throw error;
            }
            const forced = this._forcedOutcome(line);
            if (forced !== null) {
                return this._forcedResult(forced);
            }
            this._showError(this._relayErrorMessage(error));
            return false;
        }
        const prepared = await this.pos.data.call(MODEL, "fr_caisse_ap_ip_prepare_request", [
            data,
        ]);
        const forcedAfterPrepare = this._forcedOutcome(line);
        if (forcedAfterPrepare !== null) {
            return this._forcedResult(forcedAfterPrepare);
        }
        if (prepared?.payment_status) {
            return this._handleResult(line, prepared);
        }
        if (!prepared?.message) {
            return this._handleUnknown(line, _t("Invalid answer from the Odoo server."));
        }
        let reply;
        try {
            reply = await this.relay.send({
                host: prepared.host,
                port: prepared.port,
                message: prepared.message,
                timeout: prepared.timeout,
            });
        } catch (error) {
            if (!(error instanceof CaisseApRelayError)) {
                throw error;
            }
            // The relay answered /hello just before: a failure now may have
            // happened after the bytes were sent. Never assume nothing was sent.
            return this._handleUnknown(line, this._relayErrorMessage(error));
        }
        const forced = this._forcedOutcome(line);
        if (forced !== null && !reply?.ok) {
            if (reply?.stage === "exchange") {
                // The request left the POS: the cashier must still be warned.
                return this._handleUnknown(line, reply.error);
            }
            return this._forcedResult(forced);
        }
        if (!reply?.ok) {
            if (reply?.stage === "exchange") {
                return this._handleUnknown(line, reply.error);
            }
            // connect, origin, ...: nothing reached the terminal.
            this._showError(
                reply?.error || _t("The local relay could not reach the payment terminal.")
            );
            return false;
        }
        const result = await this.pos.data.silentCall(MODEL, "fr_caisse_ap_ip_process_answer", [
            data,
            reply.answer,
        ]);
        return this._handleResult(line, result);
    }

    _relayErrorMessage(error) {
        if (error.stage === "origin") {
            return _t(
                "The relay refuses this Odoo address. On the POS computer, run " +
                    "RelaisCaisseAP-Setup.exe again and enter %s",
                window.location.origin
            );
        }
        return _t(
            "The local relay is unreachable. Check that the Relais Caisse-AP program runs " +
                "on this computer and that the browser allows Local Network Access."
        );
    }

    _handleResult(line, result) {
        const forced = this._forcedOutcome(line);
        if (forced !== null) {
            if (forced === "retry" && result?.payment_status === "success") {
                // The terminal accepted while the cashier had already cancelled
                // or deleted the line: never write the payment silently.
                this._showError(
                    _t(
                        "The payment terminal accepted the payment after the line was " +
                            "cancelled or deleted. Check the ticket of the terminal: " +
                            "the customer may have been charged."
                    ),
                    _t("Payment accepted after cancellation")
                );
            }
            return this._forcedResult(forced);
        }
        switch (result?.payment_status) {
            case "success":
                line.card_type = result.card_type;
                line.transaction_id = result.transaction_id;
                if (result.ticket) {
                    // v20: no setReceiptInfo(), the receipt info is the `ticket` field.
                    line.ticket = result.ticket;
                }
                return true;
            case "failure":
            case "issue":
                this._showError(result.error_message);
                return false;
            default:
                // "unknown", failed RPC (false) or unexpected answer.
                return this._handleUnknown(line, result?.error_message);
        }
    }

    _handleUnknown(line, message) {
        const forced = this._forcedOutcome(line);
        if (forced !== null) {
            if (forced === "done") {
                // The cashier already forced the line: keep the promise pending.
                return new Promise(() => {});
            }
            // The cashier cancelled or deleted the line while the request was
            // in flight: keep that decision, but warn about a possible charge.
            this._showError(
                _t(
                    "The result of the payment is unknown. Check the ticket of the payment " +
                        "terminal: if the payment is ACCEPTED, the customer may have been " +
                        "charged after the line was cancelled."
                ) + (message ? `\n${message}` : ""),
                _t("Unknown payment result")
            );
            return false;
        }
        line.setPaymentStatus("force_done");
        this._showError(
            _t(
                "The result of the payment is unknown. Check the ticket of the payment " +
                    "terminal: if the payment is ACCEPTED, press Force; otherwise press " +
                    "Cancel, then try again."
            ) + (message ? `\n${message}` : ""),
            _t("Unknown payment result")
        );
        return new Promise(() => {});
    }

    /**
     * @returns {"done"|"retry"|null} `"done"` if the cashier forced the line,
     * `"retry"` if the line was cancelled or deleted, `null` if the payment
     * request must go on.
     */
    _forcedOutcome(line) {
        if (!line.model.exists(line.id)) {
            return "retry";
        }
        const status = line.getPaymentStatus();
        if (status === "done" || status === "retry") {
            return status;
        }
        return null;
    }

    /**
     * A forced line leaves the promise pending (see sendPaymentRequest);
     * a cancelled/deleted line simply returns false.
     */
    _forcedResult(outcome) {
        return outcome === "done" ? new Promise(() => {}) : false;
    }

    _showError(msg, title) {
        this.env.services.dialog.add(AlertDialog, {
            title: title || _t("Payment Terminal Error"),
            body: msg,
        });
    }
}

registry.category("pos_payment_providers").add("fr-caisse_ap_ip", PaymentCaisseAPIP);

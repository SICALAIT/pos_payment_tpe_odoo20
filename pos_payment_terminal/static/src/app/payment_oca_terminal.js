import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { PaymentInterface } from "@point_of_sale/app/utils/payment/payment_interface";
import { initLNA } from "@point_of_sale/app/utils/init_lna";
import { OcaTerminalProxy } from "@pos_payment_terminal/app/oca_terminal_proxy";

const POLL_INTERVAL_MS = 1000;

// initLNA() must run once per POS, even with several OCA payment methods.
const lnaInitializedStores = new WeakSet();

export class OCAPaymentTerminal extends PaymentInterface {
    setup() {
        super.setup(...arguments);
        const config = this.pos.config;
        this.proxy = new OcaTerminalProxy(config.oca_payment_terminal_proxy_url, {
            useLna: config.oca_payment_terminal_use_lna,
        });
        // The protocol cannot send negative amounts: never offer this method
        // on refund orders.
        this.supports_refunds = false;
        this._pollTimers = {};
        this._pollResolvers = {};
        if (this.proxy.useLna && !lnaInitializedStores.has(this.pos)) {
            lnaInitializedStores.add(this.pos);
            // Feed the "LNA" button of the POS menu, which the core only fills
            // when a printer uses LNA.
            initLNA(this.pos.notification, (type, message) => {
                this.pos.lnaState = { type, message };
            });
        }
    }

    /**
     * Resolves `true` when the terminal accepted the payment, `false` when it
     * must be retried. While the terminal processes the card, the promise stays
     * pending (see `_pollTransaction`).
     *
     * When the cashier forces the line done, the promise is left pending for
     * good, like the native terminals (e.g. pos_mollie): `PaymentScreen.sendForceDone`
     * already validated the order, and resolving `true` would make
     * `PaymentScreen.sendPaymentRequest` validate it a second time.
     */
    async sendPaymentRequest(line) {
        await super.sendPaymentRequest(...arguments);
        if (!this.proxy.isConfigured) {
            this._showError(
                _t("Payment terminal proxy URL is not configured on this Point of Sale")
            );
            return false;
        }
        if (line.amount <= 0) {
            this._showError(_t("Cannot process transactions with negative amount."));
            return false;
        }
        let response;
        try {
            response = await this.proxy.message("payment_terminal_transaction_start", {
                payment_info: JSON.stringify(this._buildPaymentData(line)),
            });
        } catch (error) {
            const forced = this._forcedOutcome(line);
            if (forced !== null) {
                return this._forcedResult(forced);
            }
            this._showError(
                _t("Could not start the payment on the terminal: %s", error.message)
            );
            return false;
        }
        // The cashier may have forced or deleted the line while the start call ran:
        // keep their decision, never go back to waitingCard nor poll.
        const forced = this._forcedOutcome(line);
        if (forced !== null) {
            return this._forcedResult(forced);
        }
        if (response === true) {
            return true;
        }
        if (response && typeof response === "object" && "transaction_id" in response) {
            line.setPaymentStatus("waitingCard");
            this._setTransactionStatus(line, response);
            return this._pollTransaction(line);
        }
        if (!response) {
            this._showError(
                _t(
                    "Failed to send the amount to pay to the payment terminal. " +
                        "Press the red button on the payment terminal and try again."
                )
            );
        }
        return false;
    }

    /**
     * The proxy protocol has no cancel request: only the waiting stops in Odoo,
     * the transaction may still run on the terminal.
     */
    async sendPaymentCancel(line) {
        await super.sendPaymentCancel(...arguments);
        const resolve = this._pollResolvers[line.uuid];
        this._stopPolling(line);
        line.setPaymentStatus("retry");
        resolve?.(false);
        this.notification.add(
            _t(
                "Also cancel the transaction on the payment terminal (red button): " +
                    "Odoo cannot cancel it, and the customer could be charged twice."
            ),
            { type: "warning", sticky: true }
        );
        return true;
    }

    /**
     * @returns {"done"|"retry"|null} `"done"` if the cashier forced the line done,
     * `"retry"` if the line was deleted or cancelled, `null` if the payment flow
     * can go on.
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
     * Result of a request whose line was forced: a never-settling promise for
     * "done" (see `sendPaymentRequest`), `false` for "retry".
     */
    _forcedResult(outcome) {
        return outcome === "done" ? new Promise(() => {}) : false;
    }

    _buildPaymentData(line) {
        const order = line.pos_order_id;
        const currency = this.pos.currency;
        const orderRef = order.pos_reference || order.name || "";
        const data = {
            amount: line.amount,
            currency_iso: currency.name,
            currency_decimals: currency.decimal_places,
            payment_mode: this.payment_method_id.oca_payment_terminal_mode,
            payment_id: line.uuid,
            order_id: orderRef.replace(/[\s-]/g, "").toUpperCase(),
        };
        if (this.payment_method_id.oca_payment_terminal_id) {
            data.terminal_id = this.payment_method_id.oca_payment_terminal_id;
        }
        return data;
    }

    _setTransactionStatus(line, transaction) {
        line.terminal_transaction_id = transaction.transaction_id;
        line.terminal_transaction_success = transaction.success;
        line.terminal_transaction_status = transaction.status;
        line.terminal_transaction_status_details = transaction.status_details;
        // Payment transaction reference, for accounting reconciliation purposes.
        line.transaction_id = transaction.transaction_id;
    }

    /**
     * Polls `status_json` every second until the transaction of `line` has a
     * result, the cashier forces the line (done / retry), or the payment is
     * cancelled through `sendPaymentCancel`. A proxy error does not stop the
     * loop: the cashier is warned once and keeps the native force/cancel buttons.
     * On a forced "done", polling stops and the promise is left pending (see
     * `sendPaymentRequest`).
     */
    _pollTransaction(line) {
        // Never orphan a previous request promise for the same line.
        this._pollResolvers[line.uuid]?.(false);
        const params = {};
        if (this.payment_method_id.oca_payment_terminal_id) {
            params.terminal_id = this.payment_method_id.oca_payment_terminal_id;
        }
        return new Promise((resolve) => {
            const uuid = line.uuid;
            let errorShown = false;
            let pending = false;
            const finish = (result) => {
                this._stopPolling(line);
                resolve(result);
            };
            // Stops on a forced line (also removed without sendPaymentCancel).
            // Returns true when the loop is over.
            const stopIfForced = () => {
                const forced = this._forcedOutcome(line);
                if (forced === "done") {
                    // Drop the resolver: the request promise stays pending.
                    this._stopPolling(line);
                } else if (forced === "retry") {
                    finish(false);
                }
                return forced !== null;
            };
            // Is this loop still the current one for the line (not stopped, nor
            // replaced by a new request after a cancel)?
            const isCurrent = () => this._pollTimers[uuid] === timerId;
            this._pollResolvers[uuid] = finish;
            const timerId = setInterval(async () => {
                if (stopIfForced() || pending) {
                    return;
                }
                pending = true;
                try {
                    const drivers = await this.proxy.message("status_json", params);
                    if (!isCurrent() || stopIfForced()) {
                        return;
                    }
                    const transaction = this._findTransaction(
                        drivers,
                        line.terminal_transaction_id
                    );
                    if (transaction) {
                        this._setTransactionStatus(line, transaction);
                        const success = line.terminal_transaction_success;
                        if (success !== null && success !== undefined) {
                            finish(Boolean(success));
                        }
                    }
                } catch (error) {
                    if (!isCurrent() || stopIfForced()) {
                        return;
                    }
                    if (!errorShown) {
                        errorShown = true;
                        this._showError(
                            _t(
                                "Could not get the payment status from the terminal: %s. " +
                                    "Polling continues; check the terminal, then force or " +
                                    "cancel the payment if needed.",
                                error.message
                            )
                        );
                    }
                } finally {
                    pending = false;
                }
            }, POLL_INTERVAL_MS);
            this._pollTimers[uuid] = timerId;
        });
    }

    _findTransaction(drivers, transactionId) {
        for (const driver of Object.values(drivers || {})) {
            if (!driver?.is_terminal || !driver.transactions) {
                continue;
            }
            for (const transaction of Object.values(driver.transactions)) {
                if (transaction.transaction_id === transactionId) {
                    return transaction;
                }
            }
        }
        return null;
    }

    _stopPolling(line) {
        const timer = this._pollTimers[line.uuid];
        if (timer !== undefined) {
            clearInterval(timer);
        }
        delete this._pollTimers[line.uuid];
        delete this._pollResolvers[line.uuid];
    }

    _showError(msg, title) {
        this.env.services.dialog.add(AlertDialog, {
            title: title || _t("Payment Terminal Error"),
            body: msg,
        });
    }
}

registry.category("pos_payment_providers").add("oca_payment_terminal", OCAPaymentTerminal);

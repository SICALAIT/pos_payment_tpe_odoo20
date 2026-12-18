import { PosOrder } from "@point_of_sale/app/models/pos_order";
import { patch } from "@web/core/utils/patch";

patch(PosOrder.prototype, {
    shouldHideReturnToBasketButton() {
        if (this.config.payment_terminal_hide_back_btn) {
            const hasOcaLine = this.payment_ids.some(
                (line) =>
                    line.payment_method_id?.payment_provider === "oca_payment_terminal"
            );
            if (hasOcaLine) {
                return true;
            }
        }
        // Core does not define this method: fall back to false when no parent.
        return super.shouldHideReturnToBasketButton?.() ?? false;
    },
});

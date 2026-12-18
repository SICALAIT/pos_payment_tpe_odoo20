import { describe, expect, test } from "@odoo/hoot";
import { getFilledOrder, setupPosEnv } from "@point_of_sale/../tests/unit/utils";
import { definePosModels } from "@point_of_sale/../tests/unit/data/generate_model_definitions";

definePosModels();

const setup = async (hideBackBtn) => {
    const store = await setupPosEnv();
    store.config.payment_terminal_hide_back_btn = hideBackBtn;
    const order = await getFilledOrder(store);
    return { store, order };
};

const findMethod = (store, predicate) =>
    store.models["pos.payment.method"].find(predicate);

describe("shouldHideReturnToBasketButton", () => {
    test("hides back button with OCA line", async () => {
        const { store, order } = await setup(true);
        const ocaMethod = findMethod(
            store,
            (pm) => pm.payment_provider === "oca_payment_terminal"
        );
        order.addPaymentline(ocaMethod);
        expect(order.shouldHideReturnToBasketButton()).toBe(true);
    });

    test("shows back button when option off", async () => {
        const { store, order } = await setup(false);
        const ocaMethod = findMethod(
            store,
            (pm) => pm.payment_provider === "oca_payment_terminal"
        );
        order.addPaymentline(ocaMethod);
        expect(order.shouldHideReturnToBasketButton()).toBe(false);
    });

    test("shows back button with cash only", async () => {
        const { store, order } = await setup(true);
        const cashMethod = findMethod(store, (pm) => pm.type === "cash");
        order.addPaymentline(cashMethod);
        expect(order.shouldHideReturnToBasketButton()).toBe(false);
    });
});

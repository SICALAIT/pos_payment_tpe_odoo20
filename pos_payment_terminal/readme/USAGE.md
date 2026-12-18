- In the frontend of the POS, when you select a payment method whose
  provider is *OCA Payment Terminal*, click on *Send*: the amount, the
  currency and the payment mode are sent to the proxy (pywebdriver or
  POSbox), then the POS waits for the answer of the terminal (the line
  is shown as waiting for the card).
- If the payment is accepted, the line is validated (and the order too if
  *Automatically validate order* is enabled). If it is refused, the line
  goes back to *Retry*. A network error while waiting does not stop the
  waiting: the cashier is notified once and can use the native *Force Done* or
  *Cancel* buttons.
- *Force Done* marks the line as paid without waiting for the terminal:
  the waiting stops and a late answer of the terminal is ignored, so the
  order is never validated twice.
- *Cancel* only stops the waiting in Odoo: the protocol cannot cancel the
  transaction on the terminal. A warning reminds the cashier to also
  cancel it on the terminal (red button); otherwise the customer could be
  charged twice when *Send* is used again.
- Refunds are not supported: the payment method is not offered on refund
  orders, and amounts that are negative or zero are refused before any
  call to the terminal.
- When the proxy cannot be reached (URL empty, permission *Local network
  access* refused, non-Chromium browser, CORS missing, proxy switched off,
  timeout of 5 seconds), a message explains it and the line goes to
  *Retry*.
- To block the return to the basket from the payment screen, enable the
  *Hide Back Button* option in the Point of Sale settings.

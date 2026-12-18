- Go to *Point of Sale \> Configuration \> Settings*, section *Payment
  Terminals*, enable *OCA Payment Terminal* for the Point of Sale and fill
  in:

  - *Payment Terminal Proxy URL*: base URL of pywebdriver / POSbox, for
    example `http://192.168.1.50:8069` (a private IP address written in
    full is required for Local Network Access);
  - *Use Local Network Access* (enabled by default): the browser reaches
    the proxy over plain `http://` on the local network from the HTTPS
    POS, without certificate (an `https://` URL is then turned into
    `http://`). Chromium 142+ and the browser permission *Local network
    access* are required (see the POS menu *Local Network Access* to
    check its state). Untick it only if the proxy is served over HTTPS
    with a valid certificate;
  - *Hide Back Button*: prevents returning to the basket from the payment
    screen as soon as an OCA Payment Terminal payment line exists.

- On each cash register, grant the permission beforehand: in Chrome,
  open the Odoo site, click the icon left of the address, *Site
  settings*, and set *Local network access* to *Allow*. Otherwise Chrome
  asks for it during the first payment, and this first attempt can fail
  as *unreachable* while the prompt is shown: send the payment again
  once the permission is granted.

- Check the CORS headers of pywebdriver, for example:
  `curl -i -X OPTIONS -H 'Origin: https://your-odoo-server' http://<IP>:<port>/hw_proxy/status_json`
  The answer must contain an `Access-Control-Allow-Origin` header.
- Go to *Point of Sale \> Configuration \> Payment Methods*, edit the
  payment method corresponding to the card reader, set *Integration* to
  *Terminal* and *Integrate with* to *OCA Payment Terminal*. In the tab *OCA
  Payment Terminal*, the field *Payment Mode* has *Card* as default
  value. If the payment method is for Checks and you have a check
  printer, select *Check* instead. Fill in *Terminal Identifier* only if
  the proxy drives several terminals.
- Database coming from v18 whose payment methods were not converted (see
  *Installation*): do the previous step on each card payment method, and
  enter the *Payment Mode* and the *Terminal Identifier* again.
- *Fast Payment*: the per-payment-method field of v18 is no longer used.
  Use the native setting *Automatically validate order* (*Point of Sale
  \> Configuration \> Settings*) to validate the order automatically once
  the terminal has accepted the payment. The old column is kept in the
  database but hidden.

![](../static/description/pos_payment_method_form.png)

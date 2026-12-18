This module is designed to be installed on the *main Odoo server*
(Odoo 20). It depends only on `point_of_sale`.

Odoo 20 no longer ships the hardware proxy service of the POSbox/IoTbox
(`/hw_proxy/*`). This module therefore embeds its own small client that
talks directly, from the browser of the POS, to the device that drives
the terminal:

- the [pywebdriver project](https://github.com/akretion/pywebdriver)
  (recommended), or
- a POSbox/IoTbox with the module *hw_telium_payment_terminal*
  (Ingenico card readers for France use the Telium protocol).

The protocol is unchanged: `POST /hw_proxy/payment_terminal_transaction_start`
then `POST /hw_proxy/status_json`.

Requirements on the POS side:

- if the POS is served over HTTPS and the proxy over plain `http://` on
  the local network, use *Local Network Access* (LNA): Chromium 142 or
  later (Chrome, Edge, Brave) on each cash register, and the browser
  permission *Local network access* granted to the Odoo site (see
  *Configuration*). Firefox and Safari do not support it;
- otherwise (no LNA), the proxy must be reachable over HTTPS with a valid
  certificate;
- in both cases, pywebdriver must answer CORS pre-flight (`OPTIONS`)
  requests for the origin of your Odoo server.

Coming from v18:

- the script `migrations/20.0.1.0.0/post-migrate.py` only runs on an
  update (`-u`) of the module when the v18 version is still installed
  and the v18 column `use_payment_terminal` still exists: it then maps
  the v18 payment methods (*Use a payment terminal* = *OCA Payment
  Terminal*) to the Odoo 20 fields *Integration* = *Terminal* and
  *Integrate with* = *OCA Payment Terminal*;
- a database migrated by the Odoo upgrade platform usually no longer has
  this column nor the module: the module is then installed (`-i`) and no
  script runs (on an update without the column, the script only logs a
  warning). Configure the card payment methods manually: *Integrate with*
  = *OCA Payment Terminal*, then enter the *Payment Mode* and the
  *Terminal Identifier* again (see *Configuration*).

After a code update, restart Odoo: the POS asset bundles are not
regenerated otherwise.

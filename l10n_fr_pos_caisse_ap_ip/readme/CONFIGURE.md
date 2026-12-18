Configuration is done on each payment method, in the menu *Point of sale
\> Configuration \> Payment Methods*:

- select the appropriate journal, which should be a bank journal (and not
  a cash journal, otherwise the field *Integrate with* is invisible);
- field *Integration*: select **Terminal**;
- field *Integrate with*: select **Caisse AP over IP (France only)**;
- field *Payment Mode*: select *Card* (the value *Check* is for the
  *Check* payment method if you use a check printer connected to the
  payment terminal such as Ingenico i2200);
- field *Terminal Brand*: select the brand written on the terminal.
  *Ingenico or other brand* sends the standard request; *PAX* also sends the
  `BF` tag (partial payment refused), which recent Ingenico software
  rejects;
- field *Transport*: choose how Odoo reaches the terminal (see below).

## Transport "Odoo server"

The Odoo server itself opens the TCP connection to the terminal.

- *Caisse-AP Payment Terminal IP Address*: the address of the terminal
  **as seen from the Odoo server**. If the terminal is reachable directly
  from the server (same network or VPN), enter the IP address of the
  terminal, for example `172.17.240.136`. If the server reaches the
  terminal through a port-forwarding server, enter the address of that
  server, for example `51.210.183.121`.
- *Caisse-AP Payment Terminal Port*: `8888` when connecting directly to
  the terminal; with a port-forwarding server, the port dedicated to this
  terminal, for example `12701`.

No relay is needed. Nothing has to be installed on the POS computer.
Check that the firewall of the Odoo server allows outgoing TCP
connections to the terminal (or to the port-forwarding server), and that
the port forwarding is in place.

## Transport "Local relay"

The POS browser sends the message to the *Relais Caisse-AP* program
installed on the POS computer, which opens the TCP connection to the
terminal on the shop network. The protocol itself stays on the Odoo
server.

1. Install the *Relais Caisse-AP* on the POS computer with
   `RelaisCaisseAP-Setup.exe`: see `relais_windows/LISEZMOI.md`. The relay listens on `127.0.0.1:8099`
   only; it is not reachable from the network.
2. The installer asks for the address of your Odoo server, for example
   `https://mycompany.odoo.com`. The relay refuses any other origin. Run
   the installer again to change it.
3. *Relay URL*: keep `http://localhost:8099` unless the port was changed
   in `relais_caisse_ap.ini`.
4. *Caisse-AP Payment Terminal IP Address*: the address of the terminal
   **on the shop network**, for example `172.17.240.136`. It is shown in
   the network menu of the terminal (Ingenico: F > Telium Manager >
   Initialisation > Réseau).
5. *Caisse-AP Payment Terminal Port*: `8888` when the relay connects
   directly to the terminal.
6. On each cash register, use a Chromium-based browser (Chrome, Edge or
   Brave) 142 or later and grant the permission *Local network access* to
   the Odoo site (in Chrome: icon left of the address > *Site settings* >
   *Local network access* > *Allow*). Firefox and Safari are not
   supported.

The relay must answer CORS pre-flight requests; it does by default.

## Test connection

The button **Test connection** on the payment method form checks that
the terminal is reachable, **without sending anything to the terminal**:

- with the *Odoo server* transport, the Odoo server opens and closes the
  TCP connection;
- with the *Local relay* transport, the test runs from the computer where
  the browser is open: it first checks that the relay answers, then asks
  the relay to open and close the connection to the terminal. Dedicated
  messages explain an unreachable relay, an Odoo address refused by the
  relay (`origines_autorisees`), or an unreachable terminal.

## Migration from v17

The field names of the v17 module are kept, so the settings of the
payment methods are preserved when the database is migrated: address,
port, mode and the 28 payment methods set for the terminals. Only the
new field *Transport* defaults to *Odoo server*, which reproduces the
v17 behaviour.

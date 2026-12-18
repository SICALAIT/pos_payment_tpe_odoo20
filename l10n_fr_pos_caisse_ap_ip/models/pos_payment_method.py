# Copyright 2023 Akretion France (http://www.akretion.com/)
# @author: Alexis de Lattre <alexis.delattre@akretion.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging
import re
import socket
import time

from odoo import api, fields, models
from odoo.exceptions import ValidationError

logger = logging.getLogger(__name__)

try:
    import pycountry
except ImportError:
    logger.debug("Cannot import pycountry")

BUFFER_SIZE = 1024
CONNECT_TIMEOUT = 10  # seconds, connection phase only
TEST_TIMEOUT = 5  # seconds, connection test button
TLV_GRACE = 0.3  # seconds read after a complete answer, for trailing bytes
MASKED_TAGS = ("AA", "AB", "AI")  # card data: never logged
_TLV_HEADER = re.compile(r"[A-Z0-9]{2}\d{3}")


def split_tlv(buffer):
    """Split a Caisse-AP buffer in [(tag, value)]: 2 chars tag, 3 digits length,
    value. Return None if the buffer is not exactly made of complete TLV."""
    pairs = []
    i = 0
    while i < len(buffer):
        header = buffer[i : i + 5]
        if not _TLV_HEADER.fullmatch(header):
            return None
        end = i + 5 + int(header[2:])
        if end > len(buffer):
            return None
        pairs.append((header[:2], buffer[i + 5 : end]))
        i = end
    return pairs


def tlv_is_complete(buffer):
    """True if the buffer is exactly made of complete TLV and has the AE tag."""
    pairs = split_tlv(buffer)
    return bool(pairs) and any(tag == "AE" for tag, _value in pairs)


def mask_tlv(buffer):
    """Return the buffer to log, with the card data (AA, AB, AI) hidden."""
    pairs = split_tlv(buffer or "")
    if pairs is None:
        return "<unreadable data, %d chars>" % len(buffer or "")
    return "".join(
        "%s%03d%s" % (tag, len(value), "***" if tag in MASKED_TAGS else value)
        for tag, value in pairs
    )


def read_tlv_answer(sock, timeout):
    """Read the answer of the terminal from a connected socket.

    The answer is complete when the buffer is exactly made of TLV and contains
    the AE tag; then read at most TLV_GRACE seconds more for extra bytes. Stop
    also when the terminal closes the connection or after `timeout` seconds.
    Return what was read (possibly incomplete or empty).
    """
    deadline = time.monotonic() + timeout
    buffer = b""
    complete_since = None
    while True:
        remaining = deadline - time.monotonic()
        if complete_since is not None:
            remaining = min(remaining, TLV_GRACE - (time.monotonic() - complete_since))
        if remaining <= 0:
            break
        sock.settimeout(remaining)
        try:
            chunk = sock.recv(BUFFER_SIZE)
        except OSError:  # includes timeout and connection reset
            break
        if not chunk:
            break
        buffer += chunk
        if tlv_is_complete(buffer.decode("ascii", "replace")):
            if complete_since is None:
                complete_since = time.monotonic()
        else:
            complete_since = None
    return buffer.decode("ascii", "replace")


class PosPaymentMethod(models.Model):
    _inherit = "pos.payment.method"

    def _get_terminal_provider_selection(self):
        return super()._get_terminal_provider_selection() + [
            ("fr-caisse_ap_ip", self.env._("Caisse AP over IP (France only)"))
        ]

    fr_caisse_ap_ip_mode = fields.Selection(
        [("card", "Card"), ("check", "Check")],
        string="Payment Mode",
        default="card",
        help='Card for card payments. Check only for a "Check" payment method '
        "when a check printer (e.g. Ingenico i2200) is plugged into the terminal.",
    )
    fr_caisse_ap_ip_brand = fields.Selection(
        [("ingenico", "Ingenico or other brand"), ("pax", "PAX")],
        string="Terminal Brand",
        default="ingenico",
        help="Brand written on the payment terminal. PAX and Ingenico do not "
        "accept exactly the same request. With the wrong brand, the connection "
        "test works but an Ingenico terminal refuses every payment at once with "
        'the message "type d\'action demandé inconnu".',
    )
    fr_caisse_ap_ip_address = fields.Char(
        string="Caisse-AP Payment Terminal IP Address",
        help="IP address or DNS name used to reach the payment terminal. "
        'With the "Odoo server" transport, it is the address seen from the Odoo '
        "server, usually the port-forwarding server (e.g. 51.210.183.121). "
        'With the "Local relay" transport, it is the address of the terminal on '
        "the shop network (e.g. 172.17.240.136), shown in the network menu of "
        "the terminal (Ingenico: F > Telium Manager > Initialisation > Réseau).",
    )
    fr_caisse_ap_ip_port = fields.Integer(
        string="Caisse-AP Payment Terminal Port",
        help="TCP port of the Caisse-AP service. 8888 when connecting directly to "
        "the terminal; with a port-forwarding server, the port dedicated to this "
        "terminal (e.g. 12701).",
        default=8888,
    )
    fr_caisse_ap_ip_transport = fields.Selection(
        [
            ("server", "Odoo server"),
            ("relay", "Local relay on the POS computer"),
        ],
        string="Transport",
        default="server",
        help="How Odoo reaches the terminal. Odoo server: the Odoo server opens "
        "the connection (needs a route from the server to the terminal, e.g. port "
        "forwarding). Local relay: the POS browser sends the request to the "
        '"Relais Caisse-AP" program installed on the POS computer, which reaches '
        "the terminal on the shop network.",
    )
    fr_caisse_ap_ip_relay_url = fields.Char(
        string="Relay URL",
        default="http://localhost:8099",
        help="Address of the Relais Caisse-AP program on the POS computer. "
        "Keep http://localhost:8099 unless the port was changed in "
        "relais_caisse_ap.ini.",
    )

    @api.model
    def _load_pos_data_fields(self, config):
        field_names = super()._load_pos_data_fields(config)
        field_names.extend(
            [
                "fr_caisse_ap_ip_mode",
                "fr_caisse_ap_ip_transport",
                "fr_caisse_ap_ip_relay_url",
                "fr_caisse_ap_ip_address",
                "fr_caisse_ap_ip_port",
            ]
        )
        return field_names

    @api.constrains(
        "payment_provider", "fr_caisse_ap_ip_address", "fr_caisse_ap_ip_port"
    )
    def _check_fr_caisse_ap_ip(self):
        for method in self:
            if method.payment_provider == "fr-caisse_ap_ip":
                if not method.fr_caisse_ap_ip_address:
                    raise ValidationError(
                        self.env._(
                            "Caisse-AP payment terminal IP address is not set on "
                            "payment method '%s'.",
                            method.display_name,
                        )
                    )
                if not method.fr_caisse_ap_ip_port:
                    raise ValidationError(
                        self.env._(
                            "Caisse-AP payment terminal port is not set on "
                            "payment method '%s'.",
                            method.display_name,
                        )
                    )

                if (
                    method.fr_caisse_ap_ip_port < 1
                    or method.fr_caisse_ap_ip_port > 65535
                ):
                    raise ValidationError(
                        self.env._(
                            "Port %s for the payment terminal is not a valid TCP port.",
                            method.fr_caisse_ap_ip_port,
                        )
                    )

    @api.constrains(
        "payment_provider", "fr_caisse_ap_ip_transport", "fr_caisse_ap_ip_relay_url"
    )
    def _check_fr_caisse_ap_ip_relay_url(self):
        for method in self:
            url = method.fr_caisse_ap_ip_relay_url
            if (
                method.payment_provider == "fr-caisse_ap_ip"
                and method.fr_caisse_ap_ip_transport == "relay"
                and url
                and not url.startswith(("http://", "https://"))
            ):
                raise ValidationError(
                    self.env._(
                        "The relay URL '%(url)s' of payment method '%(method)s' "
                        "must start with http:// or https://.",
                        url=url,
                        method=method.display_name,
                    )
                )

    def _fr_caisse_ap_ip_prepare_msg(self, msg_dict):
        assert isinstance(msg_dict, dict)
        for tag, value in msg_dict.items():
            assert isinstance(tag, str)
            assert len(tag) == 2
            assert isinstance(value, str)
            assert len(value) >= 1
            assert len(value) <= 999
        msg_list = []
        # CZ tag: protocol version
        # Always start with tag CZ
        # the order of the other tags is unrelevant
        if "CZ" in msg_dict:
            version = msg_dict.pop("CZ")
        else:
            version = "0300"  # 0301 ??
        assert len(version) == 4
        msg_list.append(("CZ", version))
        msg_list += list(msg_dict.items())
        msg_str = "".join(
            [
                "".join([tag, str(len(value)).zfill(3), value])
                for (tag, value) in msg_list
            ]
        )
        return msg_str

    def _fr_caisse_ap_ip_prepare_message(self, data):
        self.ensure_one()
        amount = data.get("amount")
        currency_id = data["currency_id"]
        currency = self.env["res.currency"].browse(currency_id)
        cur_speed_map = {  # small speed-up, and works even if pycountry not installed
            "EUR": "978",
            "XPF": "953",
            "USD": "840",  # Only because it is the default currency
        }
        if currency.name in cur_speed_map:
            cur_num = cur_speed_map[currency.name]
        else:
            try:
                cur = pycountry.currencies.get(alpha_3=currency.name)
                cur_num = cur.numeric  # it returns a string
            except Exception as e:
                logger.error(
                    "pycountry doesn't support currency '%s'. Error: %s",
                    currency.name,
                    e,
                )
                return False
        # CJ identifiant protocole concert : no interest, but required
        # CA POS number
        msg_dict = {
            "CJ": "012345678901",
            "CA": "01",
            "CE": cur_num,
        }
        amount_compare = currency.compare_amounts(amount, 0)
        # CD Action type: 0=debit (regular payment) 1=credit (reimbursement)
        if not amount_compare:
            logger.warning("Amount for payment terminal is 0")
            error_msg = self.env._(
                "You are trying to send a null amount to the payment terminal!"
            )
            res = {
                "payment_status": "issue",
                "error_message": error_msg,
            }
            return res
        elif amount_compare < 0:
            msg_dict["CD"] = "1"  # credit i.e. reimbursement
            amount_positive = amount * -1
        else:
            msg_dict["CD"] = "0"  # debit i.e. regular payment
            amount_positive = amount
        if currency.decimal_places:
            amount_cent = amount_positive * (10**currency.decimal_places)
        else:
            amount_cent = amount_positive
        amount_str = str(int(round(amount_cent)))
        if len(amount_str) < 2:
            amount_str = amount_str.zfill(2)
        elif len(amount_str) > 12:
            logger.warning("Amount with cents %s is over the maximum.", amount_str)
            error_msg = self.env._(
                "You are trying to send amount %s cents to the payment terminal, "
                "but it is over the maximum!",
                amount_str,
            )
            res = {
                "payment_status": "issue",
                "error_message": error_msg,
            }
            return res
        msg_dict["CB"] = amount_str
        # BF partial payments: 0=refused 1=accepted
        # Recent Ingenico software refuses any request with this tag (AF=12),
        # see OCA/l10n-france commit 22046970. Kept for PAX, which works with it.
        if self.fr_caisse_ap_ip_brand == "pax":
            msg_dict["BF"] = "0"
        if self.fr_caisse_ap_ip_mode == "check":
            msg_dict["CC"] = "00C"
        return msg_dict

    def _fr_caisse_ap_ip_build_request(self, data):
        """Build the request from the POS data, shared by the server transport
        and the relay mode. Return (msg_dict, msg_str) or an error dict."""
        self.ensure_one()
        msg_dict = self._fr_caisse_ap_ip_prepare_message(data)
        if not isinstance(msg_dict, dict) or "payment_status" in msg_dict:
            return msg_dict or {
                "payment_status": "issue",
                "error_message": self.env._(
                    "Currency not supported by the Caisse-AP protocol."
                ),
            }
        return msg_dict, self._fr_caisse_ap_ip_prepare_msg(dict(msg_dict))

    def _fr_caisse_ap_ip_log_request(self, data, msg_dict):
        currency = self.env["res.currency"].browse(data["currency_id"])
        logger.info(
            "Sending %s %s %s %s cents to payment terminal %s:%s",
            msg_dict["CD"] == "1" and "reimbursement" or "payment",
            msg_dict.get("CC") == "00C" and "check" or "card",
            currency.name,
            msg_dict["CB"],
            self.fr_caisse_ap_ip_address,
            self.fr_caisse_ap_ip_port,
        )

    @api.model
    def fr_caisse_ap_ip_send_payment(self, data):
        """Method called by the JS code of this module (transport "server").

        Error before the bytes are sent: "issue" (a retry is safe). Error after:
        "unknown" (the customer may have been charged, the cashier must check
        the ticket of the terminal).
        """
        logger.debug("fr_caisse_ap_ip_send_payment data=%s", data)
        method = self.browse(data["payment_method_id"])
        built = method._fr_caisse_ap_ip_build_request(data)
        if isinstance(built, dict):
            return built
        msg_dict, msg_str = built
        ip_addr = method.fr_caisse_ap_ip_address
        port = method.fr_caisse_ap_ip_port
        method._fr_caisse_ap_ip_log_request(data, msg_dict)
        logger.debug("Data about to be sent to payment terminal: %s", msg_str)
        # The socket timeout is the POS timeout minus 3 seconds
        timeout_sec = data["timeout"] / 1000 - 3
        try:
            sock = socket.create_connection((ip_addr, port), timeout=CONNECT_TIMEOUT)
        except Exception as e:
            logger.warning("Cannot connect to payment terminal: %s", e)
            return {
                "payment_status": "issue",
                "error_message": self.env._(
                    "Failure in the connection to the payment terminal"
                    " on %(ip_addr)s port %(port)s: %(error)s.",
                    ip_addr=ip_addr,
                    port=port,
                    error=e,
                ),
            }
        answer = ""
        with sock:
            try:
                sock.settimeout(CONNECT_TIMEOUT)
                sock.sendall(msg_str.encode("ascii"))
                answer = read_tlv_answer(sock, timeout_sec)
            except Exception as e:
                logger.warning("Exception raised after sending to terminal: %s", e)
        return method._fr_caisse_ap_ip_finish(msg_dict, answer)

    @api.model
    def fr_caisse_ap_ip_prepare_request(self, data):
        """Relay mode: return what the POS must send to the local relay."""
        method = self.browse(data["payment_method_id"])
        built = method._fr_caisse_ap_ip_build_request(data)
        if isinstance(built, dict):
            return built
        msg_dict, msg_str = built
        method._fr_caisse_ap_ip_log_request(data, msg_dict)
        return {
            "message": msg_str,
            "host": method.fr_caisse_ap_ip_address,
            "port": method.fr_caisse_ap_ip_port,
            "timeout": int(data["timeout"]),
        }

    @api.model
    def fr_caisse_ap_ip_process_answer(self, data, answer):
        """Relay mode: interpret the answer read by the relay (same result as
        fr_caisse_ap_ip_send_payment)."""
        method = self.browse(data["payment_method_id"])
        built = method._fr_caisse_ap_ip_build_request(data)
        if isinstance(built, dict):
            return built
        return method._fr_caisse_ap_ip_finish(built[0], answer or "")

    def _fr_caisse_ap_ip_finish(self, msg_dict, answer):
        """Turn the raw answer (the request was sent) into the result for the
        POS."""
        logger.debug("Answer received from payment terminal: %s", mask_tlv(answer))
        res = self._fr_caisse_ap_ip_answer(answer, msg_dict)
        logger.debug(
            "Result sent back to POS: status=%s", res.get("payment_status")
        )
        return res

    @api.model
    def _fr_caisse_ap_ip_unknown(self, reason):
        return {
            "payment_status": "unknown",
            "error_message": self.env._(
                "The request was sent to the payment terminal but its answer is "
                "missing or unreadable (%s). Check the ticket of the terminal.",
                reason,
            ),
        }

    def fr_caisse_ap_ip_test_connection(self):
        """Open then close a TCP connection to the terminal. Send nothing."""
        self.ensure_one()
        host = self.fr_caisse_ap_ip_address
        port = self.fr_caisse_ap_ip_port
        try:
            with socket.create_connection((host, port), timeout=TEST_TIMEOUT):
                pass
        except Exception as e:
            logger.info("Connection test to %s:%s failed: %s", host, port, e)
            return {
                "ok": False,
                "message": self.env._(
                    "Cannot reach %(host)s port %(port)s from the Odoo server: "
                    "%(error)s.",
                    host=host,
                    port=port,
                    error=e,
                ),
            }
        return {
            "ok": True,
            "message": self.env._(
                "Connection to %(host)s port %(port)s succeeded (nothing was "
                "sent to the terminal).",
                host=host,
                port=port,
            ),
        }

    def _fr_caisse_ap_ip_answer(self, answer, msg_dict):
        answer_dict = self._fr_caisse_ap_ip_parse_answer(answer)
        if answer_dict is None:
            return self._fr_caisse_ap_ip_unknown(
                self.env._("empty or unreadable answer")
            )
        if answer_dict.get("AE") == "10":
            check_res = self._fr_caisse_ap_ip_check_answer(answer_dict, msg_dict)
            if isinstance(check_res, dict):
                return check_res
            res = self._fr_caisse_ap_ip_prepare_success(answer_dict)
        elif answer_dict.get("AE") == "01":
            res = self._fr_caisse_ap_ip_prepare_failure(answer_dict)
        else:
            res = self._fr_caisse_ap_ip_unknown(
                self.env._("invalid action status AE=%s", answer_dict.get("AE"))
            )
        return res

    def _fr_caisse_ap_ip_check_answer(self, answer_dict, msg_dict):
        tag_dict = {
            "CA": {"fixed_size": True, "required": True, "label": "caisse"},
            "CB": {"fixed_size": False, "required": True, "label": "amount"},
            "CD": {"fixed_size": True, "required": True, "label": "action pay/reimb"},
            "CE": {"fixed_size": True, "required": True, "label": "currency"},
        }
        # The request was sent: an inconsistent answer is "unknown", not a
        # safe-to-retry "issue"
        fail_res = {
            "payment_status": "unknown",
        }
        for tag, props in tag_dict.items():
            if props["required"] and not answer_dict.get(tag):
                fail_res["error_message"] = self.env._(
                    "Caisse AP IP protocol: tag %s is required but it is "
                    "not present in the answer from the terminal. "
                    "This should never happen!",
                    tag,
                )
                return fail_res
            if (
                props["fixed_size"]
                and answer_dict.get(tag)
                and answer_dict[tag] != msg_dict[tag]
            ):
                fail_res["error_message"] = self.env._(
                    "Caisse AP IP protocol: Tag %(label)s (%(tag)s) has value "
                    "%(request_val)s in the query and %(answer_val)s in the "
                    "answer, but these values should be identical. "
                    "This should never happen!",
                    label=props["label"],
                    tag=tag,
                    request_val=msg_dict[tag],
                    answer_val=answer_dict[tag],
                )
                return fail_res
            elif not props["fixed_size"] and answer_dict.get(tag):
                strip_answer = answer_dict[tag].lstrip("0")
                if msg_dict[tag].lstrip("0") != strip_answer:
                    fail_res["error_message"] = self.env._(
                        "Caisse AP IP protocol: Tag %(label)s (%(tag)s) has value "
                        "%(request_val)s in the request and %(answer_val)s in the "
                        "answer, but these values should be identical. "
                        "This should never happen!",
                        label=props["label"],
                        tag=tag,
                        request_val=msg_dict[tag],
                        answer_val=strip_answer,
                    )
                    return fail_res
        return True

    def _fr_caisse_ap_ip_prepare_success(self, answer_dict):
        card_type_list = []
        cc_labels = {
            "1": "CB contact",
            "B": "CB sans contact",
            "C": "Chèque",
            "2": "Amex contact",
            "D": "Amex sans contact",
            "3": "CB Enseigne",
            "5": "Cofinoga",
            "6": "Diners",
            "7": "CB-Pass",
            "8": "Franfinance",
            "9": "JCB",
            "A": "Banque Accord",
            "I": "CPEI",
            "E": "CMCIC-Pay TPE",
            "U": "CUP",
            "0": "Autres",
        }
        ci_labels = {
            "0": "indifférent",
            "1": "contact",
            "2": "sans contact",
            "3": "piste",
            "4": "saisie manuelle",
        }
        ticket = False
        if answer_dict.get("CC") and len(answer_dict["CC"]) == 3:
            cc_tag = answer_dict["CC"].lstrip("0")
            cc_label = cc_labels.get(cc_tag, self.env._("unknown"))
            card_type_list.append(
                self.env._(
                    "Application %(label)s (code %(code)s)", label=cc_label, code=cc_tag
                )
            )
            ticket = self.env._("Card type: %s", cc_label)
        if answer_dict.get("CI") and len(answer_dict["CI"]) == 1:
            card_type_list.append(
                self.env._(
                    "Read mode: %(label)s (code %(code)s)",
                    label=ci_labels.get(answer_dict["CI"], self.env._("unknown")),
                    code=answer_dict["CI"],
                )
            )

        transaction_tags = ["AA", "AB", "AC", "AI", "CD"]
        transaction_id = "|".join(
            [
                "-".join([tag, answer_dict[tag]])
                for tag in transaction_tags
                if answer_dict.get(tag)
            ]
        )

        res = {
            "payment_status": "success",
            "transaction_id": transaction_id,
            "card_type": " - ".join(card_type_list),
            "ticket": ticket,
        }
        logger.info(
            "Received success answer from payment terminal (card_type: %s)",
            res["card_type"],
        )
        return res

    def _fr_caisse_ap_ip_prepare_failure(self, answer_dict):
        label = None
        error_msg = self.env._("The payment transaction has failed.")
        af_labels = {
            "00": "Inconnu",
            "01": "Transaction autorisé",
            "02": "Appel phonie",
            "03": "Forçage",
            "04": "Refusée",
            "05": "Interdite",
            "06": "Abandon",
            "07": "Non aboutie",
            "08": "Opération non effectuée Time-out saisie",
            "09": "Opération non effectuée erreur format message",
            "10": "Opération non effectuée erreur sélection",
            "11": "Opération non effectuée Abandon Opérateur",
            "12": "Opération non effectuée type d’action demandé inconnu",
            "13": "Devise non supportée",
        }
        if answer_dict.get("AF") and answer_dict["AF"] in af_labels:
            label = af_labels[answer_dict["AF"]]
            error_msg = self.env._("The payment transaction has failed: %s", label)
        res = {
            "payment_status": "failure",
            "error_message": error_msg,
        }
        logger.info("Failure answer from payment terminal (failure report: %s)", label)
        return res

    def _fr_caisse_ap_ip_parse_answer(self, data_str):
        """Return the answer as a dict, or None if it is empty or unreadable."""
        logger.debug("Received raw data: %s", mask_tlv(data_str))
        pairs = split_tlv(data_str) if data_str else None
        if not pairs:
            return None
        return dict(pairs)

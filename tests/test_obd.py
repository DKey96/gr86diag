import unittest

from gr86diag.core import DiagnosticError
from gr86diag.obd import read_powertrain_dtcs


class Adapter:
    def __init__(self, reply, reject=None):
        self.reply = reply
        self.reject = reject
        self.calls = []

    def command(self, command):
        self.calls.append(command)
        if command == self.reject:
            return "?"
        if command == "03":
            return self.reply
        return command + "\rOK"


class StoredEmissionCodes(unittest.TestCase):
    def test_interleaved_ecus_padding_and_echo(self):
        elm = Adapter("03\r\n7E8 10 0A 43 04 04 20 01 33\r"
                      "7E9 02 43 00 AA AA AA AA AA\r"
                      "7E8 21 03 00 C1 00 AA AA AA")
        self.assertEqual(read_powertrain_dtcs(elm), {
            "7E8": ["P0420", "P0133", "P0300", "U0100"], "7E9": [],
        })
        self.assertEqual([cmd for cmd in elm.calls if not cmd.startswith("AT")], ["03"])
        self.assertLess(elm.calls.index("ATM0"), elm.calls.index("ATTP6"))
        self.assertEqual(elm.calls[-1], "ATD")

    def test_nonzero_report_from_secondary_ecu(self):
        elm = Adapter("7E8 02 43 00\r7EB 06 43 02 52 34 AB CD")
        self.assertEqual(read_powertrain_dtcs(elm), {"7E8": [], "7EB": ["C1234", "B2BCD"]})

    def test_no_data_bad_count_or_incomplete_response_is_an_error(self):
        for reply in [
            "", "03", "NO DATA", "CAN ERROR", "SEARCHING...", "43 00",
            "7E8 03 7F 03 22", "7E8 02 43 00\r7E9 03 7F 03 78",
            "7E8 04 43 00 01 33", "7E8 02 43 01",
            "7E8 04 43 01 00 00", "7E8 04 43 01",
            "7E8 10 0A 43 04 01 33 01 33",
            "7E8 10 0A 43 04 01 33 01 33\r7E8 22 01 33 01 33",
            "7E8 02 43 00\rBUFFER FULL",
            "7E8 02 43 00\r7E8 02 43 00",
            "7DF 02 43 00",
        ]:
            with self.subTest(reply=reply), self.assertRaises(DiagnosticError):
                read_powertrain_dtcs(Adapter(reply))

    def test_unsupported_configuration_stops_before_request(self):
        elm = Adapter("7E8 02 43 00", reject="ATH1")
        with self.assertRaisesRegex(DiagnosticError, "ATH1"):
            read_powertrain_dtcs(elm)
        self.assertNotIn("03", elm.calls)
        self.assertEqual(elm.calls[-1], "ATD")

    def test_sequence_wrap(self):
        payload = bytes([0x43, 60] + [0x01, 0x33] * 60)
        lines = ["7E8 10 7A " + payload[:6].hex(" ")]
        for sequence, offset in enumerate(range(6, len(payload), 7), 1):
            lines.append(f"7E8 {0x20 | (sequence & 15):02X} " + payload[offset:offset + 7].hex(" "))
        self.assertEqual(read_powertrain_dtcs(Adapter("\r".join(lines))), {"7E8": ["P0133"] * 60})

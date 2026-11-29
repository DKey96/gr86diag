import unittest

from gr86diag.core import DiagnosticError
from gr86diag.telemetry import read_temperatures


# Capture data from OBDb / Toyota-GR86, CC BY-SA 4.0:
# https://creativecommons.org/licenses/by-sa/4.0/
# Source revision is cited in gr86diag.telemetry. The MY2023 capture has been
# reformatted with CR line endings; the published measurement is 7 °C in slot 3.
CAPTURE = "7582A1007611600002F\r7582A21000000000000"
ENGINE_REPLY = "7E8 06 41 00 BE 3E B8 13 00"


class FakeElm:
    def __init__(self, sample=CAPTURE, *, overrides=None):
        self.replies = {"0100": ENGINE_REPLY, "2116": sample, **(overrides or {})}
        self.commands = []

    def command(self, command):
        self.commands.append(command)
        return command + "\r" + self.replies.get(command, "OK")


class TemperatureTests(unittest.TestCase):
    def test_2023_capture_and_vehicle_requests(self):
        elm = FakeElm()
        result = read_temperatures(elm)
        self.assertEqual(result["slot_temperatures_c"], [None, None, 7, None, None])
        self.assertEqual(result["raw_slot_hex"], ["00", "00", "2F", "00", "00"])
        self.assertIn(CAPTURE, result["raw_response"])
        vehicle_commands = [cmd for cmd in elm.commands if not cmd.startswith("AT")]
        self.assertEqual(vehicle_commands, ["0100", "2116"])
        self.assertEqual(elm.commands[-1], "ATD")

    def test_separate_wire_slots_from_padding(self):
        sample = "758 2A 10 07 61 16 01 28 2A\r\n758 2A 21 2D 30 AA AA AA AA"
        result = read_temperatures(FakeElm(sample))
        self.assertEqual(result["slot_temperatures_c"], [-39, 0, 2, 5, 8])

    def test_search_banner_requires_a_real_engine_positive_reply(self):
        elm = FakeElm(overrides={"0100": "SEARCHING...\r" + ENGINE_REPLY})
        self.assertEqual(read_temperatures(elm)["slot_temperatures_c"][2], 7)
        for raw in ("SEARCHING...", "SEARCHING...\rNO DATA", ENGINE_REPLY + "\rSEARCHING..."):
            elm = FakeElm(overrides={"0100": raw})
            with self.subTest(raw=raw), self.assertRaises(DiagnosticError):
                read_temperatures(elm)
            self.assertNotIn("2116", elm.commands)

    def test_reject_bad_reply(self):
        for sample in (
            "",
            "NO DATA",
            "7582A037F2112000000",
            CAPTURE.replace("758", "751", 1),
            CAPTURE.replace("2A21", "F121"),
            CAPTURE.replace("1007", "1008"),
            CAPTURE.replace("6116", "6115"),
            CAPTURE.replace("2A21", "2A22"),
            CAPTURE[:-2],
            CAPTURE + "\rSTOPPED",
            CAPTURE + "\r" + CAPTURE,
        ):
            with self.subTest(sample=sample):
                elm = FakeElm(sample)
                with self.assertRaises(DiagnosticError):
                    read_temperatures(elm)
                self.assertEqual(elm.commands[-1], "ATD")

    def test_all_unavailable(self):
        result = read_temperatures(FakeElm(CAPTURE.replace("2F", "00")))
        self.assertEqual(result["slot_temperatures_c"], [None] * 5)

    def test_setup_and_preflight_fail_closed(self):
        for command, reply in (("ATCEA2A", "?"), ("0100", "7E8 41 00 AB CD")):
            with self.subTest(command=command):
                elm = FakeElm(overrides={command: reply})
                with self.assertRaises(DiagnosticError):
                    read_temperatures(elm)
                self.assertNotIn("2116", elm.commands)
                self.assertEqual(elm.commands[-1], "ATD")

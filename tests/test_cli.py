import io
import json
import tempfile
import unittest
from collections import deque
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from gr86diag.cli import main


OBD_SETUP = [(command, f"{command}\rOK") for command in ("ATD", "ATTP6", "ATH0", "ATCAF1")]
WIFI_PORT = "socket://192.168.0.10:35000"


class TestCLI(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.state = Path(directory.name) / "state.json"
        self.backup = Path(directory.name) / "before.json"
        self.register = [
            "--mock",
            str(self.state),
            "register",
            "--ids",
            "5D10A01",
            "5D10A02",
            "5D10A03",
            "5D10A04",
        ]

    def invoke(self, args):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            exit_code = main(args)
        return exit_code, stdout.getvalue(), stderr.getvalue()

    def invoke_with_adapter(self, args, exchanges, *, port="test-port"):
        expected = deque(exchanges)
        incoming = deque()

        def write(data):
            self.assertFalse(incoming, "the previous response was not fully consumed")
            self.assertTrue(expected, f"unexpected adapter command {data!r}")
            command, response = expected.popleft()
            self.assertEqual(data, f"{command}\r".encode("ascii"))
            incoming.extend(bytes([byte]) for byte in f"{response}\r>".encode("ascii"))
            return len(data)

        with patch("serial.serial_for_url") as serial:
            adapter = serial.return_value
            adapter.write.side_effect = write
            adapter.read.side_effect = lambda size: incoming.popleft()
            result = self.invoke([*args, "--port", port, "--baud", "9600"])

            self.assertFalse(expected, f"commands not sent: {list(expected)}")
            self.assertFalse(incoming, "trailing adapter response")
            serial.assert_called_once_with(port, baudrate=9600, timeout=0.15, write_timeout=2)
            adapter.close.assert_called_once()
        return result

    def test_vehicle_info_verifies_can_protocol_and_supported_pid_replies(self):
        exchanges = [
            *OBD_SETUP,
            ("0100", "0100\rSEARCHING...\r41 00 BE 3E B8 13\r410098180001"),
            ("ATDP", "ATDP\rISO 15765-4 (CAN 11/500)"),
        ]

        code, output, error = self.invoke_with_adapter(["vehicle", "info"], exchanges, port=WIFI_PORT)

        self.assertEqual(code, 0, error)
        self.assertEqual(json.loads(output), {
            "protocol": "ISO 15765-4 (CAN 11/500)",
            "supported_pid_responses": ["41 00 BE 3E B8 13", "41 00 98 18 00 01"],
        })

    def test_vehicle_info_rejects_missing_or_invalid_pid_replies(self):
        for reply in ("NO DATA", "41 00 BE 3E B8", "7F 01 11"):
            with self.subTest(reply=reply):
                exchanges = [*OBD_SETUP, ("0100", reply)]
                code, output, error = self.invoke_with_adapter(["vehicle", "info"], exchanges)

                self.assertEqual(code, 2)
                self.assertEqual(output, "")
                self.assertIn("41 00", error)
                self.assertIn(reply, error)

    def test_vehicle_info_requires_successful_adapter_setup(self):
        exchanges = [OBD_SETUP[0], ("ATTP6", "?")]

        code, output, error = self.invoke_with_adapter(["vehicle", "info"], exchanges)

        self.assertEqual(code, 2)
        self.assertEqual(output, "")
        self.assertIn("ATTP6", error)

    def test_vehicle_info_rejects_unexpected_reported_protocol(self):
        exchanges = [
            *OBD_SETUP,
            ("0100", "41 00 BE 3E B8 13"),
            ("ATDP", "ISO 15765-4 (CAN 29/500)"),
        ]

        code, output, error = self.invoke_with_adapter(["vehicle", "info"], exchanges)

        self.assertEqual(code, 2)
        self.assertEqual(output, "")
        self.assertIn("CAN 29/500", error)

    def test_vehicle_info_rejects_mock_mode_without_opening_serial(self):
        with patch("serial.serial_for_url") as serial:
            code, _, error = self.invoke(["--mock", str(self.state), "vehicle", "info", "--port", "test-port"])

        self.assertEqual(code, 2)
        self.assertIn("Do not combine --mock with vehicle info", error)
        serial.assert_not_called()

    def test_probe_sends_only_adapter_local_queries(self):
        exchanges = [("ATI", "ELM327 v1.5"), ("ATRV", "12.6V"), ("ATDP", "AUTO")]

        for port in ("test-port", WIFI_PORT):
            with self.subTest(port=port):
                code, output, error = self.invoke_with_adapter(["probe"], exchanges, port=port)

                self.assertEqual(code, 0, error)
                self.assertEqual(json.loads(output), dict(exchanges))

    def test_short_help_returns_success(self):
        code, output, _ = self.invoke(["-h"])

        self.assertEqual(code, 0)
        self.assertIn("analyze-trace", output)

    def test_register_requires_four_ids(self):
        code, _, error = self.invoke(self.register[:-1])

        self.assertEqual(code, 2)
        self.assertIn("--ids", error)
        self.assertFalse(self.state.exists())

    def test_register_defaults_to_a_dry_run(self):
        code, output, _ = self.invoke(self.register)
        plan = json.loads(output)

        self.assertEqual(code, 0)
        self.assertEqual(plan["target_bank"], 2)
        self.assertFalse(plan["apply"])
        self.assertFalse(self.state.exists())

    def test_apply_rejects_noninteractive_input(self):
        with patch("sys.stdin.isatty", return_value=False):
            code, _, error = self.invoke([*self.register, "--apply", "--backup", str(self.backup)])

        self.assertEqual(code, 2)
        self.assertIn("Interactive confirmation required", error)
        self.assertFalse(self.backup.exists())
        self.assertFalse(self.state.exists())

    def test_confirmed_mock_apply_backs_up_and_preserves_other_bank(self):
        args = [*self.register, "--apply", "--backup", str(self.backup)]
        with patch("sys.stdin", io.StringIO("REGISTER BANK 2\n")) as stdin:
            with patch.object(stdin, "isatty", return_value=True):
                code, output, _ = self.invoke(args)

        self.assertEqual(code, 0)
        self.assertIn("Type REGISTER BANK 2 to continue:", output)
        self.assertIn('"verified": true', output)
        before = json.loads(self.backup.read_text())["state"]
        after = json.loads(self.state.read_text())
        self.assertEqual(after["main"], before["main"])
        self.assertEqual(after["second"], ["05D10A01", "05D10A02", "05D10A03", "05D10A04"])

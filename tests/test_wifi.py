import socket
import unittest
from unittest.mock import patch

from gr86diag.wifi import WifiELM, WifiELMError


class AdapterSocket:
    """Replay TCP chunks, checking that only the expected commands are sent."""

    def __init__(self, exchanges):
        self.exchanges = list(exchanges)
        self.pending = []
        self.closed = False

    def settimeout(self, seconds):
        assert seconds > 0

    def sendall(self, value):
        assert not self.pending, "Previous response was not consumed"
        command, self.pending = self.exchanges.pop(0)
        assert value == command + b"\r", (value, command)

    def recv(self, size):
        if not self.pending:
            raise socket.timeout()
        return self.pending.pop(0)

    def close(self):
        self.closed = True


def handshake():
    return [(b"ATE1", [b">", b"ELM327 v1.5\r\r>\rATE1\rOK\r>"]),
            (b"ATI", [b"ATI\rEL", b"M327 v1.5\r", b"\r>"])]


class WifiTests(unittest.TestCase):
    def connect(self, exchanges):
        adapter = AdapterSocket(exchanges)
        patcher = patch("gr86diag.wifi.socket.create_connection", return_value=adapter)
        connector = patcher.start()
        self.addCleanup(patcher.stop)
        return adapter, connector, WifiELM("192.168.0.10")

    def test_local_probe_without_vehicle_command(self):
        adapter, connector, device = self.connect(
            handshake() + [(b"ATRV", [b"ATRV\r\n12.4V\r\n>"])])
        with device as elm:
            self.assertEqual(elm.probe(), {"identity": "ELM327 v1.5", "voltage": "12.4V"})
        connector.assert_called_once_with(("192.168.0.10", 35000), 4.0)
        self.assertTrue(adapter.closed)
        self.assertEqual(adapter.exchanges, [])

    def test_command_returns_raw_and_rejects_injection(self):
        adapter, _, device = self.connect(
            handshake() + [(b"03", [b"03\r43 00", b" 00\r\r>"])])
        with device as elm:
            for value in ("", " ", "\r", "03\r04", "AT\nI", "ＡＴＩ", "x" * 129):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    elm.command(value)
            self.assertEqual(elm.command("03"), "03\r43 00 00\r\r")
        self.assertFalse(adapter.exchanges)

    def test_startup_banner_alone_cannot_supply_identity(self):
        adapter, _, device = self.connect(
            [(b"ATE1", [b"OK\r>"]), (b"ATI", [b"ELM327 v1.5\r>"])])
        with self.assertRaisesRegex(WifiELMError, "echoed ATI"):
            with device:
                pass
        self.assertTrue(adapter.closed)

    def test_framing_failures_close_stream(self):
        for chunks in ([b""], [b"partial"], [b">"], [b"03\rOK\r>>"],
                       [b"\xff\r>"], [b"x" * 2048] * 33):
            with self.subTest(first_chunk=chunks[0][:12]):
                adapter, _, device = self.connect(handshake() + [(b"03", chunks.copy())])
                with device as elm:
                    with self.assertRaises(OSError):
                        elm.command("03")
                    self.assertTrue(adapter.closed)
                    with self.assertRaisesRegex(WifiELMError, "closed"):
                        elm.command("03")

    def test_invalid_voltage(self):
        _, _, device = self.connect(handshake() + [(b"ATRV", [b"ATRV\r?\r>"])])
        with device as elm:
            with self.assertRaisesRegex(WifiELMError, "input voltage"):
                elm.probe()

    def test_trickling_data_cannot_extend_the_deadline(self):
        adapter, _, device = self.connect(handshake() + [(b"03", [b"a", b"b", b"c"])])
        with device as elm:
            with patch("gr86diag.wifi.time.monotonic", side_effect=[0, 0, 3.9, 4.1]):
                with self.assertRaisesRegex(WifiELMError, "Timed out"):
                    elm.command("03")
        self.assertTrue(adapter.closed)

    def test_bounded_timeout_and_port(self):
        for port in (0, 65536):
            with self.assertRaises(ValueError):
                WifiELM("127.0.0.1", port)
        for timeout in (0, -1, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                WifiELM("127.0.0.1", timeout=timeout)

"""Prompt-framed ELM327 commands over the adapter's Wi-Fi TCP connection."""

from __future__ import annotations

import ipaddress
import math
import re
import socket
import time


class WifiELMError(OSError):
    """The adapter connection or its response could not be verified."""


_COMMAND = re.compile(r"[A-Za-z0-9]+(?: [A-Za-z0-9]+)*", re.ASCII)
_RESPONSE_LIMIT = 65536


def _lines(raw: str) -> list[str]:
    return [line.strip() for line in raw.splitlines() if line.strip()]


class WifiELM:
    """One synchronous connection. Callers supply fixed diagnostic operations."""

    def __init__(self, host: str, port: int = 35000, *, timeout: float = 4.0):
        self.host = str(ipaddress.ip_address(host))
        if not 1 <= port <= 65535:
            raise ValueError("TCP port must be between 1 and 65535")
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Timeout must be positive and finite")
        self.port = port
        self.timeout = timeout
        self._sock: socket.socket | None = None
        self._identity: str | None = None

    def __enter__(self) -> WifiELM:
        if self._sock is not None:
            raise WifiELMError("Wi-Fi ELM connection is already open")
        try:
            self._sock = socket.create_connection((self.host, self.port), self.timeout)
            # A Wi-Fi bridge may send a startup banner or prompt. Enable echo so
            # the subsequent ATI response can be linked to our own command.
            self._exchange("ATE1", startup=True)
            identity = _lines(self.command("ATI"))
            if (len(identity) != 2 or identity[0].upper() != "ATI" or
                    identity[1].upper() in {"?", "OK", "ERROR", "NO DATA", "STOPPED"}):
                raise WifiELMError("Could not confirm the echoed ATI command and adapter identity")
            self._identity = identity[1]
            return self
        except BaseException:
            self.close()
            raise

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()

    def close(self) -> None:
        if self._sock is not None:
            self._sock.close()
            self._sock = None
        self._identity = None

    def command(self, command: str) -> str:
        """Return the raw ASCII response, excluding the prompt. Never repeat on error."""
        if len(command) > 128 or not _COMMAND.fullmatch(command):
            raise ValueError("Expected one non-empty ASCII ELM command")
        return self._exchange(command)

    def _exchange(self, command: str, *, startup: bool = False) -> str:
        connection = self._sock
        if connection is None:
            raise WifiELMError("Wi-Fi ELM connection is closed")
        deadline = time.monotonic() + self.timeout
        pending = bytearray()
        received = 0
        try:
            connection.settimeout(self.timeout)
            connection.sendall(command.encode("ascii") + b"\r")
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError
                connection.settimeout(remaining)
                chunk = connection.recv(2048)
                if not chunk:
                    raise WifiELMError(f"Adapter disconnected before completing {command}")
                received += len(chunk)
                if received > _RESPONSE_LIMIT:
                    raise WifiELMError(f"Oversize adapter response to {command}")
                pending.extend(chunk)
                while b">" in pending:
                    frame, _, pending = pending.partition(b">")
                    raw = frame.decode("ascii")
                    lines = _lines(raw)
                    if startup and [line.upper() for line in lines] not in (["OK"], ["ATE1", "OK"]):
                        continue
                    if not lines or pending.strip(b"\r\n"):
                        raise WifiELMError(f"Unexpected extra or empty adapter frame for {command}")
                    return raw
        except TimeoutError as exc:
            self.close()
            raise WifiELMError(f"Timed out waiting for the adapter prompt for {command}") from exc
        except UnicodeDecodeError as exc:
            self.close()
            raise WifiELMError(f"Non-ASCII adapter response to {command}") from exc
        except OSError:
            # An incomplete frame may still arrive. Never use this stream again.
            self.close()
            raise

    def probe(self) -> dict[str, str]:
        """Adapter identity and measured input voltage. No vehicle request is sent."""
        if self._identity is None:
            raise WifiELMError("Open the Wi-Fi ELM connection before probing")
        lines = _lines(self.command("ATRV"))
        if lines and lines[0].upper() == "ATRV":
            lines = lines[1:]
        if len(lines) != 1 or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?\s*[vV]", lines[0]):
            raise WifiELMError("Adapter did not return an input voltage for ATRV")
        return {"identity": self._identity, "voltage": lines[0]}

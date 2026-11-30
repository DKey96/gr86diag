from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from pathlib import Path

import click

from .core import DiagnosticError, MockBackend, RealBackend, apply, plan
from .core import backup as save_backup
from .trace import analyze
from .transport import ELM

ADAPTER_PORT_HELP = "Serial device path or Wi-Fi adapter URL (socket://HOST:PORT)."


@click.group(context_settings={"help_option_names": ["-h", "--help"]}, no_args_is_help=False)
@click.option(
    "--mock", "mock_path", type=click.Path(path_type=Path), help="Explicitly simulate using a local JSON state file"
)
@click.pass_context
def cli(ctx: click.Context, mock_path: Path | None) -> None:
    """GR86 diagnostic toolkit. Live TPMS reads and writes are disabled."""
    ctx.obj = mock_path


def select_backend(mock_path: Path | None) -> MockBackend | RealBackend:
    if mock_path is None:
        return RealBackend()
    return MockBackend(mock_path)


def show(data: object) -> None:
    click.echo(json.dumps(data, indent=2))


@cli.command()
def ports() -> None:
    """List serial ports."""
    from serial.tools.list_ports import comports

    show([{"port": port.device, "description": port.description} for port in comports()])


@cli.command()
@click.option("--port", required=True, help=ADAPTER_PORT_HELP)
@click.option("--baud", type=int, default=115200, show_default=True, help="For serial connections.")
@click.pass_obj
def probe(mock_path: Path | None, port: str, baud: int) -> None:
    """Read adapter identity and voltage without sending ECU commands."""
    if mock_path is not None:
        raise DiagnosticError("Do not combine --mock with probe")
    with ELM(port, baud) as elm:
        show(elm.probe())


@cli.group()
def vehicle() -> None:
    """Run standard vehicle diagnostics."""


@vehicle.command("info")
@click.option("--port", required=True, help=ADAPTER_PORT_HELP)
@click.option("--baud", type=int, default=115200, show_default=True, help="For serial connections.")
@click.pass_obj
def vehicle_info(mock_path: Path | None, port: str, baud: int) -> None:
    """Check read-only OBD-II communication over 11-bit, 500 kbit/s CAN."""
    if mock_path is not None:
        raise DiagnosticError("Do not combine --mock with vehicle info")
    with ELM(port, baud) as elm:
        show(elm.check_obd())


@cli.command()
@click.pass_obj
def status(mock_path: Path | None) -> None:
    """Read both banks in mock mode."""
    backend = select_backend(mock_path)
    show({"mode": backend.mode, "state": backend.read().as_dict()})


@cli.command()
@click.option("--out", type=click.Path(path_type=Path), required=True)
@click.pass_obj
def backup(mock_path: Path | None, out: Path) -> None:
    """Save a backup in mock mode."""
    backend = select_backend(mock_path)
    save_backup(backend, out)
    show({"mode": backend.mode, "backup": str(out)})


@cli.command()
@click.option("--bank", type=click.IntRange(1, 2), default=2, show_default=True)
@click.option("--ids", nargs=4, required=True, metavar="ID1 ID2 ID3 ID4")
@click.option("--apply", "apply_changes", is_flag=True, help="Apply after interactive confirmation")
@click.option("--backup", "backup_path", type=click.Path(path_type=Path), help="Required with --apply")
@click.pass_obj
def register(
    mock_path: Path | None,
    bank: int,
    ids: tuple[str, ...],
    apply_changes: bool,
    backup_path: Path | None,
) -> None:
    """Plan or simulate registration. Defaults to a dry run."""
    backend = select_backend(mock_path)
    before, requested_ids = plan(backend, bank, ids)
    show(
        {
            "mode": backend.mode,
            "target_bank": bank,
            "before": before.as_dict(),
            "requested_ids": requested_ids,
            "apply": apply_changes,
        }
    )
    if not apply_changes:
        return
    if backup_path is None:
        raise DiagnosticError("--backup is mandatory for --apply")
    if not sys.stdin.isatty():
        raise DiagnosticError("Interactive confirmation required")
    expected = f"REGISTER BANK {bank}"
    try:
        confirmation = input(f"Type {expected} to continue: ")
    except EOFError as error:
        raise DiagnosticError(str(error)) from error
    if confirmation != expected:
        raise DiagnosticError("Cancelled")
    after = apply(backend, bank, requested_ids, before, backup_path)
    show({"mode": backend.mode, "verified": True, "state": after.as_dict()})


@cli.command("analyze-trace")
@click.argument("file", type=click.Path(path_type=Path))
@click.option("--ids", nargs=4, required=True, metavar="ID1 ID2 ID3 ID4")
def analyze_trace(file: Path, ids: tuple[str, ...]) -> int:
    """Inspect a candump text log offline."""
    with file.open() as stream:
        result = analyze(stream, ids)
    show(result)
    return 0 if result["parsed_frames"] else 2


def main(argv: Sequence[str] | None = None) -> int:
    try:
        return cli.main(args=argv, prog_name="gr86diag", standalone_mode=False) or 0
    except click.ClickException as error:
        error.show()
        return error.exit_code
    except (DiagnosticError, OSError, ValueError, ImportError, TypeError) as error:
        click.echo(f"ERROR: {error}", err=True)
        return 2
    except (click.Abort, KeyboardInterrupt):
        click.echo("Interrupted. If a write was attempted, inspect state before retrying.", err=True)
        return 130

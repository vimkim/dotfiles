#!/usr/bin/env python-modern
"""Interactively find listening ports with ss and fzf."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path


PROCESS_RE = re.compile(r'\("(?P<program>[^"]+)",pid=(?P<pid>\d+)')


@dataclass(frozen=True)
class SocketEntry:
    protocol: str
    state: str
    local_address: str
    port: int
    pid: str = "-"
    program: str = "-"


def parse_local_endpoint(endpoint: str) -> tuple[str, int] | None:
    """Split an ss local endpoint into its address and numeric port."""
    try:
        address, port_text = endpoint.rsplit(":", 1)
        port = int(port_text)
    except (ValueError, TypeError):
        return None

    if not 0 <= port <= 65535:
        return None

    if address.startswith("[") and address.endswith("]"):
        address = address[1:-1]

    return address, port


def process_title(pid: str) -> str | None:
    """Read argv[0], including application-set titles, without process arguments."""
    try:
        title = (Path("/proc") / pid / "cmdline").read_bytes().split(b"\0", 1)[0]
    except OSError:
        # A listener can exit or belong to an account whose cmdline is private.
        return None
    return " ".join(title.decode(errors="replace").split()) or None


def parse_processes(process_text: str, *, titles: dict[str, str | None] | None = None) -> tuple[str, str]:
    """Extract unique PIDs and names, resolving full titles when a cache is supplied."""
    matches = PROCESS_RE.findall(process_text)
    if not matches:
        return "-", "-"

    programs = []
    for program, pid in matches:
        if titles is not None:
            if pid not in titles:
                titles[pid] = process_title(pid)
            program = titles[pid] or program
        if program not in programs:
            programs.append(program)
    pids = list(dict.fromkeys(pid for _, pid in matches))
    return ",".join(pids), ",".join(programs)


def parse_ss_line(line: str, *, titles: dict[str, str | None] | None = None,
                  protocol: str | None = None) -> SocketEntry | None:
    """Parse an ss row, supplying the protocol when ss omits that column."""
    parts = line.split(maxsplit=6)
    # ss omits the protocol column when only TCP or UDP is selected.
    if protocol and parts and parts[0] not in ("tcp", "udp"):
        parts = f"{protocol} {line}".split(maxsplit=6)
    if len(parts) < 6:
        return None

    protocol, state, _, _, local_endpoint, _ = parts[:6]
    endpoint = parse_local_endpoint(local_endpoint)
    if endpoint is None:
        return None

    address, port = endpoint
    pid, program = parse_processes(parts[6] if len(parts) == 7 else "", titles=titles)
    return SocketEntry(
        protocol=protocol,
        state=state,
        local_address=address,
        port=port,
        pid=pid,
        program=program,
    )


def collect_entries(*, tcp: bool, udp: bool, use_sudo: bool = True) -> list[SocketEntry]:
    """Collect sockets, elevating only ss to read other users' process details."""
    ss_path = shutil.which("ss")
    if ss_path is None:
        raise RuntimeError("ss is not installed; install the iproute2 package")

    command = [ss_path, "-H", "-l", "-n", "-p"]
    if tcp:
        command.append("-t")
    if udp:
        command.append("-u")

    elevated = use_sudo and os.geteuid() != 0
    if elevated:
        command = ["sudo", "--", *command]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=True,
        )
    except FileNotFoundError as error:
        if elevated:
            raise RuntimeError(
                "sudo is not installed; use --no-sudo to list ports without full process details"
            ) from error
        raise RuntimeError("ss is not installed; install the iproute2 package") from error
    except subprocess.CalledProcessError as error:
        detail = error.stderr.strip() or f"exit status {error.returncode}"
        if elevated:
            raise RuntimeError(
                f"sudo ss failed: {detail}; use --no-sudo to list ports without full process details"
            ) from error
        raise RuntimeError(f"ss failed: {detail}") from error

    titles: dict[str, str | None] = {}
    protocol = None if tcp and udp else ("tcp" if tcp else "udp")
    entries = filter(
        None,
        (parse_ss_line(line, protocol=protocol, titles=titles) for line in result.stdout.splitlines()),
    )
    return sorted(
        entries,
        key=lambda entry: (
            entry.port,
            entry.protocol,
            entry.local_address,
            entry.program,
            entry.pid,
        ),
    )


def format_entry(entry: SocketEntry) -> str:
    return (
        f"{entry.port:>5}  "
        f"{entry.protocol:<5}  "
        f"{entry.state:<8}  "
        f"{entry.local_address:<24.24}  "
        f"{entry.pid:<10.10}  "
        f"{entry.program}"
    )


def build_fzf_command(query: str) -> list[str]:
    command = [
        "fzf",
        "--no-sort",
        "--layout=reverse",
        "--border",
        "--cycle",
        "--exit-0",
        "--info=inline",
        "--prompt=ports> ",
        "--header= PORT  PROTO  STATE     LOCAL ADDRESS             PID         APPLICATION",
    ]
    if query:
        command.extend(["--query", query])
    return command


def select_entry(entries: Sequence[SocketEntry], query: str) -> SocketEntry | None:
    """Run fzf and return the entry matching its selected display row."""
    if shutil.which("fzf") is None:
        raise RuntimeError("fzf is not installed")

    rows = [format_entry(entry) for entry in entries]
    result = subprocess.run(
        build_fzf_command(query),
        input="\n".join(rows) + "\n",
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode in (1, 130) or not result.stdout.strip():
        return None
    if result.returncode != 0:
        detail = result.stderr.strip() or f"exit status {result.returncode}"
        raise RuntimeError(f"fzf failed: {detail}")

    selected_row = result.stdout.rstrip("\n")
    try:
        return entries[rows.index(selected_row)]
    except ValueError as error:
        raise RuntimeError("fzf returned an unknown selection") from error


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fuzzily find listening TCP and bound UDP ports.",
        epilog="Uses sudo for socket collection to show other users' PID and application details.",
    )
    protocols = parser.add_argument_group("protocol filters")
    protocols.add_argument("-t", "--tcp", action="store_true", help="show only TCP")
    protocols.add_argument("-u", "--udp", action="store_true", help="show only UDP")
    parser.add_argument(
        "--no-sudo",
        action="store_true",
        help="collect without sudo; other users' process details may be unavailable",
    )
    parser.add_argument(
        "query",
        nargs="*",
        help="initial fuzzy-search query",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    tcp = args.tcp or not args.udp
    udp = args.udp or not args.tcp

    try:
        entries = collect_entries(tcp=tcp, udp=udp, use_sudo=not args.no_sudo)
        if not entries:
            print("No listening TCP or bound UDP ports found.", file=sys.stderr)
            return 0

        selected = select_entry(entries, " ".join(args.query))
    except KeyboardInterrupt:
        return 130
    except RuntimeError as error:
        print(f"ports: {error}", file=sys.stderr)
        return 1

    if selected is not None:
        print(selected.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

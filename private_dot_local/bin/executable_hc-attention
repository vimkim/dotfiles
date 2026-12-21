#!/usr/bin/env python3
"""Navigate hc-tui workspaces with agents that need attention."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
import os
import re
import subprocess
import sys
import unicodedata
import uuid


class AttentionError(Exception):
    pass


@dataclass(frozen=True)
class AgentTerminal:
    space_key: str
    space_label: str
    tab_id: str
    address: str
    app: str
    state: str


@dataclass(frozen=True)
class Decision:
    terminal: AgentTerminal
    eligible: bool
    reason: str


def quoted(value: str) -> str:
    encoded = json.dumps(value, ensure_ascii=False)
    return "".join(
        json.dumps(ch, ensure_ascii=True)[1:-1]
        if unicodedata.category(ch) in {"Cc", "Cf", "Cs", "Zl", "Zp"}
        else ch
        for ch in encoded
    )


def hc_env() -> dict[str, str]:
    env = dict(os.environ)
    if not env.get("HC_SOCKET") and env.get("HC_TERMINAL_SOCKET"):
        env["HC_SOCKET"] = env["HC_TERMINAL_SOCKET"]
    return env


class HcRpc:
    """Newline-delimited JSON-RPC 2.0 client over `hc connect`."""

    def __init__(self, timeout: float = 5.0) -> None:
        self.timeout = timeout
        self._seq = 0
        self._env = hc_env()

    def call_many(self, requests: list[tuple[str, dict]]) -> list[dict]:
        envelopes = []
        ids = []
        for method, params in requests:
            self._seq += 1
            req_id = f"hc-attention:{self._seq}"
            ids.append(req_id)
            envelopes.append(
                json.dumps(
                    {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params},
                    separators=(",", ":"),
                )
            )
        payload = "\n".join(envelopes) + "\n"
        try:
            proc = subprocess.run(
                ["hc", "connect"],
                input=payload,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                env=self._env,
            )
        except OSError as exc:
            raise AttentionError(f"failed to run hc connect: {exc}") from exc
        except subprocess.TimeoutExpired as exc:
            raise AttentionError("hc connect timed out") from exc

        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
            raise AttentionError(f"hc connect failed: {detail}")

        by_id: dict[str, dict] = {}
        for line in proc.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError as exc:
                raise AttentionError(f"invalid JSON from hc connect: {exc}") from exc
            if isinstance(msg, dict) and msg.get("id") is not None:
                by_id[str(msg["id"])] = msg

        results: list[dict] = []
        for (method, _), req_id in zip(requests, ids):
            msg = by_id.get(req_id)
            if not msg:
                raise AttentionError(f"missing response for {method}")
            if "error" in msg and msg["error"] is not None:
                err = msg["error"]
                kind = ""
                if isinstance(err, dict):
                    data = err.get("data")
                    if isinstance(data, dict) and data.get("kind"):
                        kind = str(data["kind"])
                    message = str(err.get("message") or kind or err)
                else:
                    message = str(err)
                raise AttentionError(f"{method} failed ({kind}): {message}" if kind else f"{method} failed: {message}")
            result = msg.get("result")
            if not isinstance(result, dict):
                raise AttentionError(f"{method} returned non-object result")
            results.append(result)
        return results

    def call(self, method: str, params: dict) -> dict:
        return self.call_many([(method, params)])[0]


def term_num(address: str) -> int:
    tail = address.rsplit("/", 1)[-1]
    if tail.startswith("t"):
        try:
            return int(tail[1:])
        except ValueError:
            pass
    return 0


def split_machine(address: str) -> tuple[str, str]:
    if "/" in address:
        machine, local = address.split("/", 1)
        return machine, local
    return "", address


def is_opaque_hex(value: str) -> bool:
    return len(value) == 32 and all(ch in "0123456789abcdefABCDEF" for ch in value)


def basename(path: str) -> str:
    trimmed = path.rstrip("/")
    if not trimmed:
        return path
    return trimmed.rsplit("/", 1)[-1] or path


def collect_app_tree_terminals(node: object, machine: str, out: list[str]) -> None:
    if not isinstance(node, dict):
        return
    if node.get("type") == "block":
        content = node.get("content")
        if isinstance(content, dict) and isinstance(content.get("terminal"), str):
            raw = content["terminal"]
            out.append(f"{machine}/{raw}" if machine else raw)
        return
    children = node.get("children")
    if isinstance(children, list):
        for child in children:
            collect_app_tree_terminals(child, machine, out)
    floats = node.get("floating")
    if isinstance(floats, list):
        for fl in floats:
            if isinstance(fl, dict):
                content = fl.get("content")
                if isinstance(content, dict) and isinstance(content.get("terminal"), str):
                    raw = content["terminal"]
                    out.append(f"{machine}/{raw}" if machine else raw)


def effective_display_state(terminal: dict) -> tuple[str, str] | None:
    status = terminal.get("status")
    if not isinstance(status, dict):
        return None
    raw_state = status.get("state")
    if not isinstance(raw_state, str) or not raw_state:
        return None
    app = str(status.get("app") or terminal.get("name") or "agent")
    labels = terminal.get("labels") if isinstance(terminal.get("labels"), dict) else {}
    try:
        seen = int(labels.get("herdr.seen", 0))
    except (TypeError, ValueError):
        seen = 0
    try:
        turn = int(terminal.get("turn", 0))
    except (TypeError, ValueError):
        turn = 0

    if raw_state == "blocked":
        state = "blocked"
    elif raw_state == "working":
        state = "working"
    elif raw_state in {"done", "idle"}:
        state = "done" if turn > seen else "idle"
    else:
        state = "unknown"
    return app, state


def space_identity(terminal: dict) -> tuple[str, str]:
    address = str(terminal.get("address") or "")
    machine, _ = split_machine(address)
    labels = terminal.get("labels") if isinstance(terminal.get("labels"), dict) else {}
    herdr_space = labels.get("herdr.space")
    fg = terminal.get("foreground") if isinstance(terminal.get("foreground"), dict) else {}
    folder = str(fg.get("cwd") or terminal.get("cwd") or "")
    if isinstance(herdr_space, str) and herdr_space:
        key = f"{machine}:space:{herdr_space}"
        if not is_opaque_hex(herdr_space) and not (herdr_space.startswith("sp") and is_opaque_hex(herdr_space[2:])):
            label = herdr_space
        else:
            label = basename(folder) or herdr_space
        return key, label
    key = f"{machine}:cwd:{terminal.get('cwd') or folder}"
    return key, basename(str(terminal.get("cwd") or folder)) or address


def is_closed_in_hc_tui(terminal: dict, hc_tui_doc: object) -> bool:
    if not isinstance(hc_tui_doc, dict):
        return False
    closed = hc_tui_doc.get("closed")
    if not isinstance(closed, dict):
        return False
    address = str(terminal.get("address") or "")
    if address not in closed:
        return False
    entry = closed[address]
    if isinstance(entry, dict) and "created_ms" in entry:
        return entry.get("created_ms") == terminal.get("created_ms")
    if isinstance(entry, int):
        return entry == terminal.get("created_ms")
    return True


def is_nested_worker(terminal: dict) -> bool:
    parent = terminal.get("parent")
    if not parent:
        return False
    labels = terminal.get("labels") if isinstance(terminal.get("labels"), dict) else {}
    return "herdr.space" not in labels and "herdr.tab" not in labels


def build_spaces(
    terminals: list[dict],
    herdr_app_doc: object,
    hc_tui_doc: object,
) -> tuple[list[tuple[str, list[AgentTerminal]]], dict[str, str]]:
    """Reconstruct hc-tui sidebar space order and map every placed terminal -> space_key."""
    live_by_addr: dict[str, dict] = {}
    for term in terminals:
        if not isinstance(term, dict):
            continue
        addr = term.get("address")
        if not isinstance(addr, str) or not addr:
            continue
        if term.get("state") == "finished":
            continue
        if is_closed_in_hc_tui(term, hc_tui_doc):
            continue
        live_by_addr[addr] = term

    used: set[str] = set()
    ordered_spaces: list[tuple[str, list[AgentTerminal]]] = []
    space_index_by_key: dict[str, int] = {}
    terminal_to_space: dict[str, str] = {}

    def ensure_space(space_key: str) -> int:
        if space_key not in space_index_by_key:
            space_index_by_key[space_key] = len(ordered_spaces)
            ordered_spaces.append((space_key, []))
        return space_index_by_key[space_key]

    if isinstance(herdr_app_doc, dict) and isinstance(herdr_app_doc.get("spaces"), list):
        for space in herdr_app_doc["spaces"]:
            if not isinstance(space, dict):
                continue
            sid = str(space.get("id") or "")
            if not sid:
                continue
            sname = str(space.get("name") or "") or basename(str(space.get("folder") or "")) or sid
            tabs = space.get("tabs")
            if not isinstance(tabs, list):
                continue
            space_key = f":app_space:{sid}"
            space_terms: list[AgentTerminal] = []
            has_any_live = False
            for tab in tabs:
                if not isinstance(tab, dict):
                    continue
                tid = str(tab.get("id") or "")
                addrs: list[str] = []
                collect_app_tree_terminals(tab.get("root"), "", addrs)
                for addr in addrs:
                    term = live_by_addr.get(addr)
                    if term is None or addr in used:
                        continue
                    used.add(addr)
                    has_any_live = True
                    terminal_to_space[addr] = space_key
                    disp = effective_display_state(term)
                    if disp is not None:
                        app, state = disp
                        space_terms.append(AgentTerminal(space_key, sname, tid, addr, app, state))
            if has_any_live:
                idx = ensure_space(space_key)
                ordered_spaces[idx][1].extend(space_terms)

    rest = [t for addr, t in live_by_addr.items() if addr not in used]
    rest.sort(key=lambda t: (int(t.get("created_ms") or 0), term_num(str(t.get("address") or "")), str(t.get("address") or "")))

    for term in rest:
        if is_nested_worker(term):
            continue
        addr = str(term["address"])
        space_key, space_label = space_identity(term)
        idx = ensure_space(space_key)
        terminal_to_space[addr] = space_key
        labels = term.get("labels") if isinstance(term.get("labels"), dict) else {}
        tab_id = str(labels.get("herdr.tab") or "default")
        disp = effective_display_state(term)
        if disp is not None:
            app, state = disp
            ordered_spaces[idx][1].append(AgentTerminal(space_key, space_label, tab_id, addr, app, state))

    return ordered_spaces, terminal_to_space


RULE = re.compile(r"^\s*─{3,}\s*$")
PROMPT = re.compile(r"^\s*❯")
CONTROL = re.compile(
    r"^\s*(?:⏵⏵|▶▶|⏸|⏵|▶)\s+.*·\s*(?:[1-9]\d*)\s+(?:shells?|(?:background |running )?agents?|(?:background |running )?tasks?)(?:\s*$|\s*·)",
    re.I,
)
LIVE_ACTIVITY = re.compile(
    r"^\s*[✻✽✶✳✢✣⠂⠐⠄⠠⠁⠈⠈⠙⠹⠸⠼⠴⠦⠧⠇⠏*·]?\s*(?:Waiting for [1-9]\d* background agents? to finish|[1-9]\d* MCP tasks? still running)\s*[.…]*\s*$",
    re.I,
)


def claude_activity(text: str, custom: re.Pattern[str] | None) -> str:
    lines = text.splitlines()
    box = None
    for end in range(len(lines) - 1, -1, -1):
        if RULE.match(lines[end]):
            for start in range(end - 1, -1, -1):
                if RULE.match(lines[start]):
                    if any(PROMPT.match(line) for line in lines[start + 1 : end]):
                        box = (start, end)
                    break
            break
    if box is None:
        return "unverified"
    start, end = box
    footer = lines[end + 1 :]
    if any(CONTROL.search(line) for line in footer):
        return "claude_busy"
    if custom and any(custom.search(line) for line in footer):
        return "claude_busy"
    above = next((line for line in reversed(lines[:start]) if line.strip()), "")
    if LIVE_ACTIVITY.match(above):
        return "claude_busy"
    if not any(re.match(r"^\s*(?:⏵⏵|▶▶|⏸|⏵|▶)\s+", line) for line in footer):
        return "unverified"
    return "eligible"


def read_screen(address: str) -> str:
    proc = subprocess.run(
        ["hc", "read", "--lines", "60", address],
        capture_output=True,
        text=True,
        timeout=3,
        env=hc_env(),
    )
    if proc.returncode != 0:
        raise AttentionError(f"hc read failed for {address}")
    return proc.stdout


def decide(
    agent: AgentTerminal,
    states: set[str],
    include_busy: bool,
    custom: re.Pattern[str] | None,
) -> Decision:
    if agent.state not in states:
        return Decision(agent, False, "state_excluded")
    if agent.state == "blocked" or "claude" not in agent.app.lower() or include_busy:
        return Decision(agent, True, "eligible")
    if agent.state not in {"idle", "done"}:
        return Decision(agent, True, "eligible")
    try:
        reason = claude_activity(read_screen(agent.address), custom)
    except (AttentionError, OSError, subprocess.TimeoutExpired):
        reason = "unverified"
    return Decision(agent, reason != "claude_busy", reason)


def send_focus_request(rpc: HcRpc, address: str) -> None:
    payload = {
        "schema": 1,
        "id": str(uuid.uuid4()),
        "target": {"terminal": address},
    }
    for attempt in range(4):
        doc = rpc.call("doc.get", {"name": "hc-tui-focus"})
        version = int(doc.get("version") or 0)
        try:
            rpc.call(
                "doc.set",
                {"name": "hc-tui-focus", "version": version, "value": payload},
            )
            return
        except AttentionError as exc:
            if "conflict" in str(exc).lower() and attempt < 3:
                continue
            raise


def failure(message: str, json_output: bool) -> None:
    if json_output:
        print(
            json.dumps(
                {"ok": False, "error": {"code": "ATTENTION_ERROR", "message": message}},
                ensure_ascii=True,
            ),
            file=sys.stderr,
        )
    else:
        print(f"hc-attention: {quoted(message)}", file=sys.stderr)


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        failure(message, "--json" in sys.argv[1:])
        self.exit(2)


def main(argv: list[str] | None = None) -> int:
    parser = Parser(
        description=__doc__,
        epilog="Exit codes: 0 success, 1 runtime or configuration failure, 2 invalid command syntax.",
    )
    parser.add_argument("command", choices=("next", "previous", "list"))
    parser.add_argument("--terminal", help="current terminal address (default: HC_FOCUSED_TERMINAL or HC_TERMINAL_ID)")
    parser.add_argument("--json", action="store_true", help="return JSON")
    parser.add_argument("--quiet", action="store_true", help="suppress successful text output")
    parser.add_argument("--states", default="idle,done,blocked", help="comma-separated states")
    parser.add_argument("--include-busy-claude", action="store_true", help="ignore Claude background activity")
    parser.add_argument("--claude-busy-pattern", help="additional regex matched only in the current footer")
    args = parser.parse_args(argv)

    try:
        states = {s.strip() for s in args.states.split(",") if s.strip()}
        if not states or not states <= {"idle", "done", "blocked", "working", "unknown"}:
            raise AttentionError("invalid --states; use idle, done, blocked, working, or unknown")
        try:
            custom = re.compile(args.claude_busy_pattern) if args.claude_busy_pattern else None
        except re.error as exc:
            raise AttentionError(f"invalid --claude-busy-pattern: {exc}") from exc

        rpc = HcRpc()
        term_res, app_res, tui_res = rpc.call_many(
            [
                ("terminal.list", {"all": False}),
                ("doc.get", {"name": "herdr-app"}),
                ("doc.get", {"name": "hc-tui"}),
            ]
        )
        terminals = term_res.get("terminals")
        if not isinstance(terminals, list):
            raise AttentionError("terminal.list returned invalid terminals")

        ordered_spaces, terminal_to_space = build_spaces(
            terminals,
            app_res.get("value"),
            tui_res.get("value"),
        )

        chosen: Decision | None = None
        decisions: list[Decision] = []
        if args.command == "list":
            decisions = [
                decide(agent, states, args.include_busy_claude, custom)
                for _, agents in ordered_spaces
                for agent in agents
            ]
        else:
            current = (
                args.terminal
                or os.environ.get("HC_FOCUSED_TERMINAL")
                or os.environ.get("HC_TERMINAL_ID")
                or ""
            ).strip()
            current_space = terminal_to_space.get(current)
            space_keys = [sk for sk, _ in ordered_spaces]
            if not current or current_space not in space_keys:
                raise AttentionError("invoking terminal is missing from hc sidebar")
            index = space_keys.index(current_space)
            step = 1 if args.command == "next" else -1
            priority = {"blocked": 0, "done": 1, "idle": 2}
            for offset in range(1, len(ordered_spaces)):
                _, agents = ordered_spaces[(index + step * offset) % len(ordered_spaces)]
                for agent in sorted(agents, key=lambda a: priority.get(a.state, 3)):
                    decision = decide(agent, states, args.include_busy_claude, custom)
                    if decision.eligible:
                        send_focus_request(rpc, agent.address)
                        chosen = decision
                        break
                if chosen:
                    break

        data = (
            {"decisions": [asdict(d) for d in decisions]}
            if args.command == "list"
            else {"selected": asdict(chosen) if chosen else None}
        )
        if args.json:
            print(json.dumps({"ok": True, "data": data}, ensure_ascii=True))
        elif not args.quiet:
            items = decisions if args.command == "list" else ([chosen] if chosen else [])
            for d in items:
                t = d.terminal
                print(
                    f"{quoted(t.space_label)}, tab {quoted(t.tab_id)}, terminal {quoted(t.address)}: "
                    f"{quoted(t.state)} {d.reason}"
                )
            if args.command != "list" and not chosen:
                print("No other workspace needs attention.")
        if chosen and chosen.reason == "unverified":
            print("hc-attention: Claude activity could not be verified", file=sys.stderr)
        return 0
    except (AttentionError, KeyError, TypeError, ValueError) as exc:
        failure(str(exc), args.json)
        return 1


if __name__ == "__main__":
    sys.exit(main())

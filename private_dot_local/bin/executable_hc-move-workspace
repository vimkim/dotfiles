#!/usr/bin/env python3
"""Move the active hc-tui workspace one position up or down."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
import subprocess
import sys
from typing import Any
import uuid


class MoveError(Exception):
    pass


@dataclass
class TabInfo:
    raw_id: str
    tab_id: str
    name: str
    has_label: bool
    terminals: list[str]


@dataclass
class SpaceInfo:
    from_app: bool
    raw_id: str
    space_id: str
    label: str
    custom_name: bool
    folder: str
    tabs: list[TabInfo]


def hc_env() -> dict[str, str]:
    env = dict(os.environ)
    if not env.get("HC_SOCKET") and env.get("HC_TERMINAL_SOCKET"):
        env["HC_SOCKET"] = env["HC_TERMINAL_SOCKET"]
    return env


class HcRpc:
    """Newline-delimited JSON-RPC 2.0 client over `hc connect`."""

    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout
        self._seq = 0
        self._env = hc_env()

    def call_many(self, requests: list[tuple[str, dict]]) -> list[dict]:
        envelopes = []
        ids = []
        for method, params in requests:
            self._seq += 1
            req_id = f"hc-move:{self._seq}"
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
            raise MoveError(f"failed to run hc connect: {exc}") from exc
        except subprocess.TimeoutExpired as exc:
            raise MoveError("hc connect timed out") from exc

        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
            raise MoveError(f"hc connect failed: {detail}")

        by_id: dict[str, dict] = {}
        for line in proc.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError as exc:
                raise MoveError(f"invalid JSON from hc connect: {exc}") from exc
            if isinstance(msg, dict) and msg.get("id") is not None:
                by_id[str(msg["id"])] = msg

        results: list[dict] = []
        for (method, _), req_id in zip(requests, ids):
            msg = by_id.get(req_id)
            if not msg:
                raise MoveError(f"missing response for {method}")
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
                raise MoveError(f"{method} failed ({kind}): {message}" if kind else f"{method} failed: {message}")
            result = msg.get("result")
            if not isinstance(result, dict):
                raise MoveError(f"{method} returned non-object result")
            results.append(result)
        return results

    def call(self, method: str, params: dict) -> dict:
        return self.call_many([(method, params)])[0]


def identity(kind: str, raw_id: str) -> str:
    return f"{kind}:{len(raw_id)}:{raw_id}"


def split_machine(address: str) -> tuple[str, str]:
    if "/" in address:
        machine, local = address.split("/", 1)
        return machine, local
    return "", address


def term_num(address: str) -> int:
    tail = address.rsplit("/", 1)[-1]
    if tail.startswith("t"):
        try:
            return int(tail[1:])
        except ValueError:
            pass
    return 0


def is_opaque_hex(value: str) -> bool:
    return len(value) == 32 and all(ch in "0123456789abcdefABCDEF" for ch in value)


def is_opaque_space(value: str) -> bool:
    return is_opaque_hex(value) or (value.startswith("sp") and is_opaque_hex(value[2:]))


def is_opaque_tab(value: str) -> bool:
    return is_opaque_hex(value) or (value.startswith("tb") and is_opaque_hex(value[2:]))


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


def is_closed_in_hc_tui(terminal: dict, hc_tui_doc: object) -> bool:
    if not isinstance(hc_tui_doc, dict):
        return False
    closed = hc_tui_doc.get("closed")
    if not isinstance(closed, dict):
        return False
    addr = str(terminal.get("address") or "")
    if addr not in closed:
        return False
    entry = closed[addr]
    if isinstance(entry, dict) and "created_ms" in entry:
        return entry.get("created_ms") == terminal.get("created_ms")
    if isinstance(entry, int):
        return entry == terminal.get("created_ms")
    return True


def is_nested_worker(terminal: dict) -> bool:
    if not terminal.get("parent"):
        return False
    labels = terminal.get("labels") if isinstance(terminal.get("labels"), dict) else {}
    return "herdr.space" not in labels and "herdr.tab" not in labels


def where_space_label(terminal: dict) -> str:
    labels = terminal.get("labels")
    if not isinstance(labels, dict):
        return ""
    where = labels.get("where")
    if not isinstance(where, str) or " / " not in where:
        return ""
    return where.split(" / ", 1)[0].strip()


def foreground_cwd_label(terminal: dict) -> str:
    fg = terminal.get("foreground")
    if not isinstance(fg, dict):
        return ""
    fg_cwd = fg.get("cwd")
    if not isinstance(fg_cwd, str) or not fg_cwd.strip():
        return ""
    return basename(fg_cwd.strip())


def build_machine_spaces(
    terminals: list[dict],
    machine: str,
    herdr_app_doc: object,
    hc_tui_doc: object,
) -> tuple[list[SpaceInfo], dict[str, dict]]:
    live_by_addr: dict[str, dict] = {}
    for term in terminals:
        if not isinstance(term, dict):
            continue
        addr = term.get("address")
        if not isinstance(addr, str) or not addr:
            continue
        term_machine, _ = split_machine(addr)
        if term_machine != machine:
            continue
        if term.get("state") == "finished" or is_closed_in_hc_tui(term, hc_tui_doc):
            continue
        live_by_addr[addr] = term

    used: set[str] = set()
    spaces: list[SpaceInfo] = []
    seen_space_ids: set[str] = set()

    if isinstance(herdr_app_doc, dict) and isinstance(herdr_app_doc.get("spaces"), list):
        for raw_space in herdr_app_doc["spaces"]:
            if not isinstance(raw_space, dict):
                continue
            sid_raw = str(raw_space.get("id") or "")
            if not sid_raw:
                continue
            space_id = identity("space", sid_raw)
            if space_id in seen_space_ids:
                continue
            seen_space_ids.add(space_id)
            raw_tabs = raw_space.get("tabs")
            if not isinstance(raw_tabs, list):
                continue
            mapped_tabs: list[TabInfo] = []
            seen_tab_ids: set[str] = set()
            for raw_tab in raw_tabs:
                if not isinstance(raw_tab, dict):
                    continue
                tid_raw = str(raw_tab.get("id") or "")
                tab_id = f"{space_id}/{identity('tab', tid_raw)}"
                if tab_id in seen_tab_ids:
                    continue
                seen_tab_ids.add(tab_id)
                addrs: list[str] = []
                collect_app_tree_terminals(raw_tab.get("root"), machine, addrs)
                live_addrs = [a for a in addrs if a in live_by_addr and a not in used]
                if live_addrs:
                    used.update(live_addrs)
                    tname = str(raw_tab.get("name") or "")
                    mapped_tabs.append(
                        TabInfo(
                            raw_id=tid_raw,
                            tab_id=tab_id,
                            name=tname,
                            has_label=True,
                            terminals=live_addrs,
                        )
                    )
            if mapped_tabs:
                name = str(raw_space.get("name") or "")
                folder = str(raw_space.get("folder") or "")
                label = name if name else (basename(folder) or sid_raw)
                spaces.append(
                    SpaceInfo(
                        from_app=True,
                        raw_id=sid_raw,
                        space_id=space_id,
                        label=label,
                        custom_name=bool(name),
                        folder=folder,
                        tabs=mapped_tabs,
                    )
                )

    rest = [t for addr, t in live_by_addr.items() if addr not in used]
    rest.sort(key=lambda t: (int(t.get("created_ms") or 0), term_num(str(t.get("address") or "")), str(t.get("address") or "")))

    fallback_by_space_id: dict[str, SpaceInfo] = {}
    for term in rest:
        if is_nested_worker(term):
            continue
        addr = str(term["address"])
        labels = term.get("labels") if isinstance(term.get("labels"), dict) else {}
        fg = term.get("foreground") if isinstance(term.get("foreground"), dict) else {}
        folder = str(term.get("cwd") or fg.get("cwd") or "")
        herdr_space = labels.get("herdr.space")
        if isinstance(herdr_space, str) and herdr_space:
            raw_sid = herdr_space
            space_id = identity("space", raw_sid)
            custom_name = not is_opaque_space(raw_sid)
            label = raw_sid if custom_name else (basename(folder) or raw_sid)
        else:
            raw_sid = ""
            space_id = identity("cwd", folder)
            custom_name = False
            label = basename(folder) or addr

        space_info = fallback_by_space_id.get(space_id)
        if space_info is None:
            space_info = SpaceInfo(
                from_app=False,
                raw_id=raw_sid,
                space_id=space_id,
                label=label,
                custom_name=custom_name,
                folder=folder,
                tabs=[],
            )
            fallback_by_space_id[space_id] = space_info
            spaces.append(space_info)

        herdr_tab = labels.get("herdr.tab")
        if isinstance(herdr_tab, str) and herdr_tab:
            raw_tid = herdr_tab
            has_label = True
            tab_name = "" if is_opaque_tab(raw_tid) else raw_tid
        else:
            raw_tid = "!default"
            has_label = False
            tab_name = ""
        tab_id = f"{space_id}/{identity('tab', raw_tid)}"
        existing_tab = next((tb for tb in space_info.tabs if tb.tab_id == tab_id), None)
        if existing_tab is None:
            space_info.tabs.append(
                TabInfo(
                    raw_id=raw_tid,
                    tab_id=tab_id,
                    name=tab_name,
                    has_label=has_label,
                    terminals=[addr],
                )
            )
        else:
            existing_tab.terminals.append(addr)

    return spaces, live_by_addr


def resolve_space_label(space: SpaceInfo, live_by_addr: dict[str, dict]) -> str:
    space_terms = [
        live_by_addr[addr]
        for tab in space.tabs
        for addr in tab.terminals
        if addr in live_by_addr
    ]
    for term in space_terms:
        where_label = where_space_label(term)
        if where_label:
            return where_label
    if space.custom_name and space.label:
        return space.label
    for term in space_terms:
        fg_label = foreground_cwd_label(term)
        if fg_label:
            return fg_label
    return space.label


def make_app_tab_entry(tab_raw: str, name: str, local_addrs: list[str]) -> dict:
    children = [
        {
            "content": {"terminal": local_addr},
            "id": f"adopt:p:{local_addr}",
            "type": "block",
        }
        for local_addr in local_addrs
    ]
    return {
        "id": tab_raw,
        "name": name,
        "root": {
            "children": children,
            "id": tab_raw,
            "type": "row",
        },
    }


def make_app_space_entry(space: SpaceInfo) -> dict:
    space_raw = space.raw_id or uuid.uuid4().hex
    tabs = []
    for tab in space.tabs:
        local_addrs = [split_machine(addr)[1] for addr in tab.terminals]
        tab_raw = tab.raw_id if tab.has_label else "!default"
        tabs.append(make_app_tab_entry(tab_raw, tab.name, local_addrs))
    return {
        "id": space_raw,
        "name": space.label if space.custom_name else "",
        "folder": space.folder,
        "tabs": tabs,
    }


def find_terminal_space_index(spaces: list[SpaceInfo], target: str) -> int:
    for idx, space in enumerate(spaces):
        for tab in space.tabs:
            if target in tab.terminals:
                return idx
    raise MoveError(f"invoking terminal {target!r} not found in active hc spaces")


def move_workspace(
    rpc: HcRpc,
    target: str,
    direction: str,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    machine, _ = split_machine(target)
    for attempt in range(4):
        app_params: dict[str, Any] = {"name": "herdr-app"}
        if machine:
            app_params["on"] = machine
        term_res, tui_res, app_res = rpc.call_many(
            [
                ("terminal.list", {"all": False}),
                ("doc.get", {"name": "hc-tui"}),
                ("doc.get", app_params),
            ]
        )
        terminals = term_res.get("terminals")
        if not isinstance(terminals, list):
            raise MoveError("terminal.list returned invalid terminals")

        raw_app_doc = app_res.get("value")
        version = int(app_res.get("version") or 0)
        visible_spaces, live_by_addr = build_machine_spaces(
            terminals, machine, raw_app_doc, tui_res.get("value")
        )
        cur_idx = find_terminal_space_index(visible_spaces, target)
        labels = [resolve_space_label(sp, live_by_addr) for sp in visible_spaces]
        neighbor_idx = cur_idx - 1 if direction == "up" else cur_idx + 1

        if neighbor_idx < 0 or neighbor_idx >= len(visible_spaces):
            cur_sp = visible_spaces[cur_idx]
            return {
                "ok": True,
                "dry_run": dry_run,
                "direction": direction,
                "moved": False,
                "source_terminal": target,
                "workspace_id": cur_sp.raw_id or cur_sp.space_id,
                "label": labels[cur_idx],
                "from_index": cur_idx,
                "to_index": cur_idx,
                "final_order": [
                    {
                        "workspace_id": sp.raw_id or sp.space_id,
                        "label": labels[i],
                    }
                    for i, sp in enumerate(visible_spaces)
                ],
            }

        doc = dict(raw_app_doc) if isinstance(raw_app_doc, dict) else {}
        spaces_list = [dict(s) if isinstance(s, dict) else s for s in (doc.get("spaces") or [])]

        doc_idx_by_visible_pos: dict[int, int] = {}
        workspace_ids = [sp.raw_id or sp.space_id for sp in visible_spaces]
        for vis_idx, sp in enumerate(visible_spaces):
            if sp.from_app:
                doc_idx = next(
                    (
                        i
                        for i, entry in enumerate(spaces_list)
                        if isinstance(entry, dict) and entry.get("id") == sp.raw_id
                    ),
                    None,
                )
                if doc_idx is None:
                    raise MoveError(f"workspace {sp.raw_id!r} missing from herdr-app")
                doc_idx_by_visible_pos[vis_idx] = doc_idx
            else:
                existing_idx = (
                    next(
                        (
                            i
                            for i, entry in enumerate(spaces_list)
                            if isinstance(entry, dict) and entry.get("id") == sp.raw_id
                        ),
                        None,
                    )
                    if sp.raw_id
                    else None
                )
                app_entry = make_app_space_entry(sp)
                if existing_idx is not None:
                    existing_entry = dict(spaces_list[existing_idx])
                    existing_tabs = list(existing_entry.get("tabs") or [])
                    existing_tabs.extend(app_entry["tabs"])
                    existing_entry["tabs"] = existing_tabs
                    spaces_list[existing_idx] = existing_entry
                    doc_idx_by_visible_pos[vis_idx] = existing_idx
                    workspace_ids[vis_idx] = str(existing_entry.get("id") or app_entry["id"])
                else:
                    spaces_list.append(app_entry)
                    doc_idx_by_visible_pos[vis_idx] = len(spaces_list) - 1
                    workspace_ids[vis_idx] = str(app_entry["id"])

        cur_doc_idx = doc_idx_by_visible_pos[cur_idx]
        neighbor_doc_idx = doc_idx_by_visible_pos[neighbor_idx]
        cur_entry = spaces_list.pop(cur_doc_idx)
        if cur_doc_idx < neighbor_doc_idx:
            neighbor_doc_idx -= 1
        insert_at = neighbor_doc_idx if direction == "up" else neighbor_doc_idx + 1
        spaces_list.insert(insert_at, cur_entry)

        if not dry_run:
            doc["spaces"] = spaces_list
            set_params: dict[str, Any] = {
                "name": "herdr-app",
                "version": version,
                "value": doc,
            }
            if machine:
                set_params["on"] = machine
            try:
                rpc.call("doc.set", set_params)
            except MoveError as exc:
                if "conflict" in str(exc).lower() and attempt < 3:
                    continue
                raise

        reordered_visible = list(range(len(visible_spaces)))
        moved_vis = reordered_visible.pop(cur_idx)
        reordered_visible.insert(neighbor_idx, moved_vis)

        return {
            "ok": True,
            "dry_run": dry_run,
            "direction": direction,
            "moved": True,
            "source_terminal": target,
            "workspace_id": workspace_ids[cur_idx],
            "label": labels[cur_idx],
            "from_index": cur_idx,
            "to_index": neighbor_idx,
            "final_order": [
                {
                    "workspace_id": workspace_ids[i],
                    "label": labels[i],
                }
                for i in reordered_visible
            ],
        }

    raise MoveError("failed to update herdr-app after retries")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Exit codes: 0 success, 1 runtime or configuration failure, 2 invalid usage.",
    )
    parser.add_argument("direction", choices=("up", "down"), help="Move the active workspace up or down.")
    parser.add_argument(
        "--terminal",
        help="Invoking terminal address (default: HC_FOCUSED_TERMINAL or HC_TERMINAL_ID).",
    )
    parser.add_argument("--dry-run", action="store_true", help="Compute move without mutating herdr-app.")
    parser.add_argument("--quiet", action="store_true", help="Suppress normal output.")
    parser.add_argument("--json", action="store_true", help="Print structured JSON summary to stdout.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        target = (
            args.terminal
            or os.environ.get("HC_FOCUSED_TERMINAL")
            or os.environ.get("HC_TERMINAL_ID")
            or ""
        ).strip()
        if not target:
            raise MoveError("no target terminal (--terminal, HC_FOCUSED_TERMINAL, or HC_TERMINAL_ID)")
        summary = move_workspace(HcRpc(), target, args.direction, dry_run=args.dry_run)
    except (MoveError, OSError, KeyError, TypeError, ValueError) as exc:
        if args.json:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"hc-move-workspace: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(summary, ensure_ascii=False))
        return 0

    if not args.quiet:
        prefix = "[dry-run] " if args.dry_run else ""
        if not summary["moved"]:
            print(f"{prefix}Workspace {summary['label']!r} is already at {args.direction} boundary")
        else:
            verb = "Would move" if args.dry_run else "Moved"
            print(
                f"{prefix}{verb} workspace {summary['label']!r} {args.direction} "
                f"({summary['from_index'] + 1} -> {summary['to_index'] + 1})"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

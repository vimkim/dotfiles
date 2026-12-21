#!/usr/bin/env python3
"""Sort hc-tui workspaces (commander top, general by name middle, CBRD-* bottom)."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from typing import Any
import uuid


COMMANDER_LABEL_RE = re.compile(r"^(?:herdr|hc)[-_\s]+commander$", re.IGNORECASE)
CBRD_LABEL_RE = re.compile(r"^CBRD-(\d+)(.*)$", re.IGNORECASE)
DIGIT_RUN_RE = re.compile(r"(\d+)")


class SortError(Exception):
    pass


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
            req_id = f"hc-sort:{self._seq}"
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
            raise SortError(f"failed to run hc connect: {exc}") from exc
        except subprocess.TimeoutExpired as exc:
            raise SortError("hc connect timed out") from exc

        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
            raise SortError(f"hc connect failed: {detail}")

        by_id: dict[str, dict] = {}
        for line in proc.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SortError(f"invalid JSON from hc connect: {exc}") from exc
            if isinstance(msg, dict) and msg.get("id") is not None:
                by_id[str(msg["id"])] = msg

        results: list[dict] = []
        for (method, _), req_id in zip(requests, ids):
            msg = by_id.get(req_id)
            if not msg:
                raise SortError(f"missing response for {method}")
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
                raise SortError(f"{method} failed ({kind}): {message}" if kind else f"{method} failed: {message}")
            result = msg.get("result")
            if not isinstance(result, dict):
                raise SortError(f"{method} returned non-object result")
            results.append(result)
        return results

    def call(self, method: str, params: dict) -> dict:
        return self.call_many([(method, params)])[0]


def natural_key(text: str) -> tuple[Any, ...]:
    parts = DIGIT_RUN_RE.split(text.casefold())
    return tuple(int(part) if index % 2 else part for index, part in enumerate(parts))


def workspace_sort_key(label: str, orig_idx: int, *, descending: bool) -> tuple[Any, ...]:
    stripped = label.strip()
    if COMMANDER_LABEL_RE.fullmatch(stripped):
        return (0, 0, 0, "", orig_idx)

    cbrd_match = CBRD_LABEL_RE.fullmatch(stripped)
    if cbrd_match:
        issue_num = int(cbrd_match.group(1))
        suffix_norm = cbrd_match.group(2).strip().lower()
        has_suffix = 1 if suffix_norm else 0
        num_key = -issue_num if descending else issue_num
        return (2, num_key, has_suffix, suffix_norm, orig_idx)

    return (1, 0, 0, natural_key(stripped), orig_idx)


def basename(path: str) -> str:
    trimmed = path.rstrip("/")
    if not trimmed:
        return path
    return trimmed.rsplit("/", 1)[-1] or path


def term_num(address: str) -> int:
    if address.startswith("t"):
        try:
            return int(address[1:])
        except ValueError:
            pass
    return 0


def is_opaque_hex(value: str) -> bool:
    return len(value) == 32 and all(ch in "0123456789abcdefABCDEF" for ch in value)


def is_opaque_space(value: str) -> bool:
    return is_opaque_hex(value) or (value.startswith("sp") and is_opaque_hex(value[2:]))


def is_opaque_tab(value: str) -> bool:
    return is_opaque_hex(value) or (value.startswith("tb") and is_opaque_hex(value[2:]))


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


def collect_app_tree_terminals(node: object, out: set[str]) -> None:
    if not isinstance(node, dict):
        return
    if node.get("type") == "block":
        content = node.get("content")
        if isinstance(content, dict) and isinstance(content.get("terminal"), str):
            out.add(content["terminal"])
        return
    for key in ("children", "floating"):
        items = node.get(key)
        if isinstance(items, list):
            for item in items:
                collect_app_tree_terminals(item, out)


def collect_app_tree_terminals_ordered(node: object, out: list[str]) -> None:
    """Collect terminal addresses from a layout tree in display order."""
    if not isinstance(node, dict):
        return
    if node.get("type") == "block":
        content = node.get("content")
        if isinstance(content, dict) and isinstance(content.get("terminal"), str):
            out.append(content["terminal"])
        return
    for key in ("children", "floating"):
        items = node.get(key)
        if isinstance(items, list):
            for item in items:
                collect_app_tree_terminals_ordered(item, out)


def collect_space_terminals(space: dict) -> list[str]:
    """Return unique terminal addresses in a space, preserving tab and pane order."""
    ordered: list[str] = []
    seen: set[str] = set()
    for tab in space.get("tabs") or []:
        if not isinstance(tab, dict):
            continue
        addrs: list[str] = []
        collect_app_tree_terminals_ordered(tab.get("root"), addrs)
        for addr in addrs:
            if addr not in seen:
                seen.add(addr)
                ordered.append(addr)
    return ordered


def where_space_label(terminal: dict) -> str:
    """Extract the sidebar space name from a terminal's `where` label."""
    labels = terminal.get("labels")
    if not isinstance(labels, dict):
        return ""
    where = labels.get("where")
    if not isinstance(where, str) or " / " not in where:
        return ""
    return where.split(" / ", 1)[0].strip()


def foreground_cwd_label(terminal: dict) -> str:
    """Extract the basename of a live terminal's current foreground cwd."""
    fg = terminal.get("foreground")
    if not isinstance(fg, dict):
        return ""
    fg_cwd = fg.get("cwd")
    if not isinstance(fg_cwd, str) or not fg_cwd.strip():
        return ""
    return basename(fg_cwd.strip())


def materialize_local_fallback_spaces(
    existing_spaces: list[dict],
    terminals: list[dict],
    hc_tui_doc: object,
) -> list[dict]:
    used: set[str] = set()
    existing_ids: set[str] = set()
    for sp in existing_spaces:
        if not isinstance(sp, dict):
            continue
        sid = sp.get("id")
        if isinstance(sid, str) and sid:
            existing_ids.add(sid)
        for tb in sp.get("tabs") or []:
            if isinstance(tb, dict):
                collect_app_tree_terminals(tb.get("root"), used)

    rest: list[dict] = []
    for term in terminals:
        if not isinstance(term, dict):
            continue
        addr = str(term.get("address") or "")
        if not addr or "/" in addr or addr in used:
            continue
        if term.get("state") == "finished" or is_closed_in_hc_tui(term, hc_tui_doc):
            continue
        if is_nested_worker(term):
            continue
        rest.append(term)

    rest.sort(key=lambda t: (int(t.get("created_ms") or 0), term_num(str(t.get("address") or "")), str(t.get("address") or "")))

    fallback_spaces: list[dict] = []
    by_key: dict[str, dict] = {}
    for term in rest:
        addr = str(term["address"])
        labels = term.get("labels") if isinstance(term.get("labels"), dict) else {}
        fg = term.get("foreground") if isinstance(term.get("foreground"), dict) else {}
        folder = str(term.get("cwd") or fg.get("cwd") or "")
        herdr_space = labels.get("herdr.space")
        if isinstance(herdr_space, str) and herdr_space:
            if herdr_space in existing_ids:
                continue
            key = f"space:{herdr_space}"
            space_raw = herdr_space
            custom_name = not is_opaque_space(herdr_space)
            name = herdr_space if custom_name else ""
        else:
            key = f"cwd:{folder}"
            space_raw = uuid.uuid4().hex
            name = ""

        sp_obj = by_key.get(key)
        if sp_obj is None:
            sp_obj = {
                "id": space_raw,
                "name": name,
                "folder": folder,
                "tabs": [],
            }
            by_key[key] = sp_obj
            fallback_spaces.append(sp_obj)

        herdr_tab = labels.get("herdr.tab")
        if isinstance(herdr_tab, str) and herdr_tab:
            tab_raw = herdr_tab
            tab_name = "" if is_opaque_tab(herdr_tab) else herdr_tab
        else:
            tab_raw = "!default"
            tab_name = ""

        block = {
            "content": {"terminal": addr},
            "id": f"adopt:p:{addr}",
            "type": "block",
        }
        existing_tab = next((tb for tb in sp_obj["tabs"] if tb["id"] == tab_raw), None)
        if existing_tab is None:
            sp_obj["tabs"].append(
                {
                    "id": tab_raw,
                    "name": tab_name,
                    "root": {
                        "children": [block],
                        "id": tab_raw,
                        "type": "row",
                    },
                }
            )
        else:
            existing_tab["root"]["children"].append(block)

    return fallback_spaces


def space_display_label(space: dict, live_by_addr: dict[str, dict] | None = None) -> str:
    """Resolve a space's display label, preferring live sidebar state over stale metadata."""
    space_terms = [
        live_by_addr[addr]
        for addr in (collect_space_terminals(space) if live_by_addr else ())
        if addr in live_by_addr
    ]
    for term in space_terms:
        where_label = where_space_label(term)
        if where_label:
            return where_label
    name = str(space.get("name") or "").strip()
    if name:
        return name
    for term in space_terms:
        fg_label = foreground_cwd_label(term)
        if fg_label:
            return fg_label
    folder = str(space.get("folder") or "").strip()
    if folder:
        return basename(folder)
    return str(space.get("id") or "")


def plan_moves(target_indices: list[int]) -> list[tuple[int, int, int]]:
    working = list(range(len(target_indices)))
    moves: list[tuple[int, int, int]] = []
    for target_pos, orig_idx in enumerate(target_indices):
        cur_pos = working.index(orig_idx)
        if cur_pos == target_pos:
            continue
        moves.append((cur_pos, target_pos, orig_idx))
        working.pop(cur_pos)
        working.insert(target_pos, orig_idx)
    return moves


def sort_workspaces(
    rpc: HcRpc,
    *,
    dry_run: bool = False,
    descending: bool = False,
) -> dict[str, Any]:
    for attempt in range(4):
        term_res, app_res, tui_res = rpc.call_many(
            [
                ("terminal.list", {"all": False}),
                ("doc.get", {"name": "herdr-app"}),
                ("doc.get", {"name": "hc-tui"}),
            ]
        )
        terminals = term_res.get("terminals")
        if not isinstance(terminals, list):
            raise SortError("terminal.list returned invalid terminals")

        tui_doc = tui_res.get("value")
        live_by_addr: dict[str, dict] = {}
        for term in terminals:
            if not isinstance(term, dict):
                continue
            addr = term.get("address")
            if not isinstance(addr, str) or not addr:
                continue
            if term.get("state") == "finished" or is_closed_in_hc_tui(term, tui_doc):
                continue
            live_by_addr[addr] = term

        raw_doc = app_res.get("value")
        doc = dict(raw_doc) if isinstance(raw_doc, dict) else {}
        version = int(app_res.get("version") or 0)
        existing = [dict(s) if isinstance(s, dict) else s for s in (doc.get("spaces") or [])]
        fallback = materialize_local_fallback_spaces(existing, terminals, tui_doc)
        working_spaces = existing + fallback

        labels = [
            space_display_label(sp, live_by_addr) if isinstance(sp, dict) else ""
            for sp in working_spaces
        ]
        indexed_sorted = sorted(
            enumerate(working_spaces),
            key=lambda pair: workspace_sort_key(labels[pair[0]], pair[0], descending=descending),
        )
        sorted_spaces = [sp for _, sp in indexed_sorted]
        target_indices = [orig_idx for orig_idx, _ in indexed_sorted]

        planned = plan_moves(target_indices)
        moves = [
            {
                "workspace_id": (
                    str(working_spaces[orig_idx].get("id") or "")
                    if isinstance(working_spaces[orig_idx], dict)
                    else ""
                ),
                "label": labels[orig_idx],
                "from_index": from_pos,
                "to_index": to_pos,
            }
            for from_pos, to_pos, orig_idx in planned
        ]

        if not dry_run and planned:
            doc["spaces"] = sorted_spaces
            try:
                rpc.call("doc.set", {"name": "herdr-app", "version": version, "value": doc})
            except SortError as exc:
                if "conflict" in str(exc).lower() and attempt < 3:
                    continue
                raise

        return {
            "ok": True,
            "dry_run": dry_run,
            "order": "desc" if descending else "asc",
            "moves": moves,
            "final_order": [
                {
                    "workspace_id": str(working_spaces[orig_idx].get("id") or "")
                    if isinstance(working_spaces[orig_idx], dict)
                    else "",
                    "label": labels[orig_idx],
                }
                for orig_idx, _ in indexed_sorted
            ],
        }

    raise SortError("failed to update herdr-app after retries")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Exit codes: 0 success, 1 runtime or configuration failure, 2 invalid usage.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Compute sort order without mutating herdr-app.")
    order_group = parser.add_mutually_exclusive_group()
    order_group.add_argument("--asc", action="store_true", help="Sort CBRD-<N> workspaces ascending (default).")
    order_group.add_argument("--desc", action="store_true", help="Sort CBRD-<N> workspaces descending.")
    parser.add_argument("--quiet", action="store_true", help="Suppress normal output.")
    parser.add_argument("--json", action="store_true", help="Print structured JSON summary to stdout.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        summary = sort_workspaces(HcRpc(), dry_run=args.dry_run, descending=args.desc)
    except (SortError, OSError, ValueError, KeyError, TypeError) as exc:
        if args.json:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"hc-sort-workspaces: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(summary, ensure_ascii=False))
        return 0

    if not args.quiet:
        prefix = "[dry-run] " if args.dry_run else ""
        total = len(summary["final_order"])
        moved = len(summary["moves"])
        if moved == 0:
            print(f"{prefix}Already sorted ({total} workspaces)")
        else:
            verb = "Would sort" if args.dry_run else "Sorted"
            suffix = "moves" if args.dry_run else "moved"
            print(f"{prefix}{verb} {total} workspaces ({moved} {suffix})")
        if args.dry_run:
            for index, ws in enumerate(summary["final_order"], start=1):
                print(f"{index}. {ws['label']} ({ws['workspace_id']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

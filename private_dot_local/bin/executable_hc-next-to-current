#!/usr/bin/env python3
"""Create a new hc-tui tab or workspace right next to the current one."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
import subprocess
import sys
import uuid


class NextError(Exception):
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
            req_id = f"hc-next:{self._seq}"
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
            raise NextError(f"failed to run hc connect: {exc}") from exc
        except subprocess.TimeoutExpired as exc:
            raise NextError("hc connect timed out") from exc

        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
            raise NextError(f"hc connect failed: {detail}")

        by_id: dict[str, dict] = {}
        for line in proc.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError as exc:
                raise NextError(f"invalid JSON from hc connect: {exc}") from exc
            if isinstance(msg, dict) and msg.get("id") is not None:
                by_id[str(msg["id"])] = msg

        results: list[dict] = []
        for (method, _), req_id in zip(requests, ids):
            msg = by_id.get(req_id)
            if not msg:
                raise NextError(f"missing response for {method}")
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
                raise NextError(f"{method} failed ({kind}): {message}" if kind else f"{method} failed: {message}")
            result = msg.get("result")
            if not isinstance(result, dict):
                raise NextError(f"{method} returned non-object result")
            results.append(result)
        return results

    def call(self, method: str, params: dict) -> dict:
        return self.call_many([(method, params)])[0]


def identity(kind: str, raw_id: str) -> str:
    return f"{kind}:{len(raw_id)}:{raw_id}"


def layout_key(machine: str, id_str: str) -> str:
    if not machine:
        return f"0:/{id_str}"
    return f"{len(machine)}:{machine}/{id_str}"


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


def build_machine_spaces(
    terminals: list[dict],
    machine: str,
    herdr_app_doc: object,
    hc_tui_doc: object,
) -> list[SpaceInfo]:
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

    return spaces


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


def make_app_space_entry(space: SpaceInfo, machine: str) -> dict:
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


def cas_doc_update(
    rpc: HcRpc,
    name: str,
    mutate,
    *,
    machine: str = "",
) -> dict:
    for attempt in range(4):
        params: dict = {"name": name}
        if machine:
            params["on"] = machine
        doc = rpc.call("doc.get", params)
        version = int(doc.get("version") or 0)
        new_value = mutate(doc.get("value"))
        set_params: dict = {"name": name, "version": version, "value": new_value}
        if machine:
            set_params["on"] = machine
        try:
            rpc.call("doc.set", set_params)
            return new_value if isinstance(new_value, dict) else {}
        except NextError as exc:
            if "conflict" in str(exc).lower() and attempt < 3:
                continue
            raise
    raise NextError(f"failed to update {name} after retries")


def send_focus_request(rpc: HcRpc, address: str) -> None:
    payload = {
        "schema": 1,
        "id": str(uuid.uuid4()),
        "target": {"terminal": address},
    }
    cas_doc_update(rpc, "hc-tui-focus", lambda _cur: payload)


def find_terminal_place(spaces: list[SpaceInfo], target: str) -> tuple[SpaceInfo, TabInfo]:
    for space in spaces:
        for tab in space.tabs:
            if target in tab.terminals:
                return space, tab
    raise NextError(f"invoking terminal {target!r} not found in active hc spaces")


def run_tab(rpc: HcRpc, target: str, cwd_override: str | None, label: str | None, no_focus: bool) -> dict:
    term_res, hc_tui_res = rpc.call_many(
        [
            ("terminal.list", {"all": False}),
            ("doc.get", {"name": "hc-tui"}),
        ]
    )
    terminals = term_res.get("terminals")
    if not isinstance(terminals, list):
        raise NextError("terminal.list returned invalid terminals")
    machine, _ = split_machine(target)
    app_params: dict = {"name": "herdr-app"}
    if machine:
        app_params["on"] = machine
    app_res = rpc.call("doc.get", app_params)

    spaces = build_machine_spaces(terminals, machine, app_res.get("value"), hc_tui_res.get("value"))
    cur_space, cur_tab = find_terminal_place(spaces, target)

    term_by_addr = {t["address"]: t for t in terminals if isinstance(t, dict) and t.get("address")}
    invoking_term = term_by_addr[target]
    fg = invoking_term.get("foreground") if isinstance(invoking_term.get("foreground"), dict) else {}
    cwd = cwd_override or str(fg.get("cwd") or invoking_term.get("cwd") or "")

    old_space_id = cur_space.space_id
    tab_id_remap: dict[str, str] = {}
    if cur_space.from_app:
        raw_space = cur_space.raw_id
        cur_tab_raw = cur_tab.raw_id
    elif cur_space.raw_id:
        raw_space = cur_space.raw_id
        if cur_tab.has_label:
            cur_tab_raw = cur_tab.raw_id
        else:
            cur_tab_raw = uuid.uuid4().hex
            tab_id_remap[cur_tab.tab_id] = f"{identity('space', raw_space)}/{identity('tab', cur_tab_raw)}"
            for addr in cur_tab.terminals:
                rpc.call("terminal.label", {"terminal": addr, "labels": {"herdr.tab": cur_tab_raw}})
    else:
        raw_space = uuid.uuid4().hex
        new_space_id = identity("space", raw_space)
        cur_tab_raw = ""
        for tab in cur_space.tabs:
            tab_raw = tab.raw_id if tab.has_label else uuid.uuid4().hex
            new_tid = f"{new_space_id}/{identity('tab', tab_raw)}"
            tab_id_remap[tab.tab_id] = new_tid
            if tab.tab_id == cur_tab.tab_id:
                cur_tab_raw = tab_raw
            for addr in tab.terminals:
                rpc.call(
                    "terminal.label",
                    {"terminal": addr, "labels": {"herdr.space": raw_space, "herdr.tab": tab_raw}},
                )

    new_space_id = identity("space", raw_space)
    cur_tab_id = tab_id_remap.get(cur_tab.tab_id, f"{new_space_id}/{identity('tab', cur_tab_raw)}")
    new_tab_raw = label if label else uuid.uuid4().hex
    new_tab_id = f"{new_space_id}/{identity('tab', new_tab_raw)}"

    run_params: dict = {
        "no_parent": True,
        "no_notify": True,
        "keep": True,
        "rm": True,
        "env": {"HERDR_ENV": "1"},
        "labels": {
            "herdr.space": raw_space,
            "herdr.tab": new_tab_raw,
            "herdr.seen": "0",
        },
    }
    if cwd:
        run_params["cwd"] = cwd
    if machine:
        run_params["on"] = machine
    created = rpc.call("terminal.run", run_params)
    new_addr = str(created.get("address") or "")
    if not new_addr:
        raise NextError("terminal.run returned no address")
    _, local_new_addr = split_machine(new_addr)

    if cur_space.from_app:
        def mutate_app(cur_doc: object) -> dict:
            doc = dict(cur_doc) if isinstance(cur_doc, dict) else {}
            raw_spaces = doc.get("spaces")
            spaces_list = [dict(s) if isinstance(s, dict) else s for s in raw_spaces] if isinstance(raw_spaces, list) else []
            new_tab_obj = make_app_tab_entry(new_tab_raw, label or "", [local_new_addr])
            for sp in spaces_list:
                if isinstance(sp, dict) and sp.get("id") == raw_space:
                    tabs_list = list(sp.get("tabs")) if isinstance(sp.get("tabs"), list) else []
                    idx = next(
                        (i for i, tb in enumerate(tabs_list) if isinstance(tb, dict) and tb.get("id") == cur_tab_raw),
                        None,
                    )
                    if idx is not None:
                        tabs_list.insert(idx + 1, new_tab_obj)
                    else:
                        tabs_list.append(new_tab_obj)
                    sp["tabs"] = tabs_list
                    break
            doc["spaces"] = spaces_list
            return doc

        cas_doc_update(rpc, "herdr-app", mutate_app, machine=machine)

    old_space_key = layout_key(machine, old_space_id)
    new_space_key = layout_key(machine, new_space_id)
    new_tab_key = layout_key(machine, new_tab_id)
    projected_tab_ids = [tab_id_remap.get(tb.tab_id, f"{new_space_id}/{identity('tab', tb.raw_id)}") for tb in cur_space.tabs]

    def mutate_tui(cur_doc: object) -> dict:
        doc = dict(cur_doc) if isinstance(cur_doc, dict) else {}
        doc.setdefault("schema", 1)
        order = dict(doc.get("order")) if isinstance(doc.get("order"), dict) else {}
        tabs_map = dict(doc.get("tabs")) if isinstance(doc.get("tabs"), dict) else {}
        active = dict(doc.get("active")) if isinstance(doc.get("active"), dict) else {}

        existing_order_raw = order.get(new_space_key)
        if not isinstance(existing_order_raw, list) and old_space_key != new_space_key:
            existing_order_raw = order.get(old_space_key)
        tab_order: list[str] = []
        if isinstance(existing_order_raw, list):
            for tid in existing_order_raw:
                mapped = tab_id_remap.get(str(tid), str(tid))
                if mapped != new_tab_id and mapped not in tab_order:
                    tab_order.append(mapped)
        for tid in projected_tab_ids:
            if tid != new_tab_id and tid not in tab_order:
                tab_order.append(tid)

        if cur_tab_id in tab_order:
            insert_at = tab_order.index(cur_tab_id) + 1
            tab_order.insert(insert_at, new_tab_id)
        else:
            tab_order.append(new_tab_id)

        order[new_space_key] = tab_order
        tabs_map[new_tab_key] = {
            "focused": new_addr,
            "name": label or "",
            "root": {"terminal": new_addr, "type": "pane"},
        }
        if not no_focus:
            active[new_space_key] = new_tab_key
            doc["focus"] = new_addr
        doc["order"] = order
        doc["tabs"] = tabs_map
        doc["active"] = active
        return doc

    cas_doc_update(rpc, "hc-tui", mutate_tui)

    if not no_focus:
        send_focus_request(rpc, new_addr)

    return {
        "ok": True,
        "kind": "tab",
        "source_terminal": target,
        "source_space": cur_space.label,
        "new_terminal": new_addr,
        "new_tab_id": new_tab_id,
        "focused": not no_focus,
    }


def run_workspace(rpc: HcRpc, target: str, cwd_override: str | None, label: str | None, no_focus: bool) -> dict:
    term_res, hc_tui_res = rpc.call_many(
        [
            ("terminal.list", {"all": False}),
            ("doc.get", {"name": "hc-tui"}),
        ]
    )
    terminals = term_res.get("terminals")
    if not isinstance(terminals, list):
        raise NextError("terminal.list returned invalid terminals")
    machine, _ = split_machine(target)
    app_params: dict = {"name": "herdr-app"}
    if machine:
        app_params["on"] = machine
    app_res = rpc.call("doc.get", app_params)

    spaces = build_machine_spaces(terminals, machine, app_res.get("value"), hc_tui_res.get("value"))
    cur_space, _ = find_terminal_place(spaces, target)

    term_by_addr = {t["address"]: t for t in terminals if isinstance(t, dict) and t.get("address")}
    invoking_term = term_by_addr[target]
    fg = invoking_term.get("foreground") if isinstance(invoking_term.get("foreground"), dict) else {}
    cwd = cwd_override or str(fg.get("cwd") or invoking_term.get("cwd") or "")

    new_space_raw = label if label else uuid.uuid4().hex
    new_tab_raw = uuid.uuid4().hex

    run_params: dict = {
        "no_parent": True,
        "no_notify": True,
        "keep": True,
        "rm": True,
        "env": {"HERDR_ENV": "1"},
        "labels": {
            "herdr.space": new_space_raw,
            "herdr.tab": new_tab_raw,
            "herdr.seen": "0",
        },
    }
    if cwd:
        run_params["cwd"] = cwd
    if machine:
        run_params["on"] = machine
    created = rpc.call("terminal.run", run_params)
    new_addr = str(created.get("address") or "")
    if not new_addr:
        raise NextError("terminal.run returned no address")
    _, local_new_addr = split_machine(new_addr)

    new_space_obj = {
        "id": new_space_raw,
        "name": label or "",
        "folder": cwd,
        "tabs": [make_app_tab_entry(new_tab_raw, "", [local_new_addr])],
    }

    def mutate_app(cur_doc: object) -> dict:
        doc = dict(cur_doc) if isinstance(cur_doc, dict) else {}
        raw_spaces = doc.get("spaces")
        spaces_list = [dict(s) if isinstance(s, dict) else s for s in raw_spaces] if isinstance(raw_spaces, list) else []

        if cur_space.from_app:
            idx = next(
                (i for i, sp in enumerate(spaces_list) if isinstance(sp, dict) and sp.get("id") == cur_space.raw_id),
                None,
            )
            if idx is not None:
                spaces_list.insert(idx + 1, new_space_obj)
            else:
                spaces_list.append(new_space_obj)
        else:
            # Re-read live terminals excluding the newly spawned one so fallback spaces stay in exact order.
            latest_terms = rpc.call("terminal.list", {"all": False}).get("terminals") or terminals
            latest_tui = rpc.call("doc.get", {"name": "hc-tui"}).get("value")
            filtered_terms = [
                t for t in latest_terms if isinstance(t, dict) and t.get("address") != new_addr
            ]
            latest_spaces = build_machine_spaces(filtered_terms, machine, doc, latest_tui)
            existing_ids = {sp.get("id") for sp in spaces_list if isinstance(sp, dict)}
            inserted = False
            for sp in latest_spaces:
                if sp.from_app:
                    continue
                if sp.raw_id and sp.raw_id in existing_ids:
                    continue
                app_entry = make_app_space_entry(sp, machine)
                spaces_list.append(app_entry)
                existing_ids.add(app_entry["id"])
                if sp.space_id == cur_space.space_id:
                    spaces_list.append(new_space_obj)
                    inserted = True
                    break
            if not inserted:
                spaces_list.append(new_space_obj)

        doc["spaces"] = spaces_list
        return doc

    cas_doc_update(rpc, "herdr-app", mutate_app, machine=machine)

    if not no_focus:
        send_focus_request(rpc, new_addr)

    return {
        "ok": True,
        "kind": "workspace",
        "source_terminal": target,
        "source_space": cur_space.label,
        "new_terminal": new_addr,
        "new_space_id": new_space_raw,
        "focused": not no_focus,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("tab", "workspace"))
    parser.add_argument("--terminal", help="invoking terminal address (default: HC_FOCUSED_TERMINAL or HC_TERMINAL_ID)")
    parser.add_argument("--cwd", help="working directory for the new terminal")
    parser.add_argument("--label", help="label for the new tab or workspace")
    parser.add_argument("--no-focus", action="store_true", help="keep focus on the current terminal")
    parser.add_argument("--json", action="store_true", help="print result as JSON")
    parser.add_argument("--quiet", action="store_true", help="suppress normal output")
    args = parser.parse_args(argv)

    try:
        target = (
            args.terminal
            or os.environ.get("HC_FOCUSED_TERMINAL")
            or os.environ.get("HC_TERMINAL_ID")
            or ""
        ).strip()
        if not target:
            raise NextError("no target terminal (--terminal, HC_FOCUSED_TERMINAL, or HC_TERMINAL_ID)")
        rpc = HcRpc()
        if args.kind == "tab":
            summary = run_tab(rpc, target, args.cwd, args.label, args.no_focus)
        else:
            summary = run_workspace(rpc, target, args.cwd, args.label, args.no_focus)
    except (NextError, OSError, KeyError, TypeError, ValueError) as exc:
        if args.json:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"hc-next-to-current: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(summary, ensure_ascii=False))
    elif not args.quiet:
        print(f"Created {summary['kind']} {summary['new_terminal']} next to {summary['source_terminal']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

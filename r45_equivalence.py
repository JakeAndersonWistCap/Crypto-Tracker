"""r45_equivalence.py - THE VALUE-EQUIVALENCE PROOF of the R45 presentation handover (Jake 2026-12-09).

    python r45_equivalence.py --old <reader before R45 Part B> --new <reader now> [--out docs/r45_equivalence_core.txt]

It reads EVERY cell of EVERY table tab of the old reader, for every project (frozen or not), and looks each one up in
the new reader under its new key (reader_handover: tests/fixtures/r45_rename_*.json). Per old tab it prints:

    keys renamed        old cells whose key changed (the tab's name, the header, or both)
    cells equal         the value under the new key is the old value
    codes relabelled    the old value is a code and the new value is exactly its label (the rules are
                        reader_handover.judge: code, dated, unranked, names). Nothing is fuzzy.
    not equal           every other old cell: a different value, or no cell under the new key

and then EVERY old cell that does not appear unchanged under its new key: old key, new key, old value, new value.
A relabelled code is listed under its own heading, apart from a cell that differs. A tab whose destination another
lane builds is listed under "waits on lane <lane>" until that lane's rename file maps it.

A cell's key is `<tab>|<header>|<project>` on a table with a "Project" column. The old Leaderboard is keyed the same
way (its Project column is B). The old Highlights is a page of cards, not a table: each of its cells is keyed by its
card's title and its label, and its text cells by where they stand. Project notes is keyed `<project>|<label>`.
Values are read as the workbook shows them (xlcalc), numbers to 9 significant digits, as project_freeze reads them.
Exit code 1 where any cell differs or is absent and is not waiting on another lane.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _norm(v):
    import project_freeze as pf
    return pf._norm(v)


class Book:
    def __init__(self, path):
        import openpyxl
        import xlcalc
        self.wb = openpyxl.load_workbook(path)
        self.X = xlcalc.Workbook(self.wb)
        self.xlcalc = xlcalc

    def value(self, ws, r: int, c: int):
        try:
            return _norm(self.xlcalc.display(self.X.value(ws.title, r, c)))
        except Exception as e:  # noqa: BLE001 — an unevaluable cell is compared as what it says
            return f"#ERROR {type(e).__name__}"

    def tabs(self) -> list:
        return [ws for ws in self.wb.worksheets if ws.sheet_state == "visible"]


def _project_col(ws):
    """(header row, project column) of a table tab, or None."""
    for r in range(1, min(ws.max_row, 12) + 1):
        for c in (1, 2):
            if str(ws.cell(r, c).value or "").strip() == "Project":
                return r, c
    return None


def table_cells(book: Book, ws) -> dict:
    """{(header, project): value} for a table with a Project column. A header that repeats carries its column."""
    hr, pc = _project_col(ws)
    heads, seen = {}, {}
    for c in range(1, ws.max_column + 1):
        h = str(ws.cell(hr, c).value or "").strip()
        if h and c != pc:
            seen[h] = seen.get(h, 0) + 1
            heads[c] = h
    out = {}
    for r in range(hr + 1, ws.max_row + 1):
        project = str(ws.cell(r, pc).value or "").strip()
        if not project or project == "Project":
            continue
        for c, h in heads.items():
            if ws.cell(r, c).value is None:
                continue
            out[(h + (f" [{c}]" if seen[h] > 1 else ""), project)] = book.value(ws, r, c)
    return out


def notes_cells(book: Book, ws, projects: set) -> dict:
    """Project notes: {(label, project): value in column B}."""
    out, project = {}, None
    for r in range(5, ws.max_row + 1):
        a = ws.cell(r, 1).value
        if a in projects:
            project = a
            out[("Token", project)] = book.value(ws, r, 2)
            continue
        if project and a is not None and ws.cell(r, 2).value is not None:
            out[(str(a).strip(), project)] = book.value(ws, r, 2)
    return out


def card_cells(book: Book, ws) -> dict:
    """The old Highlights page: {(label, card title): value} for each number under a label, and every other text
    cell keyed by where it stands."""
    out = {}
    title_at = {}
    for row in ws.iter_rows():
        for c in row:
            if isinstance(c.value, str) and " — " in c.value and c.font is not None and c.font.b and c.row > 1:
                title_at[(c.row, c.column)] = c.value
    for row in ws.iter_rows():
        for c in row:
            if c.value is None:
                continue
            card = None
            for (tr, tc), t in title_at.items():
                if tr <= c.row <= tr + 5 and tc <= c.column < tc + 9 and (card is None or tr > card[0]):
                    card = (tr, tc, t)
            if card is None or (c.row, c.column) in title_at:
                out[(c.coordinate, "")] = book.value(ws, c.row, c.column)
                continue
            tr, tc, t = card
            if c.row == tr + 2:
                label = ws.cell(tr + 1, c.column).value
                out[(str(label), t)] = book.value(ws, c.row, c.column)
            else:
                out[(f"{c.coordinate} row {c.row - tr} of the card", t)] = book.value(ws, c.row, c.column)
    return out


def tab_cells(book: Book, ws, projects: set, notes_tab: str):
    """(kind, cells) for one tab; kind None where the tab is not a table."""
    if ws.title == notes_tab:
        return "notes", notes_cells(book, ws, projects)
    if ws.title == "Highlights":
        return "cards", card_cells(book, ws)
    if _project_col(ws) is not None:
        return "table", table_cells(book, ws)
    return None, {}


def run(old_path, new_path, out=None) -> int:
    sys.path.insert(0, str(ROOT))
    import config
    import reader
    import reader_handover as rh
    h = rh.load(refresh=True)
    old, new = Book(old_path), Book(new_path)
    projects = {p["name"] for p in config.PROJECTS}
    lines = []
    say = lines.append
    say("R45 PRESENTATION HANDOVER: VALUE EQUIVALENCE")
    say(f"old reader: {old_path}")
    say(f"new reader: {new_path}")
    say(f"rename files: {', '.join(h['files']) or 'none'}")
    say(f"declared: config.R45_PRESENTATION_HANDOVER, {config.R45_PRESENTATION_HANDOVER['date']}")
    say("")
    new_tabs = {}
    for ws in new.tabs():
        kind, cells = tab_cells(new, ws, projects, reader.NOTES)
        if kind:
            new_tabs[ws.title] = cells
    used = {t: set() for t in new_tabs}
    totals = {"old cells": 0, "keys renamed": 0, "cells equal": 0, "codes relabelled": 0, "not equal": 0,
              "waiting on another lane": 0}
    relabelled, differs, waits = [], [], {}
    summary = []
    for ws in old.tabs():
        kind, cells = tab_cells(old, ws, projects, "Project notes")
        if not kind:
            continue
        tab = ws.title
        lane = h["waits"].get(tab)
        n = {"old cells": len(cells), "keys renamed": 0, "cells equal": 0, "codes relabelled": 0, "not equal": 0,
             "waiting on another lane": 0}
        for (header, project), ov in sorted(cells.items()):
            okey = f"{tab}|{header}|{project}"
            if kind == "table":
                parts = rh._split(f"reader|{tab}|{header}")
                nk = rh.new_key(f"reader|{tab}|{header}", h)
                _, nt, nh = nk.split("|", 2)
            else:
                parts = None
                nt, nh = rh.new_tab(tab, h), header
            nkey = f"{nt}|{nh}|{project}"
            have = new_tabs.get(nt, {})
            if (nh, project) not in have:
                if lane and nt == tab:
                    n["waiting on another lane"] += 1
                    waits.setdefault(lane, []).append((okey, ov))
                else:
                    n["not equal"] += 1
                    differs.append((okey, nkey, ov, "<no cell under the new key>"))
                continue
            used[nt].add((nh, project))
            nv = have[(nh, project)]
            if (nt, nh) != (tab, header):
                n["keys renamed"] += 1
            unr = None
            if ov == "unranked" and parts is not None:
                ref = rh.RANK_KEY.get(f"{parts[0]}|{parts[1]}")
                key_text = cells.get((ref.split("|", 1)[1], project)) if ref else None
                unr = rh.unranked_expected(project, parts[0], parts[1], key_text)
            how = rh.judge(ov, nv, unranked=unr, h=h)
            if how == "equal":
                n["cells equal"] += 1
            elif how:
                n["codes relabelled"] += 1
                relabelled.append((okey, nkey, ov, nv, how))
            else:
                n["not equal"] += 1
                differs.append((okey, nkey, ov, nv))
        summary.append((tab, rh.new_tab(tab, h), n, lane))
        for k in totals:
            totals[k] += n[k]
    say("PER OLD TAB")
    for tab, nt, n, lane in summary:
        say(f"  {tab} -> {nt}" + (f"  (destination built by lane {lane})" if lane else ""))
        for k, v in n.items():
            if v or k != "waiting on another lane":
                say(f"      {k}: {v:,}")
    say("")
    say("TOTAL")
    for k, v in totals.items():
        say(f"  {k}: {v:,}")
    say("")
    say("NEW CELLS WITH NO OLD CELL (columns that are new, by tab and header: cells)")
    for t, cells in new_tabs.items():
        fresh = {}
        for (hd, project) in set(cells) - used[t]:
            fresh[hd] = fresh.get(hd, 0) + 1
        for hd, cnt in sorted(fresh.items()):
            say(f"  {t}|{hd}: {cnt}")
    say("")
    say(f"CELLS THAT DIFFER OR ARE ABSENT UNDER THE NEW KEY: {len(differs):,}")
    say("  old key | new key | old value | new value")
    for okey, nkey, ov, nv in differs:
        say(f"  {okey} | {nkey} | {ov!r} | {nv!r}")
    say("")
    for lane, items in sorted(waits.items()):
        say(f"WAITS ON LANE {lane}: {len(items):,} old cells whose new place that lane's rename file will map")
        say("  old key | old value")
        for okey, ov in items:
            say(f"  {okey} | {ov!r}")
        say("")
    by = {}
    for r in relabelled:
        by[r[4]] = by.get(r[4], 0) + 1
    say(f"CODES RELABELLED (the value is the same code under its new words): {len(relabelled):,}  "
        + ", ".join(f"{k} {v:,}" for k, v in sorted(by.items())))
    say("  rule | old key | new key | old value | new value")
    for okey, nkey, ov, nv, how in relabelled:
        say(f"  {how} | {okey} | {nkey} | {ov!r} | {nv!r}")
    text = "\n".join(lines) + "\n"
    if out:
        Path(out).write_text(text, encoding="utf-8")
        print("\n".join(lines[: lines.index("") + 1]))
        i = lines.index("TOTAL")
        print("\n".join(lines[i:i + 8]))
        print(f"differs or absent: {len(differs):,}; written to {out}")
    else:
        sys.stdout.write(text)
    return 1 if differs else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--old", required=True, help="the reader built before R45 Part B (the shared baseline reader.xlsx)")
    ap.add_argument("--new", required=True, help="the reader built now")
    ap.add_argument("--out", help="write the full listing here and print the totals")
    a = ap.parse_args(argv)
    return run(a.old, a.new, a.out)


if __name__ == "__main__":
    sys.exit(main())

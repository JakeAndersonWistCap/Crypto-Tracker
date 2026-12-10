"""r45_equivalence.py - THE VALUE-EQUIVALENCE PROOF of the R45 presentation handover (Jake 2026-12-09).

    python r45_equivalence.py --old <reader before R45 Part B> --new <reader now> [--out docs/r45_equivalence.txt]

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
way (its Project column is B); its new place is the "By category" table at the foot of Leaderboards. Project notes is
keyed `<project>|<label>`.

Three more rules serve the two old front tabs, whose pages were replaced (lane B-home's rename file declares them):
    alternate   the old column's value is not under its first new key (a provisional project's row left Leaderboards,
                the confidence decimal left the front page), and it is, unchanged, under another declared key
                ("alternates"). The pair is judged by the same exact rules.
    quoted      an old Highlights cell is a plain reference to a table cell (=Comparison!F5). The cell it quoted is
                found under its new key, its value is judged by the same exact rules, and the listing says whether a
                new front page quotes that same cell.
    by value    an old Highlights cell that quotes no table cell (a title, a sentence, the coverage counts): the same
                value is looked for on the declared new tabs ("by_value"), each new cell used once.
    sentence    an old Leaderboard freeze date or "provisional" mark: Start here states it in a line that names the
                project ("sentences"). It is not a cell with the same value, so every such cell is listed.
    declared    an old cell of a frozen project whose new value is the value config.FROZEN_MOVES declares for it (its
                latest step, read as project_freeze.undeclared reads it: the baseline key, with a why and a date). It is
                a declared value move, not a cell that fails to map. The listing names the fixture that declares it.
                The old Leaderboard's columns were copies of Summary's: their declarations stand under the Summary key.
    not frozen  an old cell of a project not in config.FROZEN_PROJECTS whose column's move an R45 fixture declares on
                the frozen projects. A project not frozen takes no per-cell declaration. Listed in its own class.
Every old cell none of these finds is listed under "CELLS THAT DIFFER OR ARE ABSENT".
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


# A label that carries a date is shown short where its column is narrow ("waiting on data"), and the full label opens
# the cell's hover note ("Waiting on data until 2027-01-31."). FULL holds that full label by (tab, header, project).
FULL: dict = {}


def _full_label(shown, cell):
    """The full label a short label's hover note opens with, or None."""
    import reader_handover as rh                           # noqa: PLC0415
    full = rh.full_label(shown, cell)
    return full if full != shown else None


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
            key = (h + (f" [{c}]" if seen[h] > 1 else ""), project)
            out[key] = book.value(ws, r, c)
            full = _full_label(out[key], ws.cell(r, c))
            if full:
                FULL[(ws.title, *key)] = full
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


def by_category_cells(book: Book, ws) -> dict:
    """The new Leaderboards tab's "By category" table: {(header, project): value}. Its header row is the row that
    holds "Category rank"; a header over merged cells stands in the first of them."""
    hr = next((r for r in range(1, ws.max_row + 1)
               if any(ws.cell(r, c).value == "Category rank" for c in range(1, ws.max_column + 1))), None)
    if hr is None:
        return {}
    heads = {c: str(ws.cell(hr, c).value).strip() for c in range(1, ws.max_column + 1)
             if isinstance(ws.cell(hr, c).value, str) and ws.cell(hr, c).value.strip()}
    pc = next(c for c, h in heads.items() if h == "Project")
    out = {}
    for r in range(hr + 1, ws.max_row + 1):
        if ws.cell(r, pc).value is None or all(ws.cell(r, c).value is None for c in heads if c != pc):
            continue
        project = str(book.value(ws, r, pc) or "").strip()          # the name is a link formula: read what it shows
        for c, h in heads.items():
            if c != pc and ws.cell(r, c).value is not None:
                out[(h, project)] = book.value(ws, r, c)
    return out


def _plain_ref(v):
    """(tab, row, column) where a formula is one plain reference to a cell on another tab, else None."""
    import re
    from openpyxl.utils import column_index_from_string
    m = re.fullmatch(r"='?([^'!]+)'?!\$?([A-Z]{1,3})\$?(\d+)", str(v or ""))
    return (m.group(1), int(m.group(3)), column_index_from_string(m.group(2))) if m else None


def _table_key(book: Book, tab: str, row: int, col: int):
    """(header, project) of a cell on a table tab, or None. Column A of a project row is ("Project", project)."""
    if tab not in book.wb.sheetnames:
        return None
    ws = book.wb[tab]
    at = _project_col(ws)
    if at is None:
        return None
    hr, pc = at
    project = str(ws.cell(row, pc).value or "").strip()
    header = str(ws.cell(hr, col).value or "").strip()
    if row <= hr or not project or not header:
        return None
    return header, project


def _locate(book: Book, tab: str, header: str, project: str):
    """(row, column) of a (header, project) cell on a table tab of `book`, or None."""
    if tab not in book.wb.sheetnames:
        return None
    ws = book.wb[tab]
    at = _project_col(ws)
    if at is None:
        return None
    hr, pc = at
    col = next((c for c in range(1, ws.max_column + 1) if str(ws.cell(hr, c).value or "").strip() == header), None)
    row = next((r for r in range(hr + 1, ws.max_row + 1) if str(ws.cell(r, pc).value or "").strip() == project), None)
    return (row, col) if row and col else None


def _extras() -> dict:
    """The rename files' keys this proof reads beyond reader_handover's: alternates, by_value, sentences."""
    import json
    import reader_handover as rh
    out = {"alternates": {}, "by_value": {}, "sentences": {}}
    for f in sorted(rh.FIXTURE_DIR.glob(rh.FIXTURE_GLOB)):
        part = json.loads(f.read_text(encoding="utf-8"))
        for k in out:
            out[k].update(part.get(k) or {})
    return out


def highlights_pass(old: Book, new: Book, h: dict, ex: dict, new_tabs: dict, rh) -> dict:
    """Every cell of the old Highlights page: {"quoted": [...], "by value": [...], "differs": [...], "relabelled": [...]}.
    Each item is (old key, new key or place, old value, new value, rule)."""
    ws = old.wb["Highlights"]
    dest = ex["by_value"].get("Highlights") or []
    out = {"quoted": [], "by value": [], "differs": [], "relabelled": [], "declared": [], "cells": 0, "renamed": 0}
    # every plain reference on the new front pages: {(tab, row, col): [where it is quoted]}
    quotes: dict = {}
    for t in dest:
        if t not in new.wb.sheetnames:
            continue
        for row in new.wb[t].iter_rows():
            for c in row:
                ref = _plain_ref(c.value)
                if ref:
                    quotes.setdefault(ref, []).append(f"{t}!{c.coordinate}")
    # the values on the declared tabs, each cell used once
    pool: dict = {}
    for t in dest:
        if t not in new.wb.sheetnames:
            continue
        for row in new.wb[t].iter_rows():
            for c in row:
                if c.value is not None:
                    pool.setdefault(repr(new.value(new.wb[t], c.row, c.column)), []).append(f"{t}!{c.coordinate}")
    for row in ws.iter_rows():
        for c in row:
            if c.value is None:
                continue
            out["cells"] += 1
            ov = old.value(ws, c.row, c.column)
            okey = f"Highlights|{c.coordinate}"
            ref = _plain_ref(c.value)
            key = _table_key(old, *ref) if ref else None
            if key is not None:
                header, project = key
                okey += f" (quotes {ref[0]}|{header}|{project})"
                if header == "Project":
                    nt, nh = rh.new_tab(ref[0], h), "Project"
                    at = _locate(new, nt, "Project", project) if nt in new.wb.sheetnames else None
                    nv = project if at or (nt in new_tabs and any(p == project for _h, p in new_tabs[nt])) else None
                    at = at or next(((r, _project_col(new.wb[nt])[1]) for r in range(1, new.wb[nt].max_row + 1)
                                     if new.wb[nt].cell(r, _project_col(new.wb[nt])[1]).value == project), None)
                else:
                    nk = rh.new_key(f"reader|{ref[0]}|{header}", h)
                    _, nt, nh = nk.split("|", 2)
                    nv = new_tabs.get(nt, {}).get((nh, project))
                    at = _locate(new, nt, nh, project)
                nkey = f"{nt}|{nh}|{project}"
                unr = None
                if ov == "unranked" and f"{ref[0]}|{header}" in rh.RANK_KEY:
                    kh = rh.RANK_KEY[f"{ref[0]}|{header}"].split("|", 1)[1]
                    src = old.wb[ref[0]]
                    kat = _locate(old, ref[0], kh, project)
                    unr = rh.unranked_expected(project, ref[0], header,
                                               old.value(src, kat[0], kat[1]) if kat else None)
                how = rh.judge(ov, nv, unranked=unr, h=h) if nv is not None else ""
                full = FULL.get((nt, nh, project))
                if not how and full and rh.judge(ov, full, unranked=unr, h=h):
                    how, nv = "shown short", f"{nv} (hover: {full})"      # the full label opens the hover note
                if not how and nv is not None:
                    mv = _declared_move(project, ref[0], header, nv, full, unr, h)
                    if mv:
                        out["renamed"] += 1
                        out["declared"].append((okey, nkey, ov, nv, mv[1] + ", quoted"))
                        continue
                if how:
                    out["renamed"] += 1
                    shown = quotes.get((nt, at[0], at[1]), []) if at else []
                    where = ("quoted at " + ", ".join(shown)) if shown else "not quoted on a front page; it is on " + nt
                    (out["quoted"] if how == "equal" else out["relabelled"]).append(
                        (okey, f"{nkey} ({where})", ov, nv, "quoted" if how == "equal" else f"quoted, {how}"))
                    continue
            hits = pool.get(repr(ov)) or []
            if hits:
                out["by value"].append((okey, hits.pop(0), ov, ov, "by value"))
                continue
            out["differs"].append((okey, "<no cell with this value on " + ", ".join(dest) + ">", ov,
                                   "<not found>"))
    return out


def tab_cells(book: Book, ws, projects: set, notes_tab: str):
    """(kind, cells) for one tab; kind None where the tab is not a table."""
    if ws.title == notes_tab:
        return "notes", notes_cells(book, ws, projects)
    if ws.title == "Highlights":
        return "page", {}
    if ws.title == "Leaderboards":
        return "table", by_category_cells(book, ws)
    if _project_col(ws) is not None:
        return "table", table_cells(book, ws)
    return None, {}


def _declared_move(project: str, tab: str, header: str, nv, full, unr, h):
    """(declared value, where) when FROZEN_MOVES declares this old reader cell's move to the value it now reads, else
    None. The declaration is read as project_freeze.undeclared reads it: the latest step under the baseline key, with a
    why and a date, judged by the same exact rules (reader_handover.judge)."""
    import json
    import config
    import reader_handover as rh
    key = f"reader|{tab}|{header}"
    d = config.FROZEN_MOVES.get(project, {}).get(key)
    if d is None and tab in MIRRORS:                       # the old front tab copied this column of Summary
        key = f"reader|{MIRRORS[tab]}|{header}"
        d = config.FROZEN_MOVES.get(project, {}).get(key)
    if d is not None and d.get("then"):
        d = d["then"][-1]
    if d is None or not d.get("why") or not d.get("date"):
        return None
    to = _norm(d.get("to"))
    if not (to == nv or rh.judge(to, nv, unranked=unr, h=h) or (full and rh.judge(to, full, unranked=unr, h=h))):
        return None
    where = "config.py"
    for f in sorted((ROOT / "tests" / "fixtures").glob("frozen_moves_r45*.json")):
        if key in (json.loads(f.read_text(encoding="utf-8")).get(project) or {}):
            where = f.name
    if key != f"reader|{tab}|{header}":
        where += f" (declared on {key.split('|')[1]}, the column the old {tab} tab copied)"
    return to, where


def _same_column_unfrozen(project: str, tab: str, header: str):
    """The R45 move fixture that declares this column's move on the frozen projects, where `project` is not frozen
    (a project not frozen takes no per-cell declaration), else None. The cell is listed in its own class."""
    import json
    import config
    if project in config.FROZEN_PROJECTS:
        return None
    key = f"reader|{tab}|{header}"
    for f in sorted((ROOT / "tests" / "fixtures").glob("frozen_moves_r45*.json")):
        if any(key in cells for cells in json.loads(f.read_text(encoding="utf-8")).values()):
            return f.name
    return None


# An old tab whose columns were copies of another tab's columns: its declarations stand under that tab's key.
MIRRORS = {"Leaderboard": "Summary"}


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
              "waiting on another lane": 0, "declared value move": 0,
              "moved on a project not frozen, column declared": 0}
    relabelled, differs, waits, moves, unfrozen = [], [], {}, [], []
    summary = []
    ex = _extras()
    extra_rows = {"alternate": [], "sentence": [], "quoted": [], "by value": []}
    for k in ("found under an alternate key", "quoted cell found under its new key", "found by value",
              "stated in a sentence", "label shown short, in full in the hover"):
        totals[k] = 0

    def alternate(tab, header, project, ov, cells):
        """(new key, new value, how) from the declared alternates of an old column, or None."""
        for alt in ex["alternates"].get(f"{tab}|{header}", []):
            at, _, ah = alt.partition("|")
            nv = new_tabs.get(at, {}).get((ah, project))
            if nv is None:
                continue
            unr = None
            if ov == "unranked":
                unr = rh.unranked_expected(project, "Summary", "Rank in archetype", cells.get(("Key metric", project)))
            how = rh.judge(ov, nv, unranked=unr, h=h)
            if how:
                return f"{at}|{ah}|{project}", nv, how
        return None

    def sentence(tab, header, project, ov):
        """The Start here line that states an old Leaderboard fact about this project, or None."""
        spec = ex["sentences"].get(f"{tab}|{header}")
        if not spec or spec["tab"] not in new.wb.sheetnames:
            return None
        for row in new.wb[spec["tab"]].iter_rows():
            for c in row:
                t = c.value
                if not isinstance(t, str) or project not in [x.strip(" .") for x in t.split(":", 1)[-1].split(",")]:
                    continue
                for old_text, opening in spec["openings"].items():
                    want = opening.replace("<value>", str(ov))
                    if (old_text == "*" or str(ov) == old_text) and t.startswith(want):
                        return f"{spec['tab']}!{c.coordinate}", t
        return None

    for ws in old.tabs():
        kind, cells = tab_cells(old, ws, projects, "Project notes")
        if not kind:
            continue
        tab = ws.title
        if kind == "page":
            res = highlights_pass(old, new, h, ex, new_tabs, rh)
            n = {"old cells": res["cells"], "keys renamed": res["renamed"], "cells equal": 0,
                 "codes relabelled": len(res["relabelled"]), "not equal": len(res["differs"]),
                 "waiting on another lane": 0, "quoted cell found under its new key": len(res["quoted"]),
                 "found by value": len(res["by value"]), "declared value move": len(res["declared"])}
            moves += res["declared"]
            extra_rows["quoted"] += res["quoted"]
            extra_rows["by value"] += res["by value"]
            relabelled += [(a, b, c, d, e) for a, b, c, d, e in res["relabelled"]]
            differs += res["differs"]
            summary.append((tab, rh.new_tab(tab, h), n, None))
            for k in n:
                totals[k] = totals.get(k, 0) + n[k]
            continue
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

            def second(nv_first) -> bool:
                """An old cell that is not under its first new key: an alternate key, then a Start here sentence."""
                alt = alternate(tab, header, project, ov, cells) if kind == "table" else None
                if alt:
                    n["found under an alternate key"] = n.get("found under an alternate key", 0) + 1
                    n["keys renamed"] += 1
                    extra_rows["alternate"].append((okey, alt[0], ov, alt[1], alt[2]))
                    return True
                sen = sentence(tab, header, project, ov) if kind == "table" else None
                if sen:
                    n["stated in a sentence"] = n.get("stated in a sentence", 0) + 1
                    extra_rows["sentence"].append((okey, sen[0], ov, sen[1], "sentence"))
                    return True
                return False

            if (nh, project) not in have:
                if second(None):
                    continue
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
                if tab == "Leaderboard" and header == "Rank":       # the old front tab's rank column: the same rule
                    unr = rh.unranked_expected(project, "Summary", "Rank in archetype",
                                               cells.get(("Key metric", project)))
            how = rh.judge(ov, nv, unranked=unr, h=h)
            full = FULL.get((nt, nh, project))
            if how == "equal":
                n["cells equal"] += 1
            elif how:
                n["codes relabelled"] += 1
                relabelled.append((okey, nkey, ov, nv, how))
            elif full and rh.judge(ov, full, unranked=unr, h=h):
                # the cell shows the label without its date; the full label is the first line of its hover note
                n["codes relabelled"] += 1
                n["label shown short, in full in the hover"] = n.get("label shown short, in full in the hover", 0) + 1
                relabelled.append((okey, nkey, ov, f"{nv} (hover: {full})", "shown short"))
            elif second(nv):
                pass
            elif kind == "table" and (mv := _declared_move(project, tab, header, nv, full, unr, h)):
                n["declared value move"] = n.get("declared value move", 0) + 1
                moves.append((okey, nkey, ov, nv, mv[1]))
            elif kind == "table" and (fx := _same_column_unfrozen(project, tab, header)):
                n["moved on a project not frozen, column declared"] = \
                    n.get("moved on a project not frozen, column declared", 0) + 1
                unfrozen.append((okey, nkey, ov, nv, fx))
            else:
                n["not equal"] += 1
                differs.append((okey, nkey, ov, nv))
        summary.append((tab, rh.new_tab(tab, h), n, lane))
        for k in totals:
            totals[k] += n.get(k, 0)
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
    say(f"DECLARED VALUE MOVES (the new value is the value config.FROZEN_MOVES declares for the cell): {len(moves):,}")
    say("  declared in | old key | new key | old value | new value")
    for okey, nkey, ov, nv, where in moves:
        say(f"  {where} | {okey} | {nkey} | {ov!r} | {nv!r}")
    say("")
    say(f"MOVED ON A PROJECT NOT FROZEN (no per-cell declaration; the same column's move is declared on the frozen "
        f"projects in the fixture named): {len(unfrozen):,}")
    say("  column declared in | old key | new key | old value | new value")
    for okey, nkey, ov, nv, where in unfrozen:
        say(f"  {where} | {okey} | {nkey} | {ov!r} | {nv!r}")
    say("")
    say(f"CELLS THAT DIFFER OR ARE ABSENT UNDER THE NEW KEY: {len(differs):,}")
    say("  old key | new key | old value | new value")
    for okey, nkey, ov, nv in differs:
        say(f"  {okey} | {nkey} | {ov!r} | {nv!r}")
    say("")
    for title, key in (("FOUND UNDER AN ALTERNATE KEY (the value is unchanged; it is not under the column's first new "
                        "key)", "alternate"),
                       ("OLD HIGHLIGHTS CELLS THAT QUOTED A TABLE CELL: the quoted cell under its new key", "quoted"),
                       ("OLD HIGHLIGHTS CELLS FOUND BY VALUE on a new tab (each new cell used once)", "by value"),
                       ("STATED IN A START HERE SENTENCE (not a cell with the same value: review these)", "sentence")):
        rows = extra_rows[key]
        say(f"{title}: {len(rows):,}")
        say("  rule | old key | new key or place | old value | new value")
        for okey, nkey, ov, nv, how in rows:
            say(f"  {how} | {okey} | {nkey} | {ov!r} | {nv!r}")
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
        print("\n".join(lines[i:i + 15]))
        print(f"declared value moves: {len(moves):,}; moved on a project not frozen: {len(unfrozen):,}; "
              f"differs or absent: {len(differs):,}; written to {out}")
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

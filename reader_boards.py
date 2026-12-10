"""reader_boards.py - LEADERBOARDS, the reader's second tab (R45 B3, Jake 2026-12-09). Presentation only.

The eight metrics of Home's leaderboard cards in full: each a ranked list of every project with its value, a bar, the
30-day change of the metric where the stored daily series allow one, and the Data label. Then the two league tables,
Fairness (net holder yield, payout ratio, total dilution) and Value (FDV ÷ revenue, free-float market cap ÷ holder
revenue, holder value yield). Then "By category": the old Leaderboard tab's table, so nothing it showed is lost.

Every number is a formula: on the reader cell it quotes, or on the hidden sheet `_home` (reader_home.Helper) where the
reader works it out. A project with no number is listed last with a grey dash and the reason on hover, never 0.

Freeze dates and "provisional" notes are not on this tab. provisional_lines(ctx) hands them to the Start here tab.

Imported, not an entry point. The hook is reader_layout.apply_layout.
"""
from __future__ import annotations

from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties

import reader_home as H
import reader_theme as T
import reader_words as W

SHEET = H.BOARDS_SHEET
DASH = H.DASH
B0, BLOCK = 2, 7                               # the first block's first column; columns a block (the last is a gutter)
WIDTHS = (5.5, 15, 11, 10, 9, 11.5, 1.6)          # rank, project, value, bar, change, data, gutter
NBLOCKS = 4
LAST_COL = B0 + BLOCK * NBLOCKS - 2
UNRANKED = "unranked"


def _col(block: int, k: int) -> int:
    return B0 + BLOCK * block + k


def data_text(lab: dict) -> str:
    return str(lab.get("label") or DASH) + (" · lumpy" if "lumpy" in (lab.get("tags") or []) else "")


def data_note(lab: dict) -> str:
    out = (f"Data label: {lab.get('sound')} of {lab.get('total')} headline numbers are sound. Good: all, or all but "
           "one. OK: more than half. Thin: half or fewer, or the category's key number is waiting on data.")
    if lab.get("updated"):
        out += f" Updated {lab.get('updated_text') or lab['updated']}."    # R45e item 2: cadence
    return out


# ====================================================================================================== the sentences
def _pct(v) -> str:
    return W.pct(v)


def line_for(p, rank, key_label: str, lab: dict, parked: str = "") -> str:
    """The row's sentence, built by rule from its own figures. A figure that is not a number is said to be not
    measured. It is never read as 0."""
    hvy, dil, nhy = p.v.get("hvy"), p.v.get("dil"), p.v.get("nhy")
    parts = []
    if hvy is not None and dil is not None:
        parts.append(f"{p.name} returns {_pct(hvy)} a year to holders and dilutes the free float by {_pct(dil)} a year.")
    elif hvy is not None:
        parts.append(f"{p.name} returns {_pct(hvy)} a year to holders. Its dilution is not measured.")
    elif dil is not None:
        parts.append(f"{p.name} dilutes the free float by {_pct(dil)} a year. Its holder value yield is not measured.")
    else:
        parts.append(f"{p.name} has neither holder value yield nor dilution measured.")
    if nhy is not None:
        word = ("it pays holders more than it dilutes them" if nhy > 0 else
                "it dilutes holders more than it pays them" if nhy < 0 else "it pays holders exactly what it dilutes them")
        parts.append(f"Net holder yield is {W.pct(nhy, signed=True)}, so {word}.")
    else:
        parts.append("Net holder yield is not measured.")
    key = p.cells.get("key")
    if isinstance(rank, (int, float)):
        parts.append(f"It is ranked {int(rank)} in its category by {key_label.lower()}.")
    elif parked:
        parts.append(f"It is parked, so it has no rank in its category. {parked}")
    elif key is not None and key.num is not None:
        parts.append("It has no rank in its category. Hover its rank for the reason.")
    else:
        parts.append(f"It has no rank in its category: {key_label.lower()} is not measured.")
    parts.append(f"Data: {data_text(lab)}.")
    return " ".join(parts)


def category_ranks(model) -> dict:
    """{category: [(rank 1..n or 'unranked', project)]}: the reader's own rank inside each category, renumbered among
    the projects on this tab. A project the reader leaves unranked or parked is listed last as 'unranked'."""
    by: dict = {}
    for p in model.projects:
        c = p.cells.get("rank")
        by.setdefault(p.arch, []).append((c.num if c is not None else None, p))
    out = {}
    for arch, rows in sorted(by.items()):
        num = sorted((r for r in rows if r[0] is not None), key=lambda r: (r[0], r[1].name))
        rest = sorted((r for r in rows if r[0] is None), key=lambda r: r[1].name)
        out[arch] = [(i + 1, p) for i, (_r, p) in enumerate(num)] + [(UNRANKED, p) for _r, p in rest]
    return out


def last_price_day(model, p):
    s = p.series.get("price")
    return s.index.max().date() if s is not None and not s.empty else model.asof.date()


def provisional_lines(ctx) -> list[str]:
    """The freeze dates and the "provisional" notes the old Leaderboard tab showed, as plain text lines for the Start
    here tab (reader._write_about): what frozen means, one line a freeze date naming its projects, then one line naming
    the projects that are not frozen."""
    import config                                          # noqa: PLC0415
    frozen = getattr(config, "FROZEN_PROJECTS", {}) or {}
    names = [p["name"] for p in (getattr(ctx, "projects", None) or [])]
    by_day: dict = {}
    for n in names:
        if n in frozen:
            by_day.setdefault(str(frozen[n].get("since") or "date not recorded"), []).append(n)
    out = ["A frozen project's numbers have been checked line by line and now change only with a stated reason. A "
           "project that is not yet frozen is provisional: it is listed, and it is not ranked."]
    out += [f"Frozen {day}: {', '.join(ns)}." for day, ns in sorted(by_day.items())]
    prov = [n for n in names if n not in frozen]
    out.append(("Provisional: " + ", ".join(prov) + ".") if prov else "No project is provisional.")
    return out


class Boards:
    def __init__(self, wb, model, helper, moved_cards=()):
        self.wb, self.m, self.h = wb, model, helper
        self.anchors: dict = {}
        self.cells: list = []
        self.lines: dict = {}
        self.ws = ws = wb.create_sheet(SHEET, 0)
        T.dark_sheet(ws, last_col=60, headings=True)
        ws.column_dimensions["A"].width = 1.6
        for b in range(NBLOCKS):
            for k, w in enumerate(WIDTHS):
                ws.column_dimensions[get_column_letter(_col(b, k))].width = w
        H.height(ws, 1, 8)
        H.put(ws, 2, B0, B0 + 8, "Leaderboards", T.font(T.SIZE_TITLE + 2, bold=True))
        H.put(ws, 2, B0 + 9, LAST_COL, f"As of {model.asof.date()}  ·  {model.n} projects",
              T.font(10, color=T.MUTED), H.al(horizontal="right", vertical="center"))
        H.height(ws, 2, 30)
        H.put(ws, 3, B0, LAST_COL, "Eight rankings of every project, then the Fairness and Value league tables. A "
              "change is the last 30 days held against the 30 days before. A grey dash means there is no number: hover "
              "it for the reason.", T.label_font())
        H.height(ws, 4, 8)
        r = 5
        for band in (H.BOARDS[:4], H.BOARDS[4:]):
            for i, b in enumerate(band):
                self._board(b, r, i)
            r += 3 + model.n + 1
            H.height(ws, r - 1, 10)
        r = self._leagues(r)
        if moved_cards:                                    # R45b: the two league cards that left Home, whole
            self.cells += H.moved_cards(ws, r + 1, moved_cards)
            r = ws.max_row
        r = self._by_category(r + 1)
        H.put(ws, r + 1, B0, LAST_COL, T.LEGEND, T.label_font())
        self.last_row = r + 1
        ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
        ws.page_setup.orientation = "landscape"
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
        ws.page_margins.left = ws.page_margins.right = ws.page_margins.top = ws.page_margins.bottom = 0.2
        ws.print_area = f"A1:{get_column_letter(LAST_COL + 1)}{self.last_row + 1}"
        ws.sheet_view.zoomScale = 90

    # ---- pieces
    def _head(self, r: int, c0: int, heads: list) -> None:
        for c, text, align in heads:
            H.put(self.ws, r, c, c, text, T.label_font(), H.al(horizontal=align, vertical="center", wrap_text=True))
        H.height(self.ws, r, 28)

    def _name(self, r: int, c: int, p, c2: int | None = None):
        n = H.put(self.ws, r, c, c2 or c, p.name, T.font(10), H.al(vertical="center"))
        H.link(n, p.cat_tab, p.cat_row)
        return n

    def _value(self, r: int, c: int, p, key: str, col: str, fmt: str, tint=None, note: str = "", bold: bool = True,
               c2: int | None = None):
        """A number as a formula on _home, or a grey dash with the reason."""
        ws = self.ws
        if p.v.get(key) is None:
            cell = H.put(ws, r, c, c2 or c, DASH, T.font(10, color=T.MUTED), T.ALIGN_RIGHT)
            H.note(cell, p.why.get(key) or "No number for this project.")
            return cell
        cell = H.put(ws, r, c, c2 or c, f"={self.h.ref(p, col)}", T.font(10, bold=bold), T.ALIGN_RIGHT,
                     H.fmt_for(fmt, p.v[key]))
        if tint:
            cell.fill = T.fill(tint)
        H.note(cell, note)
        self.cells.append(cell)
        return cell

    def _data(self, r: int, c: int, p, c2: int | None = None):
        lab = self.m.labels[p.name]
        colour = {"Good": T.TEXT, "OK": T.TEXT, "Thin": T.CAVEAT}.get(lab.get("label"), T.MUTED)
        cell = H.put(self.ws, r, c, c2 or c, data_text(lab), T.font(9, color=colour), H.al(vertical="center"))
        H.note(cell, data_note(lab))
        return cell

    # ---- one board
    def _board(self, b, r: int, block: int) -> None:
        ws, m = self.ws, self.m
        c0 = _col(block, 0)
        self.anchors[b.key] = (r, get_column_letter(c0))
        H.put(ws, r, c0, c0 + 5, b.title, T.font(12, bold=True), H.al(vertical="center", indent=1))
        H.height(ws, r, 24)
        d = H.put(ws, r + 1, c0, c0 + 5, b.definition, T.label_font(), H.al(vertical="center", indent=1))
        if b.key in ("fdv_rev", "ffm_hrev"):
            H.note(d, "Computed here: this ratio is worked out in the reader from frozen cells, so it carries no tint.")
        self._head(r + 2, c0, [(c0, "#", "right"), (c0 + 1, "Project", "left"), (c0 + 2, "Value", "right"),
                               (c0 + 3, "", "left"), (c0 + 4, b.change_head + " change", "right"),
                               (c0 + 5, "Data", "left")])
        have, none = H.ranked(m, b)
        scale = H.board_scale(m, b)
        rr = r + 3
        for i, p in enumerate(have + none):
            ranked = p in have
            H.put(ws, rr, c0, c0, i + 1 if ranked else DASH, T.font(9, color=T.MUTED), T.ALIGN_RIGHT)
            self._name(rr, c0 + 1, p)
            self._value(rr, c0 + 2, p, b.value, b.helper, b.fmt, H.tint_of(p, b) if ranked else None,
                        H.value_note(p, b) if ranked else "")
            if ranked:
                val = p.v[b.value]
                lumpy = b.key == "growth" and p.v.get("lumpy")
                H.put(ws, rr, c0 + 3, c0 + 3, H.bar(val, scale) + (" lumpy" if lumpy else ""),
                      T.font(9, color=T.CAVEAT if lumpy else T.DOWN if val < 0 else T.UP), H.al(vertical="center"))
            self._change(rr, c0 + 4, p, b)
            self._data(rr, c0 + 5, p)
            H.height(ws, rr, 17)
            rr += 1
        H.frame(ws, r, c0, rr - 1, c0 + 5)

    def _change(self, r: int, c: int, p, b) -> None:
        ws = self.ws
        if b.change is None:
            cell = H.put(ws, r, c, c, DASH, T.font(9, color=T.MUTED), T.ALIGN_RIGHT)
            H.note(cell, "Level only. " + b.level_only)
            return
        v = p.v.get(b.change)
        if v is None:
            cell = H.put(ws, r, c, c, DASH, T.font(9, color=T.MUTED), T.ALIGN_RIGHT)
            why = p.why.get(b.change) or "the daily series behind it is not stored"
            H.note(cell, f"Level only. The {b.change_head} change cannot be worked out from the stored daily series: "
                         f"{why}.")
            return
        cell = H.put(ws, r, c, c, v, T.font(9, color=H.sign_colour(v)), T.ALIGN_RIGHT, b.change_fmt)
        H.note(cell, {"rev_30": "Revenue over the last 30 days held ÷ revenue over the 30 days before, minus 1.",
                      "growth90_30": "The 90-on-90 revenue growth today minus the same growth 30 days earlier, in "
                                     "percentage points.",
                      "fdv_rev_30": "FDV ÷ trailing-90-day revenue on the last day held ÷ the same ratio 30 days "
                                    "earlier, minus 1.",
                      "ffm_hrev_30": "Free-float market cap ÷ trailing-90-day holder revenue on the last day held ÷ "
                                     "the same ratio 30 days earlier, minus 1.",
                      "price_90": "Price on the last day held ÷ the price 90 days earlier, minus 1."}.get(b.change, "")
               + " Worked out here from the stored daily series.")

    # ---- the two league tables
    def _leagues(self, r: int) -> int:
        ws, m = self.ws, self.m
        H.put(ws, r, B0, LAST_COL, "League tables", T.font(13, bold=True))
        H.height(ws, r, 26)
        r += 1
        specs = (
            (0, "Fairness", "Who is paid more than they are diluted. Sorted by net holder yield, best first.",
             (("nhy", "Q", "Net holder yield", T.FMT_PCT_SIGNED, "nhy"), ("payout", "S", "Payout ratio", T.FMT_X,
                                                                          "payout"),
              ("dil", "R", "Total dilution, % of float", T.FMT_PCT, "dil")), True),
            (2, "Value", "What the token costs against what the business earns. Sorted by FDV ÷ revenue, cheapest "
                         "first. The two ratios are computed here.",
             (("fdv_rev", "I", "FDV ÷ revenue", T.FMT_X, None), ("ffm_hrev", "M", "Free-float market cap ÷ holder "
                                                                                  "revenue", T.FMT_X, None),
              ("hvy", "O", "Holder value yield", T.FMT_PCT, "hvy")), False),
        )
        for block, title, definition, cols, desc in specs:
            c0 = _col(block, 0)
            end = _col(block + 1, 0)
            H.put(ws, r, c0, end, title, T.font(12, bold=True), H.al(vertical="center", indent=1))
            H.put(ws, r + 1, c0, end, definition, T.label_font(), H.al(vertical="top", indent=1, wrap_text=True))
            H.height(ws, r + 1, 28)
            self._head(r + 2, c0, [(c0, "#", "right"), (c0 + 1, "Project", "left"), (c0 + 2, cols[0][2], "right"),
                                   (c0 + 3, "", "left"), (c0 + 4, cols[1][2], "right"), (c0 + 5, cols[2][2], "right"),
                                   (end, " Data", "left")])
            H.height(ws, r + 2, 42)
            k0 = cols[0][0]
            have = sorted((p for p in m.projects if p.v.get(k0) is not None),
                          key=lambda p: (-p.v[k0] if desc else p.v[k0], p.name))
            none = [p for p in m.projects if p.v.get(k0) is None]
            scale = max((abs(p.v[k0]) for p in have), default=0.0)
            rr = r + 3
            for i, p in enumerate(have + none):
                H.put(ws, rr, c0, c0, i + 1 if p in have else DASH, T.font(9, color=T.MUTED), T.ALIGN_RIGHT)
                self._name(rr, c0 + 1, p)
                for j, (key, col, head, fmt, concept) in enumerate(cols):
                    cell_src = p.cells.get(concept) if concept else None
                    tint = (T.TINT_FROM_LIGHT.get(cell_src.fill) if cell_src is not None and cell_src.fill else None)
                    self._value(rr, c0 + (2, 4, 5)[j], p, key, col, fmt, tint,
                                self._league_note(p, key, head, cell_src), bold=j == 0)
                if p in have:
                    val = p.v[k0]
                    H.put(ws, rr, c0 + 3, c0 + 3, H.bar(val, scale), T.font(9, color=T.DOWN if val < 0 else T.UP),
                          H.al(vertical="center"))
                self._data(rr, end, p, end + 1)
                H.height(ws, rr, 17)
                rr += 1
            H.frame(ws, r, c0, rr - 1, end + 1)
        return r + 3 + m.n

    @staticmethod
    def _league_note(p, key: str, head: str, cell_src) -> str:
        for b in H.BOARDS:
            if b.value == key and p.v.get(key) is not None:
                return H.value_note(p, b)
        if cell_src is None:
            return ""
        w = H._WORKING.search(cell_src.comment or "")
        return f"{head}. It is the cell on {cell_src.tab}." + (f" Full working: {w.group(1)}." if w else "")

    # ---- by category: the old Leaderboard tab's table
    def _by_category(self, r: int) -> int:
        import reader                                      # noqa: PLC0415
        ws, m = self.ws, self.m
        H.put(ws, r, B0, LAST_COL, "By category", T.font(13, bold=True))
        H.height(ws, r, 26)
        H.put(ws, r + 1, B0, LAST_COL, "Each project's rank inside its own category, by that category's key number. "
              "Every figure is the project's cell on the table tabs.", T.label_font())
        top = r + 2
        c_proj, c_rank, c_key, c_hvy, c_dil = _col(0, 0), _col(0, 2), _col(0, 3), _col(0, 4), _col(0, 5)
        c_nhy, c_data, c_day, c_line = _col(0, 6), _col(1, 1), _col(1, 2), _col(1, 3)
        heads = ((c_proj, c_proj + 1, "Project", "left"), (c_rank, c_rank, "Category rank", "right"),
                 (c_key, c_key, "Key number", "right"), (c_hvy, c_hvy, "Holder value yield", "right"),
                 (c_dil, c_dil, "Total dilution, % of float", "right"), (c_nhy, c_nhy + 1, "Net holder yield", "right"),
                 (c_data, c_data, "Data", "left"), (c_day, c_day, "Price as of", "left"),
                 (c_line, LAST_COL, "In one line", "left"))
        for c1, c2, text, align in heads:
            H.put(ws, top, c1, c2, text, T.label_font(), H.al(horizontal=align, vertical="center", wrap_text=True,
                                                                   indent=1 if align == "left" else 0))
        H.height(ws, top, 42)
        rr = top + 1
        ranks = category_ranks(m)
        cat = {1: reader.A1_TAB, 2: reader.A2_TAB, 3: reader.A3_TAB, 4: reader.A4_TAB}
        ranked_out: dict = {}
        for arch, rows in ranks.items():
            label = reader.ARCHETYPE_KEYS[arch][0] if arch in reader.ARCHETYPE_KEYS else "its key number"
            H.put(ws, rr, B0, LAST_COL, f"{cat.get(arch, 'No category')}  ·  ranked by {label.lower()}",
                  T.font(10, bold=True, color=T.MUTED), H.al(vertical="center", indent=1))
            H.height(ws, rr, 20)
            rr += 1
            ranked_out[arch] = [(rk, p.name) for rk, p in rows]
            for rank, p in rows:
                lab = m.labels[p.name]
                n = self._name(rr, c_proj, p, c_proj + 1)
                n.alignment = H.al(vertical="top", indent=1)
                src_rank = p.cells.get("rank")
                shown_rank = rank
                if rank == UNRANKED:
                    # "unranked" reads its short reason (reader_words.unranked_label), as on every other tab; a rank the
                    # reader holds as another code (parked) reads that code's label
                    kc = p.cells.get("key")
                    held = src_rank.value if src_rank is not None and isinstance(src_rank.value, str) else UNRANKED
                    shown_rank = (W.unranked_label(m.ctx.config.archetype_status(p.name, p.arch),
                                                   kc.value if kc is not None and isinstance(kc.value, str) else "")
                                  if held == UNRANKED else W.relabel(held))
                rc = H.put(ws, rr, c_rank, c_rank, shown_rank,
                           T.font(10 if rank != UNRANKED else 9, color=T.TEXT if rank != UNRANKED else T.MUTED),
                           H.al(horizontal="right", vertical="top", wrap_text=True))
                if rank == UNRANKED and src_rank is not None:
                    key_cell = p.cells.get("key")
                    why_cell = key_cell if key_cell is not None and isinstance(key_cell.value, str) else src_rank
                    H.note(rc, H.first_sentences(why_cell.comment, 2, 300) or "No measured key number.")
                self._quote(rr, c_key, p.cells.get("key"), "Key number")
                self._quote(rr, c_hvy, p.cells.get("hvy"), "Holder value yield")
                self._quote(rr, c_dil, p.cells.get("dil"), "Total dilution, % of float")
                self._quote(rr, c_nhy, p.cells.get("nhy"), "Net holder yield", c_nhy + 1)
                d = self._data(rr, c_data, p)
                d.alignment = H.al(vertical="top")
                H.put(ws, rr, c_day, c_day, str(last_price_day(m, p)), T.font(10, color=T.MUTED),
                      H.al(vertical="top"))
                text = line_for(p, rank, label, lab, reader.parked_reason(p.name) or "")
                self.lines[p.name] = text
                H.put(ws, rr, c_line, LAST_COL, text, T.font(10), H.al(wrap_text=True, vertical="top"))
                width = sum(ws.column_dimensions[get_column_letter(c)].width for c in range(c_line, LAST_COL + 1))
                codes = [str(ws.cell(rr, c).value or "") for c in (c_rank, c_key, c_hvy, c_dil, c_nhy)]
                tall = max((H.lines_for(t, 9.5) for t in codes if t and not t.startswith("=")), default=1)
                H.height(ws, rr, 14 * max(H.lines_for(text, width), tall) + 4)
                rr += 1
        H.frame(ws, top, B0, rr - 1, LAST_COL)
        self.ranked = ranked_out
        return rr

    def _quote(self, r: int, c: int, cell, what: str, c2: int | None = None) -> None:
        """A reader cell quoted by formula, with its format and tint; a code as a grey dash with its reason."""
        ws = self.ws
        if cell is None or cell.num is None:
            code = str(cell.value) if cell is not None and isinstance(cell.value, str) else ""
            shown = W.relabel(code) if code else DASH       # the one code-label map: reader_words
            out = H.put(ws, r, c, c2 or c, shown, T.font(9 if shown != DASH else 10, color=T.MUTED),
                        H.al(horizontal="right", vertical="top", wrap_text=True))
            H.note(out, self.m.missing(cell, what))
            return
        out = H.put(ws, r, c, c2 or c, f"={cell.ref}", T.font(10), H.al(horizontal="right", vertical="top"),
                    H.simple_fmt(cell.fmt))
        tint = T.TINT_FROM_LIGHT.get(cell.fill) if cell.fill else None
        if tint:
            for cc in range(c, (c2 or c) + 1):
                ws.cell(r, cc).fill = T.fill(tint)
        w = H._WORKING.search(cell.comment or "")
        H.note(out, f"{what}. It is the cell on {cell.tab}." + (f" Full working: {w.group(1)}." if w else ""))
        self.cells.append(out)


def add_leaderboards(wb, ctx, model=None, helper=None, moved_cards=()) -> dict:
    """Add the Leaderboards sheet, first, to the reader workbook `wb`. Returns {"anchors", "ranked", "provisional",
    "lines", "sheet"}: `anchors` is where each board starts, for Home's "View all" links. `moved_cards` are Insights
    cards that left Home (R45b): they are shown whole at the foot of this tab."""
    import config                                          # noqa: PLC0415
    import xlcalc                                          # noqa: PLC0415
    if SHEET in wb.sheetnames:
        raise ValueError("the workbook already has a Leaderboards sheet")
    m = model or H.model_for(wb, ctx)
    h = helper or H.Helper(wb, m)
    page = Boards(wb, m, h, moved_cards)
    X = xlcalc.Workbook(wb)
    bad = []
    for cell in page.cells:
        v = X.value(SHEET, cell.row, cell.column)
        if isinstance(v, xlcalc.XLError) or v is None:
            bad.append(f"{SHEET}!{cell.coordinate} = {cell.value} evaluates to {xlcalc.display(v)!r}")
    if bad:
        raise ValueError(f"Leaderboards: {len(bad)} formula(s) are not usable:\n  " + "\n  ".join(bad[:25]))
    frozen = getattr(config, "FROZEN_PROJECTS", {})
    prov = sorted(p["name"] for p in (getattr(ctx, "projects", None) or []) if p["name"] not in frozen)
    return {"anchors": page.anchors, "ranked": page.ranked, "provisional": prov, "lines": page.lines,
            "sheet": page.ws, "model": m, "helper": h}


__all__ = ["add_leaderboards", "provisional_lines", "line_for", "category_ranks", "SHEET"]

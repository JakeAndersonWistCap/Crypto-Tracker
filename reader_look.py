"""reader_look.py - THE READER'S LOOK AND WORDS (R45, Jake 2026-12-09: B0 the dark theme, B1 codes and wording).

`apply_look(wb, ctx)` finishes the openpyxl READER workbook in place, just before it is saved. PRESENTATION ONLY: no
stored number changes. It does four things to every visible tab it owns:

    1. WORDS (reader_words): a code cell shows its plain label ("blocked" reads "waiting on data"), a raw series or
       config name shows its plain name, and every hover note is cut to the house form (two plain sentences, one
       caveat, "Full working: audit file, <cell>").
    2. NUMBER FORMATS: $1.2bn / $345m / $12.3k, 1.2bn / 345m for token counts, one decimal for % and x. A format's own
       words (" · revenue", " — paused since …") are kept. Formats change; values do not.
    3. THE DARK THEME (reader_theme): the whole sheet dark through column styles, gridlines off, Segoe UI, the
       confidence tints remapped to their dark shades, a one-line tint legend on every page, green and red text for
       the sign of a change only, dark charts.
    4. TAB ORDER: Home, Leaderboards, Project (when they exist), All projects, the four category pages, Compare,
       Business, Charts, Glossary, Start here, Project notes. The first tab opens.

A tab in SELF_STYLED styles itself (the sibling lanes' pages): it is placed in the order and otherwise left alone.
Idempotent.
"""
from __future__ import annotations

import re

from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

import reader
import reader_theme as T
import reader_words as W

SELF_STYLED = {"Home", "Leaderboards", "Project"}
ZOOM = 90
HEADER_ROW, BAND_ROW, FIRST_DATA_ROW = 4, 3, 5
HEADER_HEIGHT, HEADER_TALL = 34, 48

DATA_TABS = (reader.SUMMARY, reader.A1_TAB, reader.A2_TAB, reader.A3_TAB, reader.A4_TAB, reader.COMPARISON,
             reader.BUSINESS)
TAB_ORDER = (reader.HOME, reader.LEADERBOARDS, reader.PROJECT, *DATA_TABS, reader.CHARTS, reader.DEFS, reader.ABOUT,
             reader.NOTES)
LEGEND_COL = {reader.DEFS: 4, reader.NOTES: 3, reader.CHARTS: 8}      # where the tint legend starts on a text tab
ARCH_OF_TAB = {reader.A1_TAB: 1, reader.A2_TAB: 2, reader.A3_TAB: 3, reader.A4_TAB: 4}

# ---- fills: the light audit-era shade -> its dark shade. A TINT KEEPS ITS ONE MEANING, CONFIDENCE. ----
# The three confidence shades are reader_theme's. A stale, hand-entered or modelled number is a real number with a
# caveat, so it takes the caveat shade (its hover note says which). The others are neutral greys and one violet, none
# of them near the three confidence shades.
NEUTRAL_NA = "1B1D21"            # "no number here" (the audit's n/a and gap grey)
NEUTRAL_HISTORY = "22252A"       # history still loading, a parked row, a section
NEUTRAL_UNVERIFIED = "2A2C31"    # no source found
# R45d item 2 (Jake 2026-12-10: "Violet tint: drop it. A cell flagged in the review queue takes the caveat shade, with
# 'under review: <why>' on hover."): the audit's review fill (build_workbook.FILL_REVIEW) maps to the caveat shade. The
# violet shade it had was "2A2140". The hover is written by _review_notes.
REVIEW_LIGHT = "E4DFEC"
GROUP = "1A2233"                 # a group row or divider
SELECT = "1D2A44"                # the period picker
FILL_MAP = {
    **T.TINT_FROM_LIGHT,
    "FCE4D6": T.TINT_CAVEAT, "FFE699": T.TINT_CAVEAT, "FFFF00": T.TINT_CAVEAT,
    "F2F2F2": NEUTRAL_NA, "EDEDED": NEUTRAL_HISTORY, "D9D9D9": NEUTRAL_UNVERIFIED, REVIEW_LIGHT: T.TINT_CAVEAT,
    "D9E1F2": GROUP, "1F3864": T.CARD,
    "FFF2CC": None,              # the audit's "headline figure" highlight is not a confidence band: no tint
    "F7F8FA": None, "2F5597": T.CARD, "5B8DB8": T.CARD,
}
DARK_FILLS = {T.BG, T.CARD, T.TINT_VERIFIED, T.TINT_CAVEAT, T.TINT_NOT_USABLE, NEUTRAL_NA, NEUTRAL_HISTORY,
              NEUTRAL_UNVERIFIED, GROUP, SELECT}
KEEP_FONT = {T.UP, T.DOWN, T.CAVEAT, T.MUTED, T.TEXT}
SIGN_WORDS = ("growth", "change")                                       # a change, by its header
SIGN_ENDS = (" 30d", " 90d")

# ---- number formats ----
USD_BIG = '[>=1000000000]$#,##0.0,,,"bn";[>=1000000]$#,##0,,"m";$#,##0.0,"k"'      # = reader_theme.FMT_USD
USD_SMALL = '$#,##0'
TOK_BIG = '[>=1000000000]#,##0.0,,,"bn";[>=1000000]#,##0,,"m";#,##0.0,"k"'         # = reader_theme.FMT_TOKENS
TOK_SMALL = '#,##0'
_OLD_USD = reader.FMT_USD.split(";")
_OLD_TOK_LOOK = '[>=1000000000]#,##0.0,,,"bn";[>=1000000]#,##0.0,,"m";#,##0'.split(";")
_DATA_REF = re.compile(r"^=_data!\$([A-Z]+)\$(\d+)$")
_DATA_ANNUAL = re.compile(r"^=_data!\$([A-Z]+)\$(\d+)\*365/_data!\$([A-Z]+)\$(\d+)$")


def _rgb(fill) -> str | None:
    if fill is None or fill.fill_type != "solid":
        return None
    v = fill.fgColor.rgb
    return str(v)[-6:].upper() if isinstance(v, str) else None


def _font_rgb(font) -> str | None:
    if font is None or font.color is None or not isinstance(font.color.rgb, str):
        return None
    return font.color.rgb[-6:].upper()


def _f(font, **kw) -> Font:
    keep = dict(name=T.FONT_NAME, size=T.SIZE_BODY, bold=font.b, italic=font.i, underline=font.u, strike=font.strike,
                vertAlign=font.vertAlign, color=T.TEXT)
    keep.update(kw)
    return Font(**keep)


def _header_cols(ws) -> list:
    return [(c, str(ws.cell(HEADER_ROW, c).value)) for c in range(1, ws.max_column + 1)
            if ws.cell(HEADER_ROW, c).value is not None]


def _project_rows(ws) -> list:
    return [r for r in range(FIRST_DATA_ROW, ws.max_row + 1)
            if ws.cell(r, 1).value not in (None, "") and ws.cell(r, 2).value is not None]


def _is_data_tab(ws) -> bool:
    return ws.title in DATA_TABS and ws.cell(HEADER_ROW, 1).value is not None


def _front_cols(ws) -> set:
    """The columns of a table that show when its column groups are closed, after Project and Token."""
    return {c for c, _h in _header_cols(ws)
            if c > 2 and not ws.column_dimensions[get_column_letter(c)].outlineLevel}


# ============================================================================================ 1. words
def _unranked_reason(ws, row: int, key_col: int | None) -> str:
    import config                                          # noqa: PLC0415
    name = str(ws.cell(row, 1).value or "")
    arch = ARCH_OF_TAB.get(ws.title)
    if arch is None:
        tags = (config.PROJECT_BY_NAME.get(name) or {}).get("archetypes") or []
        arch = int(tags[0]) if tags else 0
    key = ws.cell(row, key_col).value if key_col else ""
    return W.unranked_label(config.archetype_status(name, arch), key if isinstance(key, str) else "")


def _words(ws, out: dict) -> None:
    """Codes to labels, raw names to plain names, notes to the house form. A formula is never touched."""
    heads = {h: c for c, h in _header_cols(ws)} if _is_data_tab(ws) else {}
    rank_cols = {c: ((heads.get("Archetype key") or heads.get("Category key")) if ws.title == reader.COMPARISON else 3)
                 for h, c in heads.items() if h.startswith("Rank in")}
    rows = set(_project_rows(ws)) if heads else set()
    notes_tab = ws.title == reader.NOTES
    # R45 B7: a category page's key columns take Jake's wording (config.CATEGORY_PAGES), and the band row is cleared
    # over them. The header and the band as built go to the hidden sheet, as every other reworded cell does.
    front = _front_cols(ws) if ws.title in ARCH_OF_TAB and heads else set()
    key_labels = ({b: lab for (t, b), lab in reader.category_header_labels().items() if t == ws.title}
                  if front else {})
    lead = {c: (h, key_labels[h]) for h, c in heads.items() if h in key_labels}
    defs_labels = reader.category_header_labels() if ws.title == reader.DEFS else {}     # the Glossary's column list
    # the rank column first: its reason reads the key cell as it was written (the old code)
    keep_built = bool(heads) or notes_tab                  # the tabs the read-only checks judge (AS_BUILT)
    built = out.setdefault("as_built", {})
    for c, kc in rank_cols.items():
        for r in rows:
            cell = ws.cell(r, c)
            if cell.value == "unranked":
                built.setdefault((ws.title, cell.coordinate), ["unranked", None])
                cell.value = _unranked_reason(ws, r, kc)
                out["codes_relabelled"] += 1
    for cell in list(ws._cells.values()):
        v = cell.value
        if isinstance(v, str) and not v.startswith("="):
            new = v
            if (cell.row in rows and cell.column > 2) or (notes_tab and cell.column == 2 and cell.row >= FIRST_DATA_ROW):
                new = W.relabel(v)
                if new != v:
                    out["codes_relabelled"] += 1
            if new == v and "_" in v:
                new = W.humanize(v)
                if new != v:
                    out["names_made_plain"] += 1
            if cell.row not in rows and not (notes_tab and cell.column == 2):
                # a title, a header, a line of text: the old tab and column names never show
                keep = cell.row <= HEADER_ROW or (ws.title == reader.DEFS and cell.column == 6)   # an audit header, as written
                if cell.row == HEADER_ROW and new in key_labels:
                    new = key_labels[new]
                elif cell.row == BAND_ROW and front and cell.column > 2:
                    new = None if cell.column in front else W.BAND_LABELS.get(new, new)
                elif cell.column == 3 and (ws.cell(cell.row, 1).value, new) in defs_labels:
                    new = defs_labels[(ws.cell(cell.row, 1).value, new)]
                else:
                    new = W.HEADER_LABELS.get(new, None) or W.tab_words(new if keep else W.scrub(new))
            if new != v:
                if keep_built:
                    built.setdefault((ws.title, cell.coordinate), [None, None])[0] = v
                cell.value = new
        if cell.comment is not None:
            text = cell.comment.text
            if cell.column in lead and cell.row in rows and text.startswith(lead[cell.column][0] + " for "):
                text = lead[cell.column][1] + text[len(lead[cell.column][0]):]      # the note names the header shown
            text = W.plain_note(W.tab_words(text))
            if text != cell.comment.text:
                if keep_built:
                    built.setdefault((ws.title, cell.coordinate), [None, None])[1] = cell.comment.text
                cell.comment.text = text
                out["notes_rewritten"] += 1
            cell.comment.width, cell.comment.height = 340, 150


AS_BUILT = "_asbuilt"
# A label with a date, or a number with a status in its format, is shown short where its column cannot hold it at a
# readable size. The full words open the hover note. The value is unchanged.
_DATED_LABEL = re.compile(r"^(waiting on data|history still loading)(,? (?:until|ready) .+)$")
_STATUS_FORMAT = re.compile(r'^(?P<head>(?:.*;)?[^;"]*)"(?P<unit>[^"—]*?) — (?P<label>[^"]+)"$')
NO_NOTE = "<no note>"                                      # the cell had no note as built (reader_handover.as_built)
ROOM = 1.5                                                 # characters a unit of column width holds before the text is too small
TEXT_ROOM = 1.2                                            # characters of 10 pt words a unit of column width shows


def _width(ws, cell) -> float:
    return ws.column_dimensions[get_column_letter(cell.column)].width or 8.43


def _lead_note(ws, cell, lead: str, out: dict) -> None:
    """Put `lead` as the first line of the cell's hover note. The note as built is kept for the read-only checks."""
    from openpyxl.comments import Comment                  # noqa: PLC0415
    old = cell.comment.text if cell.comment is not None else ""
    slot = out.setdefault("as_built", {}).setdefault((ws.title, cell.coordinate), [None, None])
    if slot[1] is None:
        slot[1] = old or NO_NOTE
    cell.comment = Comment(f"{lead}\n\n{old}" if old else lead, "token-metrics")
    cell.comment.width, cell.comment.height = 340, 150


def _short_label(ws, cell, out: dict) -> None:
    m = _DATED_LABEL.match(cell.value)
    if len(cell.value) <= ROOM * _width(ws, cell):
        return
    if not m:                                              # a long label with no date (a rank's reason): room for it
        dim = ws.column_dimensions[get_column_letter(cell.column)]
        dim.width = max(dim.width or 8.43, min(20.0, round(len(cell.value) * 0.85, 1)))
        return
    full = cell.value
    slot = out.setdefault("as_built", {}).setdefault((ws.title, cell.coordinate), [None, None])
    if slot[0] is None:
        slot[0] = W.old_code(full)                         # the code as built, for reader_handover.as_built
    cell.value = m.group(1)
    _lead_note(ws, cell, full[0].upper() + full[1:] + ".", out)
    out["labels_shortened"] = out.get("labels_shortened", 0) + 1


def _short_mech_status(ws, cell, out: dict) -> None:
    """R45b (Jake 2026-12-10): a Buyback status or Burn status cell shows one short status ("active", "paused since 19
    Apr 2026", "off", "none", "unconfirmed"), derived by rule from its sentence (reader_words.status_short). The
    sentence, as the cell held it, opens the hover note after reader_words.STATUS_LEAD; `_asbuilt` keeps it as the
    cell's value as built, and reader_handover.full_label reads it back, so project_freeze compares the full text."""
    import config                                          # noqa: PLC0415
    full = cell.value
    arch = W.STATUS_HEADERS[ws.cell(HEADER_ROW, cell.column).value]
    project = ws.cell(cell.row, 1).value
    short = W.status_short(full, config.archetype_status(project, arch) if project else "")
    if not short or short == full or "\n" in full:
        return
    slot = out.setdefault("as_built", {}).setdefault((ws.title, cell.coordinate), [None, None])
    if slot[0] is None:
        slot[0] = full
    cell.value = short
    _lead_note(ws, cell, f"{W.STATUS_LEAD}{full}.", out)
    out["statuses_shortened"] = out.get("statuses_shortened", 0) + 1


def _short_status(ws, cell, out: dict) -> None:
    m = _STATUS_FORMAT.match(str(cell.number_format or ""))
    if not m or 7 + len(m.group("label")) <= ROOM * _width(ws, cell):
        return
    cell.number_format = m.group("head") + (f'"{m.group("unit")}"' if m.group("unit") else "")
    _lead_note(ws, cell, f"Status: {m.group('label')}.", out)
    out["statuses_to_notes"] = out.get("statuses_to_notes", 0) + 1


def _write_as_built(wb, built: dict, out: dict) -> None:
    """The hidden sheet `_asbuilt`: for every table cell this pass reworded, the code text and the note as the reader
    wrote them, before the plain words. Nothing is deleted from the reader (R45): the read-only checks that judge a
    cell by its code and its full reason (done_check, friday_check, headline_check, contradictions) read these through
    reader_handover.as_built, so they judge what they judged before. One row a cell: tab, cell, code, note. An empty
    code or note means that part was not reworded."""
    if AS_BUILT in wb.sheetnames:
        del wb[AS_BUILT]
    ws = wb.create_sheet(AS_BUILT)
    ws.sheet_state = "hidden"
    ws.append(["tab", "cell", "code as built", "note as built"])
    for (tab, coord), (code, note) in built.items():
        ws.append([tab, coord, code, note])
    out["as_built_cells"] = len(built)


# ============================================================================================ 2. number formats
def _cell_number(wb, cell):
    """The number a `=_data!$X$n` cell shows, or None where it is not such a cell (its size is then not known here)."""
    v = cell.value
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    if not isinstance(v, str) or reader.DATA_SHEET not in wb.sheetnames:
        return None
    ds = wb[reader.DATA_SHEET]

    def at(col, row):
        d = ds[f"{col}{row}"].value
        return float(d) if isinstance(d, (int, float)) and not isinstance(d, bool) else None

    m = _DATA_REF.match(v)
    if m:
        return at(m.group(1), m.group(2))
    m = _DATA_ANNUAL.match(v)                              # a 90-day figure x 365 / its covered days
    if m:
        q0, days = at(m.group(1), m.group(2)), at(m.group(3), m.group(4))
        return q0 * 365 / days if q0 is not None and days else None
    return None


def _price_format(n: float) -> str:
    """A price is shown to the cent from $1, and to four figures below it. Never a raw run of decimals."""
    n = abs(n)
    if n >= 1000:
        return "$#,##0"
    if n >= 1:
        return "$#,##0.00"
    if n >= 0.01:
        return "$0.0000"
    return "$0.000000"


def _swap(fmt: str, old: list, big: str, small: str, n) -> str | None:
    """`fmt` with the old three-part money or token pattern replaced, each part's own trailing words kept. None where
    `fmt` is not that pattern."""
    parts = fmt.split(";")
    if len(parts) != len(old) or not all(p.startswith(o) for p, o in zip(parts, old)):
        return None
    tails = [p[len(o):] for p, o in zip(parts, old)]
    if n is not None and abs(n) < 1000:
        return small + tails[-1]
    return ";".join(b + t for b, t in zip(big.split(";"), tails))


def _formats(wb, ws, out: dict) -> None:
    for cell in ws._cells.values():
        fmt = cell.number_format
        if cell.value is None or not fmt or fmt in ("General", "@"):
            if fmt == "General" and isinstance(cell.value, float) and cell.value != int(cell.value):
                cell.number_format = "#,##0.0"                    # no raw decimals
                out["formats"] += 1
            continue
        if isinstance(cell.value, str) and not cell.value.startswith("="):
            continue
        n = _cell_number(wb, cell)
        new = None
        if fmt == reader.FMT_PRICE:
            new = _price_format(n) if n is not None else None
        elif fmt.startswith(_OLD_USD[0]):
            new = _swap(fmt, _OLD_USD, USD_BIG, USD_SMALL, n)
        elif fmt.startswith(_OLD_TOK_LOOK[0]):
            new = _swap(fmt, _OLD_TOK_LOOK, TOK_BIG, TOK_SMALL, n)
        elif fmt == reader.FMT_TOK or (fmt.startswith(reader.FMT_TOK + '"') and ";" not in fmt):
            tail = fmt[len(reader.FMT_TOK):]
            if n is not None and abs(n) >= 1e6:
                new = ";".join(p + tail for p in TOK_BIG.split(";"))
        if new and new != fmt:
            cell.number_format = new
            out["formats"] += 1


# ============================================================================================ 3. the dark theme
_SIDE = Side(style="thin", color=T.CARD_BORDER)
ROW_LINE = Border(bottom=_SIDE)
BOX = Border(left=_SIDE, right=_SIDE, top=_SIDE, bottom=_SIDE)


def _dark_fill(cell) -> None:
    rgb = _rgb(cell.fill)
    if rgb is None:
        cell.fill = T.FILL_BG
    elif rgb in DARK_FILLS:
        return
    else:
        new = FILL_MAP.get(rgb, NEUTRAL_HISTORY)
        cell.fill = T.fill(new) if new else T.FILL_BG


def _dark_sheet(ws) -> None:
    """The whole sheet dark through column styles: every used column, then one range to the last column."""
    last = max(ws.max_column, 26) + 2
    T.dark_sheet(ws, last_col=last)
    tail = ws.column_dimensions[get_column_letter(last + 1)]
    tail.min, tail.max = last + 1, 16384
    tail.fill, tail.font = T.FILL_BG, T.font()
    ws.sheet_view.zoomScale = ZOOM
    ws.sheet_properties.tabColor = T.CARD_BORDER


def _legend(ws, row: int, col: int) -> None:
    """The one-line tint legend: four small cells, each in the shade it explains."""
    lab = ws.cell(row, col, "Tint")
    lab.font, lab.fill = T.font(T.SIZE_LABEL, color=T.MUTED), T.FILL_BG
    lab.alignment = Alignment(horizontal="right", vertical="center")
    for i, (text, shade) in enumerate((("verified", T.TINT_VERIFIED), ("has a caveat", T.TINT_CAVEAT),
                                       ("not usable", T.TINT_NOT_USABLE), ("computed here", None)), start=1):
        c = ws.cell(row, col + i, text)
        c.font = T.font(T.SIZE_LABEL, color=T.TEXT if shade else T.MUTED)
        c.fill = T.fill(shade) if shade else T.FILL_BG
        c.alignment = Alignment(horizontal="center", vertical="center", shrink_to_fit=True)
        c.border = BOX


def _title_rows(ws) -> None:
    """Row 1: the tab's name, then the legend. The old long title joins the line under it."""
    a1 = ws.cell(1, 1)
    old = str(a1.value or "")
    sub_col = 6 if ws.title == reader.COMPARISON else 1
    if old and old != ws.title and not old.startswith("="):
        rest = old.split(" — ", 1)[1] if " — " in old else ""
        a1.value = ws.title
        sub = ws.cell(2, sub_col)
        if rest and isinstance(sub.value, (str, type(None))) and rest.lower() not in str(sub.value or "").lower():
            sub.value = (rest[:1].upper() + rest[1:] + ". " + str(sub.value or "")).strip()
    a1.font = T.font(T.SIZE_TITLE, bold=True)
    ws.row_dimensions[1].height = 26
    for c in (ws.cell(2, sub_col), ws.cell(3, 1)):
        if isinstance(c.value, str):
            c.font = T.font(T.SIZE_LABEL, color=T.MUTED)
            c.alignment = Alignment(vertical="center", wrap_text=False)


def _style_data_tab(ws, out: dict) -> None:
    cols = _header_cols(ws)
    ncols = max(c for c, _ in cols)
    rows = _project_rows(ws)
    rowset = set(rows)
    front = _front_cols(ws) if ws.title in ARCH_OF_TAB else set()
    _title_rows(ws)
    if ws.title == reader.COMPARISON:
        for ref in ("B2", "D2"):
            ws[ref].fill, ws[ref].border = T.fill(SELECT), BOX
            ws[ref].font = T.font(11, bold=True)
        ws["A2"].font = T.font(T.SIZE_BODY, bold=True)
        ws["C2"].font = T.font(T.SIZE_LABEL, color=T.MUTED)
    for cell in list(ws._cells.values()):
        r, c = cell.row, cell.column
        if r <= 2 or (r == 3 and c == 1):
            if _rgb(cell.fill) not in DARK_FILLS:
                cell.fill = T.FILL_BG
            continue
        if r == BAND_ROW:
            cell.fill = T.FILL_BG
            if cell.value is not None:
                cell.font = T.font(T.SIZE_LABEL, bold=True, color=T.MUTED)
            continue
        if r == HEADER_ROW:
            cell.fill, cell.border = T.FILL_CARD, ROW_LINE
            cell.font = T.font(T.SIZE_LABEL, bold=True)
            cell.alignment = Alignment(wrap_text=True, vertical="center", horizontal=cell.alignment.horizontal)
            continue
        _dark_fill(cell)
        v = cell.value
        rgb = _font_rgb(cell.font)
        is_text_value = isinstance(v, str) and not v.startswith("=")
        if r in rowset and c <= ncols:
            cell.border = ROW_LINE
            if is_text_value and c > 2 and ws.cell(HEADER_ROW, c).value in W.STATUS_HEADERS:
                _short_mech_status(ws, cell, out)          # R45b: one short status, the sentence in the hover
                v = cell.value
            if is_text_value and c > 2 and W.is_label(v):
                _short_label(ws, cell, out)
                v = cell.value
                cell.font = _f(cell.font, size=T.SIZE_LABEL, italic=v != W.DASH, color=T.MUTED, bold=False)
                cell.alignment = Alignment(horizontal="center" if v == W.DASH else "right", vertical="center",
                                           shrink_to_fit=True)
                out["codes_styled"] += 1
                continue
            if is_text_value and c > 2 and v.startswith(("Thin",)) and ws.cell(HEADER_ROW, c).value == "Data":
                cell.font = _f(cell.font, color=T.CAVEAT)
                continue
        if r not in rowset and c == 1 and v is not None and ws.cell(r, 2).value is None:      # a divider row
            cell.font = _f(cell.font, bold=True, color=T.MUTED)
            for cc in range(1, ncols + 1):
                ws.cell(r, cc).fill = T.fill(GROUP)
            continue
        cell.font = _f(cell.font, color=rgb if rgb in KEEP_FONT else (T.MUTED if rgb in ("7F7F7F", "595959", "808080")
                                                                     else T.TEXT))
        if r in rowset and c > 2 and not cell.alignment.wrap_text and not is_text_value:
            _short_status(ws, cell, out)
            side = cell.alignment.horizontal
            if side is None and ws.title in ARCH_OF_TAB and isinstance(v, str) and v.startswith("="):
                side = "right"                             # a period formula that reads a code stands with the numbers
            cell.alignment = Alignment(horizontal=side, vertical="center", shrink_to_fit=True)
        elif r in rowset and c in front and is_text_value and len(v) > TEXT_ROOM * _width(ws, cell):
            # words longer than their key column (Buyback status): the cell shows what fits, the hover opens with all
            if not (cell.comment is not None and cell.comment.text.startswith(v)):
                _lead_note(ws, cell, v, out)
    for c, _h in cols:                                     # a number that carries its own words needs the room
        dim = ws.column_dimensions[get_column_letter(c)]
        if _h == "Token" and (dim.width or 8.43) < 10.5:   # the longest tickers (MORPHO, VIRTUAL) fit
            dim.width = 10.5
        # R45b lane R: room for the number and its longest words at full size (" · holder revenue" shrank to a
        # small print in 17)
        words = [len(m) for r in rows for m in re.findall(r'" ·([^"]*)"', ws.cell(r, c).number_format or "")]
        if words and (dim.width or 8.43) < max(17, max(words) + 8):
            dim.width = max(17, max(words) + 8)
        # R45d: a key column's header takes two lines at most ("Emissions and unlocks, % of float" took three and ran
        # into the header beside it)
        if c in front and len(str(_h)) > 2.0 * (dim.width or 8.43):
            dim.width = round(len(str(_h)) / 2.0 + 3, 1)
    tall = any(len(str(h)) > 2.0 * (ws.column_dimensions[get_column_letter(c)].width or 8.43)
               and not ws.column_dimensions[get_column_letter(c)].hidden for c, h in cols)
    ws.row_dimensions[HEADER_ROW].height = HEADER_TALL if tall else HEADER_HEIGHT
    heads = {h.strip().lower(): c for c, h in cols}
    tok = heads.get("token") or heads.get("project") or 1
    ws.freeze_panes = ws.cell(FIRST_DATA_ROW, tok + 1)
    # the legend's five cells stand in columns that show: a category page with five key columns starts it one column in
    _legend(ws, 1, max(3, min(4, max(front) - 4)) if front else 4)


def _has_rule(ws, sqref: str, kind: str, key: str) -> bool:
    for cf in ws.conditional_formatting:
        if str(cf.sqref) != sqref:
            continue
        for r in cf.rules:
            if r.type != kind:
                continue
            if kind == "dataBar" and r.dataBar is not None and r.dataBar.color is not None \
                    and r.dataBar.color.rgb[-6:] == key:
                return True
            if kind == "expression" and r.dxf is not None and r.dxf.font is not None \
                    and r.dxf.font.color is not None and r.dxf.font.color.rgb[-6:] == key:
                return True
    return False


def _sign_and_bars(ws, out: dict) -> None:
    """Green and red text for the sign of a change only. No in-cell bars: colour means confidence (the tint) and
    the sign of a change, nothing else."""
    rows = _project_rows(ws)
    if not rows:
        return
    lo, hi = rows[0], rows[-1]
    for c, h in _header_cols(ws):
        low = h.lower()
        if not (any(w in low for w in SIGN_WORDS) or low.endswith(SIGN_ENDS)) or low.startswith("what changed"):
            continue
        col = get_column_letter(c)
        sq = f"{col}{lo}:{col}{hi}"
        out["sign_columns"].append(f"{ws.title}!{h}")
        for colour, op in ((T.UP, ">"), (T.DOWN, "<")):
            if not _has_rule(ws, sq, "expression", colour):
                # ISNUMBER guard: a spreadsheet ranks text above every number, so a bare "> 0" would colour the codes
                ws.conditional_formatting.add(sq, FormulaRule(
                    formula=[f"AND(ISNUMBER({col}{lo}),{col}{lo}{op}0)"], font=Font(color=colour)))


def _style_text_tab(ws) -> None:
    """A tab of text (Glossary, Start here, Project notes, Charts): dark, the house font, its own emphasis kept."""
    for cell in list(ws._cells.values()):
        rgb = _rgb(cell.fill)
        head = rgb == "1F3864"
        _dark_fill(cell)
        f = cell.font
        frgb = _font_rgb(f)
        size = f.sz or T.SIZE_BODY
        if cell.row == 1 and cell.column == 1:
            cell.font = T.font(T.SIZE_TITLE, bold=True)
        elif head:
            cell.font = T.font(T.SIZE_LABEL, bold=True)
            cell.border = ROW_LINE
        elif isinstance(cell.value, str) and not cell.value.startswith("=") and W.is_label(cell.value) \
                and ws.title == reader.NOTES and cell.column == 2:
            cell.font = _f(f, size=T.SIZE_LABEL, italic=cell.value != W.DASH, color=T.MUTED, bold=False)
        else:
            colour = frgb if frgb in KEEP_FONT else (T.MUTED if frgb in ("7F7F7F", "595959", "808080") or f.i
                                                     else T.TEXT)
            cell.font = _f(f, size=min(float(size), 12.0) if size else T.SIZE_BODY, color=colour)


# ============================================================================================ charts
def _dark_chart(ch) -> None:
    """Chart and plot area filled dark, light grey axis text, no borders, thin gridlines, the house series colours."""
    from openpyxl.chart.shapes import GraphicalProperties  # noqa: PLC0415
    from openpyxl.chart.text import RichText               # noqa: PLC0415
    from openpyxl.drawing.line import LineProperties       # noqa: PLC0415
    from openpyxl.drawing.text import CharacterProperties, Paragraph, ParagraphProperties   # noqa: PLC0415

    def text(colour: str, size: int = 900, bold: bool = False) -> RichText:
        cp = CharacterProperties(sz=size, b=bold, solidFill=colour, latin=None)
        return RichText(p=[Paragraph(pPr=ParagraphProperties(defRPr=cp), endParaRPr=cp)])

    def no_line() -> LineProperties:
        return LineProperties(noFill=True)

    ch.graphical_properties = GraphicalProperties(solidFill=T.BG, ln=no_line())
    ch.plot_area.graphicalProperties = GraphicalProperties(solidFill=T.BG, ln=no_line())
    for ax in (getattr(ch, "x_axis", None), getattr(ch, "y_axis", None)):
        if ax is None:
            continue
        ax.txPr = text(T.MUTED)
        ax.spPr = GraphicalProperties(ln=LineProperties(solidFill=T.GRIDLINE, w=6350))
        if ax.majorGridlines is not None:
            ax.majorGridlines.spPr = GraphicalProperties(ln=LineProperties(solidFill=T.GRIDLINE, w=6350))
        if ax.title is not None and ax.title.tx is not None and ax.title.tx.rich is not None:
            for p in ax.title.tx.rich.p:
                for run in (p.r or []):
                    run.rPr = CharacterProperties(sz=900, solidFill=T.MUTED)
    if ch.title is not None and ch.title.tx is not None and ch.title.tx.rich is not None:
        for p in ch.title.tx.rich.p:
            for run in (p.r or []):
                run.rPr = CharacterProperties(sz=1100, b=True, solidFill=T.TEXT)
    if ch.legend is not None:
        ch.legend.txPr = text(T.MUTED)
    series = list(getattr(ch, "series", []) or [])
    for i, s in enumerate(series):
        colour = T.CHART_SERIES[i % len(T.CHART_SERIES)]
        gp = s.graphicalProperties or GraphicalProperties()
        tag = type(ch).__name__
        if tag == "BarChart":
            gp.solidFill, gp.ln = colour, no_line()
        elif tag == "LineChart":
            gp.ln = LineProperties(solidFill=colour, w=19050)
        s.graphicalProperties = gp
        if tag == "ScatterChart" and s.marker is not None and s.marker.symbol not in (None, "none"):
            s.marker.graphicalProperties = GraphicalProperties(solidFill=colour, ln=LineProperties(solidFill=colour))
        if s.dLbls is not None:
            s.dLbls.txPr = text(T.MUTED, 800)
    if getattr(ch, "dataLabels", None) is not None:
        ch.dataLabels.txPr = text(T.MUTED, 800)


# ============================================================================================ review-queue cells
# R45d item 2 (Jake 2026-12-10). A cell whose audit cell is flagged to the Review Queue takes the caveat shade (FILL_MAP)
# and its hover opens with "under review: <why>". The why is the open Review Queue row of the series the audit cell
# reads, in plain words (reader_words.review_why). Presentation only: the audit cell, its fill and its note are what the
# Data label reads (reader_labels), and they do not change.
_WORKING_REF = re.compile(r"(?:'([^']+)'|([A-Za-z][A-Za-z0-9 &()]*?))!\$?([A-Z]{1,3})\$?(\d+)")
_DATA_KEY = re.compile(r'&"\|([A-Za-z0-9_]+)"')
_CELL_REF = re.compile(r"(?:'([^']+)'|([A-Za-z][A-Za-z0-9_]*))!\$?([A-Z]{1,3})\$?(\d+)\b(?!:)")


_REVIEW_CACHE: dict = {}
REVIEW_HITS: list = []                                     # (tab, cell, project, series read, why) of the last build


def _review_sources(ws) -> dict:
    """{coordinate: [(audit sheet, coordinate)]} of the cells on `ws` that carry the audit's review fill, read from the
    "Working:" line of each note as built (before the look puts the tab names into plain words)."""
    out = {}
    for cell in ws._cells.values():
        if _rgb(cell.fill) != REVIEW_LIGHT or cell.comment is None:
            continue
        text = cell.comment.text
        at = text.rfind("Working:")
        refs = [(m.group(1) or m.group(2).strip(), f"{m.group(3)}{m.group(4)}")
                for m in _WORKING_REF.finditer(text[at:] if at >= 0 else "")]
        out[cell.coordinate] = refs
    return out


def _series_read(awb, sheet: str, coord: str, depth: int = 0) -> tuple:
    """(project, {series}) an audit cell reads: the Data keys its formula names, following plain cell references."""
    if sheet not in awb.sheetnames or depth > 3:
        return None, set()
    ws = awb[sheet]
    c = ws[coord]
    if sheet == "Data":
        key = str(ws.cell(c.row, 1).value or "")
        proj, _, m = key.partition("|")
        return (proj or None), ({m} if m else set())
    proj = ws.cell(c.row, 1).value
    v = c.value
    found = set(_DATA_KEY.findall(v)) if isinstance(v, str) and v.startswith("=") else set()
    if isinstance(v, str) and v.startswith("="):
        for m in _CELL_REF.finditer(v):
            t = m.group(1) or m.group(2)
            if t == "Data" or t == sheet and f"{m.group(3)}{m.group(4)}" == coord:
                continue
            p2, s2 = _series_read(awb, t, f"{m.group(3)}{m.group(4)}", depth + 1)
            found |= s2
            proj = proj or p2
    return (str(proj) if proj else None), found


def _review_rows(awb) -> dict:
    """{project: [row as a dict]} of the OPEN rows of the audit's Review Queue (an answered row is not open)."""
    if "Review Queue" not in awb.sheetnames:
        return {}
    ws = awb["Review Queue"]
    heads = [ws.cell(4, c).value for c in range(1, 13)]
    out: dict = {}
    for r in range(5, ws.max_row + 1):
        a = ws.cell(r, 1).value
        if isinstance(a, str) and a.startswith("ANSWERED"):
            break
        if not a or ws.cell(r, 2).value is None:
            continue
        out.setdefault(str(a), []).append({h: ws.cell(r, c).value for c, h in enumerate(heads, start=1) if h})
    return out


def _review_notes(ws, flagged: dict, ctx, out: dict) -> None:
    if not flagged:
        return
    A = getattr(ctx, "A", None)
    awb = getattr(A, "wb", None)
    if awb is None:
        return
    if _REVIEW_CACHE.get("wb") is not awb:
        _REVIEW_CACHE.update(wb=awb, rows=_review_rows(awb))
    rows = _REVIEW_CACHE["rows"]
    for coord, refs in flagged.items():
        cell = ws[coord]
        proj, series = None, set()
        for sheet, ac in refs:
            p, s = _series_read(awb, sheet, ac)
            proj, series = proj or p, series | s
        mine = rows.get(proj or "", [])
        hit = [r for r in mine if r.get("Metric") in series]
        if not hit:                                        # a derived series named after the one flagged
            hit = [r for r in mine if any(str(r.get("Metric")) in s or s in str(r.get("Metric")) for s in series)]
        why = W.review_why(hit)
        if cell.comment is not None:                       # the audit's own FLAGGED caveat gives way to the reason
            keep = [p for p in cell.comment.text.split("\n\n") if not p.startswith("Caveat: FLAGGED")]
            slot = out.setdefault("as_built", {}).setdefault((ws.title, cell.coordinate), [None, None])
            if slot[1] is None:
                slot[1] = cell.comment.text
            cell.comment.text = "\n\n".join(keep)
        _lead_note(ws, cell, f"under review: {why}", out)
        out["review_cells"] = out.get("review_cells", 0) + 1
        REVIEW_HITS.append((ws.title, coord, proj, sorted(series), why))


# ============================================================================================ small percentages
# R45d (Jake 2026-12-10): "Small numbers: a percentage under 1% shows two decimals (Ethereum's holder value yield reads
# 0.0%)." A number format cannot do it in both Excel and LibreOffice: a conditioned section drops the minus sign of a
# small negative in LibreOffice. So each percentage cell keeps its format, and one conditional format per run of cells
# gives a value under 1% either way, and not 0, the same format with two decimals. The value is unchanged.
_PCT_ONE = "0.0%"
_SMALL_ID = 950                                            # dxf number format ids, clear of the workbook's own


def _small_percent(wb) -> int:
    from openpyxl.formatting.rule import Rule              # noqa: PLC0415
    from openpyxl.styles.differential import DifferentialStyle  # noqa: PLC0415
    from openpyxl.styles.numbers import NumberFormat       # noqa: PLC0415
    ids: dict = {}
    n = 0
    for ws in wb.worksheets:
        if ws.sheet_state != "visible":
            continue
        runs: dict = {}
        for cell in ws._cells.values():
            fmt = cell.number_format or ""
            if _PCT_ONE not in fmt or "[" in fmt or " pp" in fmt or cell.value is None:
                continue
            if isinstance(cell.value, str) and not cell.value.startswith("="):
                continue
            runs.setdefault((cell.column, fmt), []).append(cell.row)
        for (col, fmt), rows in runs.items():
            small = fmt.replace(_PCT_ONE, "0.00%")
            if small not in ids:
                ids[small] = _SMALL_ID + len(ids)
            rows.sort()
            start = prev = rows[0]
            for r in rows[1:] + [None]:
                if r is not None and r == prev + 1:
                    prev = r
                    continue
                first = f"{get_column_letter(col)}{start}"
                rng = first if start == prev else f"{first}:{get_column_letter(col)}{prev}"
                dxf = DifferentialStyle(numFmt=NumberFormat(numFmtId=ids[small], formatCode=small))
                ws.conditional_formatting.add(rng, Rule(type="expression", dxf=dxf, formula=[
                    f"AND(ISNUMBER({first}),ABS({first})<0.01,{first}<>0)"]))
                n += 1
                if r is not None:
                    start = prev = r
    return n


# ============================================================================================ the pass
def apply_look(wb, ctx=None) -> dict:
    """Finish the reader workbook in place; returns what it did. `ctx` (the reader build's Ctx) is optional."""
    REVIEW_HITS.clear()
    out = {"data_tabs": [], "codes_relabelled": 0, "names_made_plain": 0, "notes_rewritten": 0, "codes_styled": 0,
           "formats": 0, "sign_columns": [], "bar_columns": [], "bar_columns_missing": [], "charts": 0,
           "tab_order": [], "self_styled": []}
    for ws in list(wb._sheets):
        if ws.sheet_state != "visible":
            continue
        if ws.title in SELF_STYLED:
            out["self_styled"].append(ws.title)
            continue
        flagged = _review_sources(ws)
        _words(ws, out)
        _review_notes(ws, flagged, ctx, out)
        _formats(wb, ws, out)
        _dark_sheet(ws)
        if _is_data_tab(ws):
            _style_data_tab(ws, out)
            _sign_and_bars(ws, out)
            out["data_tabs"].append(ws.title)
        else:
            _style_text_tab(ws)
            if ws.title in LEGEND_COL:                     # Start here explains the tints in its own lines
                _legend(ws, 1, LEGEND_COL[ws.title])
        for ch in ws._charts:
            _dark_chart(ch)
            out["charts"] += 1
    _write_as_built(wb, out.pop("as_built", {}), out)
    out["small_percent_ranges"] = _small_percent(wb)
    # tab order: the listed tabs, any other visible tab, then the hidden ones (as they were)
    by = {ws.title: ws for ws in wb._sheets}
    listed = [by[n] for n in TAB_ORDER if n in by]
    rest = [ws for ws in wb._sheets if ws not in listed and ws.sheet_state == "visible"]
    hidden = [ws for ws in wb._sheets if ws not in listed and ws.sheet_state != "visible"]
    wb._sheets = listed + rest + hidden
    first = wb._sheets[0]
    for ws in wb._sheets:
        ws.sheet_view.tabSelected = ws is first
    wb.active = 0
    out["tab_order"] = [ws.title for ws in wb._sheets]
    return out

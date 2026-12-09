"""reader_theme.py - the reader's shared look (R45, Jake 2026-12-09): colours, fonts, number formats, plain-number text
and the block-character trend line. Presentation only: nothing here reads or changes a value. Every reader page imports
its look from here so the pages match.
"""
from __future__ import annotations

from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

# ---- colours (hex, no #) ---------------------------------------------------------------------------------------------
BG = "0B0C0E"            # page background
CARD = "15171A"          # card background
CARD_BORDER = "26292E"   # thin card border
TEXT = "F2F3F5"          # main text
MUTED = "8B9099"         # labels and secondary text
UP = "2ED3A0"            # up or good (the sign of a change only)
DOWN = "F0616D"          # down or bad (the sign of a change only)
CAVEAT = "F5B041"        # caveat
CHART_SERIES = ("2ED3A0", "8B7CF6", "4DA3FF")
GRIDLINE = "26292E"

# a cell tint keeps its one meaning, confidence; only the shades change. "computed here" has no tint.
TINT_VERIFIED = "12352A"
TINT_CAVEAT = "3B2E12"
TINT_NOT_USABLE = "3B1518"
# the audit-era light fills (reader.FILL_*) and the dark shade each becomes
TINT_FROM_LIGHT = {"D6E9CE": TINT_VERIFIED, "FDE9D0": TINT_CAVEAT, "F4CCCC": TINT_NOT_USABLE}
LEGEND = "Tint: green = verified · amber = has a caveat · red = not usable · no tint = computed here"

# ---- fonts -----------------------------------------------------------------------------------------------------------
FONT_NAME = "Segoe UI"   # falls back to Calibri where Segoe UI is not installed
FONT_FALLBACK = "Calibri"
SIZE_BODY, SIZE_LABEL, SIZE_CARD_NUMBER, SIZE_TITLE = 10, 9, 22, 16


def font(size: float = SIZE_BODY, *, bold: bool = False, color: str = TEXT, italic: bool = False,
         underline: str | None = None) -> Font:
    return Font(name=FONT_NAME, size=size, bold=bold, italic=italic, color=color, underline=underline)


def label_font() -> Font:
    return font(SIZE_LABEL, color=MUTED)


def card_number_font() -> Font:
    return font(SIZE_CARD_NUMBER, bold=True)


def fill(hex_colour: str) -> PatternFill:
    return PatternFill("solid", fgColor=hex_colour)


FILL_BG, FILL_CARD = fill(BG), fill(CARD)
_SIDE = Side(style="thin", color=CARD_BORDER)
BORDER_CARD = Border(left=_SIDE, right=_SIDE, top=_SIDE, bottom=_SIDE)
ALIGN_LEFT = Alignment(horizontal="left", vertical="center", wrap_text=False)
ALIGN_WRAP = Alignment(horizontal="left", vertical="top", wrap_text=True)
ALIGN_RIGHT = Alignment(horizontal="right", vertical="center")

# ---- number formats (Excel and LibreOffice) --------------------------------------------------------------------------
FMT_USD = '[>=1000000000]$#,##0.0,,,"bn";[>=1000000]$#,##0,,"m";$#,##0.0,"k"'   # $1.2bn, $345m, $12.3k
FMT_USD_SMALL = '$#,##0.00'                                                      # a price under $1,000
FMT_PCT = '0.0%'
FMT_PCT_SIGNED = '+0.0%;-0.0%;0.0%'
FMT_X = '0.0"x"'
FMT_TOKENS = '[>=1000000000]#,##0.0,,,"bn";[>=1000000]#,##0,,"m";#,##0.0,"k"'   # 1.2bn, 345m


# ---- plain-number text (for sentences and labels built at build time) ------------------------------------------------
def usd(v) -> str:
    """$1.2bn, $345m, $12.3k, $950, $0.42. '' for None."""
    if v is None:
        return ""
    a, s = abs(float(v)), "-" if float(v) < 0 else ""
    if a >= 1e9:
        return f"{s}${a / 1e9:.1f}bn"
    if a >= 1e6:
        return f"{s}${a / 1e6:.0f}m"
    if a >= 1e3:
        return f"{s}${a / 1e3:.1f}k"
    return f"{s}${a:.0f}" if a >= 10 else f"{s}${a:.2f}"


def tokens(v) -> str:
    """1.2bn, 345m, 12.3k."""
    if v is None:
        return ""
    a, s = abs(float(v)), "-" if float(v) < 0 else ""
    if a >= 1e9:
        return f"{s}{a / 1e9:.1f}bn"
    if a >= 1e6:
        return f"{s}{a / 1e6:.0f}m"
    if a >= 1e3:
        return f"{s}{a / 1e3:.1f}k"
    return f"{s}{a:.0f}"


def pct(v, signed: bool = False) -> str:
    """12.3% (a fraction in). '' for None."""
    if v is None:
        return ""
    return f"{float(v) * 100:+.1f}%" if signed else f"{float(v) * 100:.1f}%"


def mult(v) -> str:
    """12.3x."""
    return "" if v is None else f"{float(v):.1f}x"


# ---- the 13-point weekly trend line ----------------------------------------------------------------------------------
SPARK_BLOCKS = "▁▂▃▄▅▆▇█"


def spark(values) -> tuple[str, str]:
    """(13 block characters or fewer, colour) from a list of weekly values, oldest first. None values are skipped, never
    filled. Mint when the last point is at or above the first, red when below. ('', MUTED) with fewer than 2 points."""
    pts = [float(v) for v in values if v is not None][-13:]
    if len(pts) < 2:
        return "", MUTED
    lo, hi = min(pts), max(pts)
    span = (hi - lo) or 1.0
    text = "".join(SPARK_BLOCKS[min(7, int((p - lo) / span * 7.999))] for p in pts)
    return text, (UP if pts[-1] >= pts[0] else DOWN)


# ---- the dark sheet --------------------------------------------------------------------------------------------------
def dark_sheet(ws, *, last_col: int = 60, headings: bool = True) -> None:
    """Fill the whole sheet dark through column styles (not just the used range), gridlines off. `headings=False` also
    hides the row and column headings (Home and Project)."""
    from openpyxl.utils import get_column_letter
    ws.sheet_view.showGridLines = False
    ws.sheet_view.showRowColHeaders = headings
    ws.sheet_properties.tabColor = CARD_BORDER
    for c in range(1, last_col + 1):
        dim = ws.column_dimensions[get_column_letter(c)]
        dim.fill = FILL_BG
        dim.font = font()

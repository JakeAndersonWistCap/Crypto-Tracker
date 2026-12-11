"""reader.py — THE READER WORKBOOK (Round P1, Jake 2026-10-27; Round P2a, the walkthrough build, Jake 2026-10-27).

build_workbook writes the full workbook — every tab, every working column — which the daily run saves as
token_metrics_audit.xlsx. This module derives token_metrics.xlsx from the same build, in memory: About, Summary, the
four archetype tabs, Comparison, Business, Project notes (P3-6: the columns of one project's own mechanism), Charts,
Definitions, a hidden `_data` sheet holding every number the reader shows (each value cell is a formula on it), and a
hidden `_series` sheet holding the daily series the period columns read, so a growth or price change follows the
period selector — any period, custom included — and recalculates.

Cell rules (P1-2): a value cell holds a number, or one short code — n/a, blocked, not wired, by design, parked (and
"unranked" or "secondary" in a rank column) — in the code's colour with the reason in its comment. Headers are at
most 35 characters, plain English; the full definition is the header's comment and a Definitions row. Confidence is
the fill of the audit cell each number comes from. Every number's comment names its audit cell.

Nothing is lost (P1-9): reader_column_map.csv names every audit column's place in the reader (or "audit only"), and
HEADLINE_LOCATIONS maps every headline the reader shows to its new cell (measuring_guard reads them there).
"""
from __future__ import annotations

import csv
import re
from copy import copy
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import FormatObject, FormulaRule, IconSet, Rule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

FONT = "Arial"
DATA_SHEET = "_data"
SERIES_SHEET = "_series"
# R45 (Jake 2026-12-09, the reader redesign): the reader's tab names. The old names are in OLD_TAB_NAMES; the frozen
# baselines still key reader cells by the old names and are compared through the declared presentation handover
# (reader_handover, config.R45_PRESENTATION_HANDOVER).
ABOUT, SUMMARY, DEFS = "Start here", "All projects", "Glossary"
A1_TAB, A2_TAB, A3_TAB, A4_TAB = "Chains (A1)", "Networks (A2)", "Pays holders (A3)", "Burns tokens (A4)"
COMPARISON, BUSINESS, CHARTS = "Compare", "Business", "Charts"
NOTES = "Project notes"                    # P3-6. R45: kept whole, the last visible tab (the Project page quotes it)
HOME, LEADERBOARDS, PROJECT = "Home", "Leaderboards", "Project"     # R45: reader_home / reader_boards / reader_project
# the audit file's own sheet for each archetype tab (the audit file is not renamed)
AUDIT_A1, AUDIT_A2, AUDIT_A3, AUDIT_A4 = "A1 Infrastructure", "A2 Coordination", "A3 Revenue Buyback", "A4 Permanent Burn"
AUDIT_TAB = {A1_TAB: AUDIT_A1, A2_TAB: AUDIT_A2, A3_TAB: AUDIT_A3, A4_TAB: AUDIT_A4}
OLD_TAB_NAMES = {"Summary": SUMMARY, AUDIT_A1: A1_TAB, AUDIT_A2: A2_TAB, AUDIT_A3: A3_TAB, AUDIT_A4: A4_TAB,
                 "Comparison": COMPARISON, "Business": BUSINESS, "Project notes": NOTES, "Charts": CHARTS,
                 "About": ABOUT, "Definitions": DEFS}


def q(tab: str) -> str:
    """A sheet name as a formula writes it (quoted when it holds a space or a bracket)."""
    return f"'{tab}'" if re.search(r"[^A-Za-z0-9_]", tab) else tab


CP_TAB = "CP Comparability"
AUDIT_NAME = "token_metrics_audit.xlsx"
READER_NAME = "token_metrics.xlsx"
STAGE = 2
MAX_HEADER = 35

FMT_USD = '[>=1000000000]$#,##0.0,,,"bn";[>=1000000]$#,##0.0,,"m";$#,##0'
FMT_PRICE = "$#,##0.00##"
FMT_PCT = "0.0%"
FMT_X = '0.0"x"'
FMT_TOK = "#,##0"
FMT_RANK = "0"
TEXT_FMT = "@"

# THE CODES (P1-2): the cell's text, its colour; the reason goes in the comment
CODES = {"n/a": "808080", "blocked": "C00000", "not wired": "C65911", "by design": "44546A", "parked": "7F7F7F",
         "unranked": "595959", "secondary": "2F5597", "no new supply": "375623", "no emissions": "375623",
         "not yet split": "806000",                 # PR1.S13: a project's three revenue lines before its own round
         "not published": "808080",                 # R45l (Jake 2026-12-11): the project publishes no such figure
         "lumpy": "7030A0",                         # PR1B.10a: a change whose window is carried by a few days
         "not verified": "7F7F7F",                  # R17: no source can evidence the cell (config.NOT_VERIFIED) — grey
         "history filling": "7F7F7F",               # R20: only old history is missing, the series is read — grey
         "not declared": "808080"}                  # R45b 8b: a documented share config leaves empty — never 0
FILL_NOT_VERIFIED = PatternFill("solid", fgColor="D9D9D9")
NO_NEW_SUPPLY = "no new supply"            # P4-Q5a: A3's key where emissions + unlocks are a measured 0, burn above 0
NO_NEW_SUPPLY_KEY = float("inf")           # ... which ranks it first (_rank_rows sorts the key high to low)
NO_EMISSIONS = "no emissions"              # R44 follow-up (Jake 2026-12-08): A2's key where emissions are a declared 0
                                           # and customer revenue is held — the same rank key, first (rule 2026-11-03)
PERIODS = (("1D", 1), ("7D", 7), ("30D", 30), ("90D", 90), ("6M", 182), ("1Y", 365), ("3Y", 1095), ("custom", None))
DEFAULT_PERIOD = "90D"
DEFAULT_CUSTOM_DAYS = 60
SERIES_YEARS_BACK = 2200                   # days of daily rows on _series: both windows of a 3-year period
# R45: the period picker lives on Compare (a detail page); All projects shows fixed 30- and 90-day changes only
SELECT_CELL, CUSTOM_CELL = f"{q(COMPARISON)}!$B$2", f"{q(COMPARISON)}!$D$2"
DAYS_REF = f"{SERIES_SHEET}!$B$1"          # the selected period in days — every period formula reads this one cell
MOVE_THRESHOLD = 0.10                      # "what changed" lists moves above 10% over the selected period
# R20 (Jake 2026-11-24): the archetype DISPLAY names. The sheet titles (A1_TAB .. A4_TAB) are unchanged — the frozen
# baselines, project_freeze, highlights, the leaderboard and done_check find the tabs by title.
ARCHETYPE_NAMES = {1: "A1 Infrastructure", 2: "A2 Coordination", 3: "A3 Revenue to holders", 4: "A4 Permanent burn"}
ARCHETYPE_KEYS = {
    1: ("Settlement per token, 1-year change",
        "A1 INFRASTRUCTURE — the token is the native asset of a chain (gas, security). KEY: SETTLEMENT VOLUME PER "
        "CIRCULATING TOKEN, 1-YEAR CHANGE = (trailing-365-day settlement volume ÷ circulating "
        "supply, now) ÷ (the same a year earlier) − 1. Settlement volume is Artemis's DEX + NFT + P2P transfers, the "
        "series A1's NRR reads; it needs two years of history. Higher is better."),
    2: ("Network economics: rev ÷ emissions",
        "A2 COORDINATION — the token pays the suppliers of a real-world resource (hardware, compute, data, bandwidth) "
        "and customers pay for the service. KEY: CUSTOMER REVENUE ÷ EMISSIONS $ (x) — NETWORK ECONOMICS, NOT HOLDER "
        "VALUE: customer revenue over the last 90 days ÷ the tokens emitted to suppliers "
        "over the same days, each day's tokens at that day's price (A2's column). Higher is better; 1.0x is the "
        "crossover."),
    3: ("Revenue to holders ÷ new supply (x)",
        "A3 REVENUE TO HOLDERS — a documented programme turning protocol revenue into token demand: market buybacks "
        "however the tokens end up (burned, held or distributed), plus revenue paid directly to stakers, including in "
        "other tokens. KEY: REVENUE SENT TO HOLDERS ($) ÷ VALUE OF NEW SUPPLY ($), the same window (x) — over the last "
        "90 days, each per covered day: revenue-funded buybacks + revenue paid to stakers ÷ the $ value of every new "
        "token reaching the market (the total-dilution outflows a–f, each day's tokens at that day's price — the "
        "series net holder yield subtracts). A treasury- or emissions-funded buyback is not revenue and is not "
        "counted. Staking yield paid from emissions counts as value to stakers AND as emissions, so it nets out; it "
        "does not qualify a project for A3 on its own. A programme labelled 'paused' or 'off' reads 0 with the label. "
        "New supply a measured 0 with revenue to holders above 0 reads 'no new supply' and ranks first. Ties are "
        "broken by net holder yield. Higher is better; 1.0x is the crossover. (The supply rule is separate and "
        "unchanged: only burned tokens are retired from supply.)"),
    4: ("Burn ÷ issuance (x)",
        "A4 PERMANENT BURN — any permanent destruction, built into the protocol or discretionary, scored on what is "
        "actually burned. KEY: BURN ÷ ISSUANCE (x) — tokens burned ÷ tokens issued over the last 90 days, each per "
        "covered day; for a "
        "pre-minted supply, burn ÷ pool release (Uniswap, which mints nothing: burn ÷ its releases into circulating, "
        "P3-2c), so the direction matches — the RECIPROCAL of the audit file's "
        "'Release ÷ burn (x)'. The last 90 days' measured issuance is the rate in force (no A4 project declares a "
        "scheduled rate). Higher is better; 1.0x is the crossover."),
}

# PARKED (P2a A8): shown greyed, outside the ranks, numbers visible; left out of the charts
READER_PARKED: dict = {}   # R37 (Jake 2026-11-30): World Mobile unparked (was parked 2026-09-29)
_AERO_PARK: dict = {}                       # this build's Aerodrome park reason (build_reader resets it with the as-of day)

# STATE OF THE LAST BUILD — read by measuring_guard and the tests
HEADLINE_LOCATIONS: dict = {}               # (audit sheet, project, audit header) -> (reader sheet, cell)
STATS: dict = {}
COLUMN_MAP: list = []


def parked_reason(name: str) -> str:
    """Why a project is parked on the reader, or ''. Aerodrome is parked while config.aerodrome_park_reason gives a
    reason on the as-of day (P2a D2). P2c-3: the reader says it in one plain sentence (config.AERODROME_PARK_PLAIN);
    the full statement, with its figures, is on the audit file (Notes)."""
    if name in READER_PARKED:
        return READER_PARKED[name]
    if name == "Aerodrome":
        if "why" not in _AERO_PARK:
            import config                                      # noqa: PLC0415
            fn = getattr(config, "aerodrome_park_reason", None)
            why = fn(day=_AERO_PARK.get("day")) if fn is not None else ""
            _AERO_PARK["why"] = config.AERODROME_PARK_PLAIN if why else ""
        return _AERO_PARK["why"]
    return ""


# ============================================================================================ reading the audit build
@dataclass
class Src:
    """One audit cell, evaluated: its number (or None), its text, its fill and comment, and where it is."""
    sheet: str
    coord: str
    value: object = None
    num: float | None = None
    text: str = ""
    fill: PatternFill | None = None
    comment: str = ""
    header: str = ""

    @property
    def where(self) -> str:
        return f"audit file, {self.sheet}!{self.coord}"


class Audit:
    """The built workbook (openpyxl, in memory) and its values (xlcalc): cells found by tab, header and project."""

    def __init__(self, wb):
        import xlcalc                                      # noqa: PLC0415
        self.wb, self.X = wb, xlcalc.Workbook(wb)
        self._cols: dict = {}
        self._rows: dict = {}

    def cols(self, sheet: str, header_row: int = 4) -> dict:
        if sheet not in self._cols:
            ws = self.wb[sheet] if sheet in self.wb.sheetnames else None
            out = {}
            if ws is not None:
                for c in range(1, ws.max_column + 1):
                    h = ws.cell(header_row, c).value
                    if isinstance(h, str) and h not in out:
                        out[h] = c
            self._cols[sheet] = out
        return self._cols[sheet]

    def col(self, sheet: str, header: str) -> int | None:
        """The column of `header` on `sheet` — exact, else the one header starting with it."""
        cols = self.cols(sheet)
        if header in cols:
            return cols[header]
        hits = [c for h, c in cols.items() if h.startswith(header)]
        return hits[0] if len(hits) == 1 else None

    def header(self, sheet: str, col: int) -> str:
        return str(self.wb[sheet].cell(4, col).value or "")

    def row(self, sheet: str, project: str) -> int | None:
        return self.rows(sheet).get(project)

    def rows(self, sheet: str) -> dict:
        if sheet not in self._rows:
            ws = self.wb[sheet] if sheet in self.wb.sheetnames else None
            out = {}
            if ws is not None:
                for r in range(5, ws.max_row + 1):
                    v = ws.cell(r, 1).value
                    if v == "Project":                     # a second table below the first (A1, A2): the first wins
                        break
                    if isinstance(v, str) and v and ws.cell(r, 2).value and v not in out:
                        out[v] = r
            self._rows[sheet] = out
        return self._rows[sheet]

    def at(self, sheet: str, row: int, col: int) -> Src:
        import sanity                                      # noqa: PLC0415
        ws = self.wb[sheet]
        c = ws.cell(row, col)
        try:
            v = self.X.value(sheet, row, col)
        except Exception as e:  # noqa: BLE001 — an unevaluable cell is no number, said in its reason
            v = f"#ERROR {type(e).__name__}"
        n = sanity.stated_number(v)
        fill = c.fill if c.fill is not None and c.fill.fill_type == "solid" else None
        return Src(sheet, c.coordinate, v, None if n is None else float(n),
                   "" if v is None else str(v), fill, c.comment.text if c.comment else "", self.header(sheet, col))

    def cell(self, sheet: str, header: str, project: str) -> Src | None:
        r, c = self.row(sheet, project), self.col(sheet, header)
        if r is None or c is None:
            return None
        return self.at(sheet, r, c)

    def data_row(self, key: str) -> int | None:
        if "Data" not in self._rows:
            ws = self.wb["Data"]
            self._rows["Data"] = {ws.cell(r, 1).value: r for r in range(2, ws.max_row + 1)}
            self._cols["Data"] = {ws.cell(1, c).value: c for c in range(1, ws.max_column + 1)}
        return self._rows["Data"].get(key)

    def data_field(self, key: str, header: str):
        """A field of the Data tab's row for `project|metric`."""
        r = self.data_row(key)
        c = self._cols["Data"].get(header)
        if r is None or c is None:
            return None
        return self.X.value("Data", r, c)


# ============================================================================================ codes and plain words
def code_of(text: str) -> str:
    """One of the codes for a cell that holds no number (P1-2)."""
    t = str(text or "").strip().lower()
    if t == NO_NEW_SUPPLY:
        return NO_NEW_SUPPLY
    if t == NO_EMISSIONS:
        return NO_EMISSIONS
    if t.startswith("not yet split"):
        return "not yet split"
    if t.startswith("not declared"):                   # R45b 8b (Jake 2026-12-10): an undeclared share, never 0
        return "not declared"
    if t.startswith("not published"):                  # R45l (Jake 2026-12-11): a known gap, not a build fault
        return "not published"
    if t.startswith("blocked") or "blocked —" in t or "cannot form" in t:
        return "blocked"
    if "not wired" in t or "unwired" in t or "route not filled" in t or "route pending" in t:
        return "not wired"
    if ("none available" in t or "by design" in t or "suppressed" in t or "closed" in t or "structural" in t
            or "not applicable" in t or "programme halted" in t):
        return "by design"
    return "n/a"


_ROUND_TAG = re.compile(r"\s*\((?:[^()]*?\b(?:Round [A-Z]\d*\w*|[GDP]\d{1,2}(?:[- ]?\d+[a-z]?)*|config\.?\s?\w*|"
                        r"decision \d+ on \w+)\b[^()]*)\)")


def audit_notes(text) -> str:
    """An audit Notes / flags cell for the reader: the park statement line the audit file carries (P2c-3,
    build_workbook._with_park_note) is dropped — the reader gives its own one-sentence park reason."""
    lines = [x for x in str(text or "").split("\n") if not x.startswith("PARKED — migration:")]
    return plain("\n".join(lines))


def plain(text: str) -> str:
    """Internal codes out of reader text (P1-2): the round / config parentheticals go, Q0 reads "last 90 days"."""
    s = _ROUND_TAG.sub("", str(text or ""))
    s = re.sub(r"\bconfig\.(\w+)", r"\1", s)
    s = re.sub(r"\bQ0\b", "last 90 days", s)
    s = re.sub(r"\bQ-1\b", "the 90 days before", s)
    return re.sub(r"[ \t]{2,}", " ", s).strip()


def _code_reason(src: Src | None, why: str = "") -> str:
    if src is None:
        return why or "no audit cell for this project"
    parts = [why] if why else []
    if src.text:
        parts.append(plain(src.text))
    if src.comment and plain(src.comment) not in parts:
        parts.append(plain(src.comment))
    parts.append(f"Working: {src.where}.")
    return "\n\n".join(p for p in parts if p)[:2400]


def reader_format(audit_fmt: str | None) -> str:
    f = str(audit_fmt or "")
    if "%" in f:
        return FMT_PCT
    if '"x"' in f or f.endswith("x"):
        return FMT_X
    if "$" in f:
        return FMT_USD
    return FMT_TOK


def _zero_format(fmt: str, label: str) -> str:
    """A number format whose ZERO section shows the status beside the 0 (P2a A4: the 0 stays a 0, rule 3)."""
    lab = label.replace('"', "'")
    # R20 (Jake's item 7, Fluid's A3 row): the zero section was TEXT ONLY ('"0.0x — halted since 2026-05-11"'), which
    # a spreadsheet draws as #### in a narrow column or not at all — the key column then read empty and the row read
    # shifted (the rank, 4, the first figure seen). The zero keeps its digit placeholder; the status is a suffix.
    zero = {FMT_PCT: f'0.0%" — {lab}"', FMT_X: f'0.0"x — {lab}"', FMT_USD: f'$0" — {lab}"'}.get(fmt, f'0" — {lab}"')
    pos_neg = {FMT_PCT: "0.0%;-0.0%", FMT_X: '0.0"x";-0.0"x"', FMT_USD: "$#,##0;-$#,##0"}.get(fmt, "#,##0;-#,##0")
    return f"{pos_neg};{zero}"


# ============================================================================================ status-driven zeros
def status_note(p: dict, family: str) -> str:
    """The status that makes a 0 in this family of columns (P2a A4) — '' when none. Families: buyback (retired,
    holder value, payout, the A3 key), staking (staking yield, lock rate)."""
    if family == "buyback":
        bp = p.get("buyback_programme") or {}
        st = str(bp.get("status") or "").upper()
        if st in ("HALTED", "ENDED", "PAUSED"):
            when = bp.get("halted_on") or bp.get("ended_on") or bp.get("paused_on")
            return f"{st.lower()} since {when}" if when else st.lower()
    if family == "staking":
        ss = p.get("staking_sunset") or {}
        if ss.get("ended"):
            return f"ended since {ss['ended']}" + (f" ({ss['source']})" if ss.get("source") else "")
    return ""


def is_premint(p: dict, src: Src | None = None) -> bool:
    """A pre-minted supply (P2a A5): no new tokens are minted; releases from the pre-minted pools are dilution."""
    em = p.get("emissions_model") or {}
    if isinstance(em, dict) and em.get("model") == "distributed_from_premint":
        return True
    t = f"{src.text if src else ''} {src.comment if src else ''}".lower()
    return "fixed supply" in t or "pre-mint" in t or "premint" in t or "minted at genesis" in t


# ============================================================================================ the hidden data sheet
class Data:
    """`_data`: one row per project, one column per field; every number the reader shows is here."""

    def __init__(self, ws):
        self.ws = ws
        self.rows: dict = {}
        self.cols: dict = {}
        ws.cell(1, 1, "project")

    def _row(self, project: str) -> int:
        if project not in self.rows:
            self.rows[project] = len(self.rows) + 2
            self.ws.cell(self.rows[project], 1, project)
        return self.rows[project]

    def _col(self, field_id: str, label: str | None = None) -> int:
        if field_id not in self.cols:
            self.cols[field_id] = len(self.cols) + 2
            self.ws.cell(1, self.cols[field_id], label or field_id)
        return self.cols[field_id]

    def put(self, project: str, field_id: str, value) -> str:
        r, c = self._row(project), self._col(field_id)
        self.ws.cell(r, c, value)
        return f"{DATA_SHEET}!${get_column_letter(c)}${r}"

    def ref(self, project: str, field_id: str) -> str | None:
        if project not in self.rows or field_id not in self.cols:
            return None
        return f"{DATA_SHEET}!${get_column_letter(self.cols[field_id])}${self.rows[project]}"

    def value(self, project: str, field_id: str):
        if project not in self.rows or field_id not in self.cols:
            return None
        return self.ws.cell(self.rows[project], self.cols[field_id]).value


# ============================================================================================ the hidden series sheet
def excel_serial(d) -> int:
    return int((pd.Timestamp(d).normalize() - pd.Timestamp("1899-12-30")).days)


class SeriesSheet:
    """`_series`: column A the dates (Excel serials, one row per day to the as-of date), one column per daily series.
    Row 1 holds the selected period in days (B1, from the Summary selector); row 2 each series' key; row 3 its last
    complete day; row 4 its first day. Every period formula reads B1, so one cell drives every growth column."""
    FIRST = 6

    def __init__(self, ws, asof: pd.Timestamp):
        self.ws, self.asof = ws, pd.Timestamp(asof).normalize()
        self.start = self.asof - pd.Timedelta(days=SERIES_YEARS_BACK)
        self.last = self.FIRST + SERIES_YEARS_BACK
        self.cols: dict = {}
        self.meta: dict = {}
        self.subs: dict = {}                # column -> [(excluded day serial, the kept day read instead)] (P3-A2)
        ws.cell(1, 1, "days in the selected period")
        ws.cell(1, 2, _days_formula())
        ws.cell(2, 1, "series")
        ws.cell(3, 1, "last day held")
        ws.cell(4, 1, "first day held")
        ws.cell(self.FIRST - 1, 1, "date")
        for i in range(SERIES_YEARS_BACK + 1):
            ws.cell(self.FIRST + i, 1, excel_serial(self.start + pd.Timedelta(days=i)))

    @property
    def dates(self) -> str:
        return f"{SERIES_SHEET}!$A${self.FIRST}:$A${self.last}"

    def add(self, key: str, s: pd.Series, complete_only: bool = False, excluded=()) -> str | None:
        """The series' column letter (written once per key), or None when nothing is held in the window. `excluded`
        (P3-A2, stocks): the [(day, value, ...)] one-day prints the build left out of `s` — not written; a period end
        point on one reads the nearest kept day before it (end_point_subs)."""
        if key in self.cols:
            return self.cols[key]
        s = s[(s.index >= self.start) & (s.index <= self.asof)]
        if complete_only:
            s = s[s.index < self.asof]
        if s.empty:
            return None
        c = len(self.cols) + 2
        L = get_column_letter(c)
        self.cols[key] = L
        ws = self.ws
        ws.cell(2, c, key)
        ws.cell(3, c, excel_serial(s.index.max()))
        ws.cell(4, c, excel_serial(s.index.min()))
        for d, v in s.items():
            ws.cell(self.FIRST + (pd.Timestamp(d).normalize() - self.start).days, c, float(v))
        full = pd.date_range(s.index.min(), s.index.max())
        ex = [(pd.Timestamp(d).normalize(), float(v)) for d, v, *_ in excluded
              if s.index.min() <= pd.Timestamp(d).normalize() <= s.index.max()]
        self.subs[L] = end_point_subs(s, [d for d, _v in ex])
        self.meta[key] = {"first": s.index.min(), "last": s.index.max(), "n": len(s),
                          "holes": len(full) - len(s.index.normalize().unique()) - len(ex), "excluded": ex}
        return L

    def vals(self, L: str) -> str:
        return f"{SERIES_SHEET}!${L}${self.FIRST}:${L}${self.last}"

    def end(self, L: str) -> str:
        return f"{SERIES_SHEET}!${L}$3"

    def flow_growth(self, L: str) -> str:
        """(sum over the last N days to the last day held) ÷ (sum over the N days before) − 1, every day of both windows
        held, else n/a (P1-5) — N from the selector."""
        D, V, E, N = self.dates, self.vals(L), self.end(L), DAYS_REF
        held = f'COUNTIFS({D},">"&({E}-2*{N}),{D},"<="&{E},{V},"<>")'
        cur = f'SUMIFS({V},{D},">"&({E}-{N}),{D},"<="&{E})'
        prev = f'SUMIFS({V},{D},">"&({E}-2*{N}),{D},"<="&({E}-{N}))'
        return f'IF({held}<2*{N},"n/a",IF({prev}=0,"n/a",{cur}/{prev}-1))'

    def stock_change(self, L: str) -> str:
        """value on the last day held ÷ value N days earlier − 1 (both days held), else n/a. P3-A2: where N days earlier
        is a one-day print the build excluded, the nearest kept day before it is the end point (self.subs)."""
        D, V, E, N = self.dates, self.vals(L), self.end(L), DAYS_REF
        now = f"INDEX({V},MATCH({E},{D},0))"
        day = f"{E}-{N}"
        for x, k in reversed(self.subs.get(L) or ()):
            day = f"IF({E}-{N}={x},{k},{day})"
        then = f"INDEX({V},MATCH({day},{D},0))"
        return f'IFERROR(IF(AND(ISNUMBER({now}),ISNUMBER({then})),IF({then}=0,"n/a",{now}/{then}-1),"n/a"),"n/a")'

    def describe(self, key: str) -> str:
        m = self.meta.get(key)
        if not m:
            return "no daily series held"
        holes = f", {m['holes']:,} day(s) with no row" if m["holes"] else ""
        ex = f", {len(m['excluded']):,} one-day print(s) excluded" if m.get("excluded") else ""
        return f"held {m['first'].date()}..{m['last'].date()} ({m['n']:,} days{holes}{ex})"


def end_point_subs(s: pd.Series, excluded) -> list[tuple[int, int]]:
    """[(serial of an excluded day, serial of the nearest kept day before it)] (P3-A2): a period's end point on a one-day
    print the build excluded reads the nearest kept day on or before it — the audit's at-or-before rule for a stock's
    value at a date (build_workbook._at_or_before). None before it: no substitute (the change reads n/a)."""
    out = []
    for d in sorted(excluded):
        before = s[s.index < d]
        if len(before):
            out.append((excel_serial(d), excel_serial(before.index.max())))
    return out


def _days_formula() -> str:
    """The selected period in days: the list's days, or the custom number of days (whole, at least 1)."""
    expr = f"IF(AND(ISNUMBER({CUSTOM_CELL}),{CUSTOM_CELL}>=1),ROUND({CUSTOM_CELL},0),{DEFAULT_CUSTOM_DAYS})"
    for lab, d in reversed(PERIODS):
        if d is None:
            continue
        expr = f'IF({SELECT_CELL}="{lab}",{d},{expr})'
    return "=" + expr


# ============================================================================================ period figures (Python)
def _series(groups: dict, project: str, metric: str) -> pd.Series:
    g = groups.get((project, metric)) if groups else None
    if g is None or getattr(g, "empty", True):
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    s = g.assign(date=pd.to_datetime(g["date"]).dt.normalize()).groupby("date")["value"].last().sort_index()
    return pd.to_numeric(s, errors="coerce").dropna()


def revenue_growth(s: pd.Series, days: int, asof: pd.Timestamp) -> tuple[float | None, str]:
    """(revenue over the P days to the series' last complete day ÷ revenue over the P days before − 1, why not) —
    every day of both windows held (P1-5). The reader computes the same in the workbook (SeriesSheet.flow_growth)."""
    s = s[s.index < asof.normalize()]
    if s.empty:
        return None, "no revenue series"
    end = s.index.max()
    w1 = pd.date_range(end - pd.Timedelta(days=days - 1), end)
    w0 = pd.date_range(w1[0] - pd.Timedelta(days=days), w1[0] - pd.Timedelta(days=1))
    missing = [d for d in w0.append(w1) if d not in s.index]
    if missing:
        return None, (f"needs every day {w0[0].date()}..{end.date()} ({2 * days:,} days); the series is held from "
                      f"{s.index.min().date()}" + (f", {len(missing):,} day(s) missing" if s.index.min() <= w0[0]
                                                    else ""))
    a, b = float(s.loc[w1].sum()), float(s.loc[w0].sum())
    if b == 0:
        return None, f"the earlier {days} days' revenue is 0 — no growth rate"
    return a / b - 1, f"{w1[0].date()}..{end.date()} against {w0[0].date()}..{w0[-1].date()}"


def price_change(s: pd.Series, days: int, asof: pd.Timestamp, excluded=()) -> tuple[float | None, str]:
    """(value on the last day held ÷ value `days` earlier − 1, why not) — SeriesSheet.stock_change in Python. `excluded`
    (P3-A2): the one-day prints the build left out of `s`; an end point on one reads the nearest kept day before it."""
    s = s[s.index <= asof.normalize()]
    if s.empty:
        return None, "no price series"
    end = s.index.max()
    then = end - pd.Timedelta(days=days)
    if then not in s.index and then in {pd.Timestamp(d).normalize() for d, *_ in excluded}:
        before = s[s.index < then]
        then = before.index.max() if len(before) else then
    if then not in s.index:
        return None, f"no price on {then.date()}; the series is held from {s.index.min().date()}"
    p0 = float(s.loc[then])
    if p0 == 0:
        return None, f"price 0 on {then.date()}"
    return float(s.loc[end]) / p0 - 1, f"{then.date()} to {end.date()}"


# ============================================================================================ R20: history filling
_HF_MARK = re.compile(r"\[history filling: window (\d+)d, series read to (\d{4}-\d{2}-\d{2}), forms on "
                      r"(\d{4}-\d{2}-\d{2})\]")
_BUILD_ASOF: dict = {}                      # this build's as-of day (build_reader sets it; put_code reads it)


def history_marker(window_days: int, read_to, forms_on) -> str:
    """The marker a reason carries when its cell is empty ONLY because old history is still filling: the window the
    figure needs, the last day its series holds, the day it first forms. Written by whoever knows the three; judged by
    history_filling (the reader's cell, done_check) — never guessed from prose."""
    return (f"[history filling: window {int(window_days)}d, series read to {pd.Timestamp(read_to).date()}, forms on "
            f"{pd.Timestamp(forms_on).date()}]")


def history_filling(reason, asof):
    """The day a 'history filling' cell forms, or None. R20 (design docs/r19_history_filling.md, by reason) — ALL of:
    the reason carries a history marker; its window is 12 months or more (config.HISTORY_FILLING min_window_days — a
    shorter window keeps today's behaviour); its series is still being read (its last day within live_days of the
    as-of — a stopped series never hides behind the label); the day it forms is on or after the as-of."""
    import config                                          # noqa: PLC0415
    spec = config.HISTORY_FILLING
    if asof is None:
        return None
    day = pd.Timestamp(asof).normalize()
    best = None
    for w, read_to, forms in _HF_MARK.findall(str(reason or "")):
        if int(w) < int(spec["min_window_days"]):
            continue
        if (day - pd.Timestamp(read_to)).days > int(spec["live_days"]):
            continue
        f_on = pd.Timestamp(forms)
        if f_on < day:
            continue
        best = f_on if best is None or f_on > best else best
    return best.date() if best is not None else None


def history_filling_text(reason, asof) -> str:
    d = history_filling(reason, asof)
    return f"history filling - forms on {d}" if d else ""


FILL_HISTORY = PatternFill("solid", fgColor="EDEDED")


def settlement_six_on_six(groups: dict, project: str, days: int | None = None) -> tuple[float | None, str]:
    """R20 — THE INTERIM A1 FIGURE (docs/r19_bigquery_plan.md D1 (c)): settlement volume per circulating token over the
    last `days` days (config.A1_INTERIM_KEY, 182) against the `days` before, as a change: (Σ later ÷ circulating at its
    end) ÷ (Σ earlier ÷ circulating at its end) − 1 — the ratio of the two annualised levels (× 365 ÷ days cancels);
    the change itself is NOT compounded to a year. Formed only when BOTH halves hold every day (2 × days rows without
    a hole, ending on the series' last day); else (None, why). Never ranked."""
    import config                                          # noqa: PLC0415
    n = int(days or config.A1_INTERIM_KEY["days"])
    d = _series(groups, project, (getattr(config, "ARTEMIS_SETTLEMENT", {}) or {}).get("metric",
                                                                                       "settlement_volume_usd"))
    c = _series(groups, project, "circulating_supply_used")
    if d.empty:
        return None, "no daily settlement volume series"
    if c.empty:
        return None, "no circulating supply series"
    end = d.index.max()
    mid, start = end - pd.Timedelta(days=n), end - pd.Timedelta(days=2 * n)
    later, earlier = d[(d.index > mid) & (d.index <= end)], d[(d.index > start) & (d.index <= mid)]
    if len(later) < n or len(earlier) < n:
        return None, (f"both halves must hold every day: the later {n} days ({(mid + pd.Timedelta(days=1)).date()}.."
                      f"{end.date()}) hold {len(later)}, the earlier {n} ({(start + pd.Timedelta(days=1)).date()}.."
                      f"{mid.date()}) hold {len(earlier)}; the series is held from {d.index.min().date()}")
    cn, ct = c.asof(end), c.asof(mid)
    if pd.isna(cn) or pd.isna(ct) or cn <= 0 or ct <= 0:
        return None, f"no circulating supply on {mid.date()} or {end.date()}"
    a, b = float(later.sum()) / float(cn), float(earlier.sum()) / float(ct)
    if b == 0:
        return None, f"settlement volume 0 over {(start + pd.Timedelta(days=1)).date()}..{mid.date()}"
    return a / b - 1, (f"{(mid + pd.Timedelta(days=1)).date()}..{end.date()} against "
                       f"{(start + pd.Timedelta(days=1)).date()}..{mid.date()}: ${a * 365 / n:,.2f} against "
                       f"${b * 365 / n:,.2f} per token, annualised (levels × 365 ÷ {n})")


def interim_key(groups: dict, project: str) -> tuple[float | None, str]:
    """(the 6-on-6 figure, how) for a chain in config.A1_INTERIM_KEY WHILE its 1-year key cannot form; (None, why)
    otherwise — dropped per chain on the day the 1-year rule forms."""
    import config                                          # noqa: PLC0415
    if project not in config.A1_INTERIM_KEY["projects"]:
        return None, "not shown for this chain (the interim column is for " + ", ".join(
            config.A1_INTERIM_KEY["projects"]) + ")"
    if settlement_key(groups, project)[0] is not None:
        return None, "dropped: the 1-year rule has formed for this chain"
    return settlement_six_on_six(groups, project)


def status_label_cells(sh, row: int, key_col, rank_col, name: str, arch: int) -> str:
    """R20 (config.ARCHETYPE_STATUS): a programme labelled 'paused' / 'off' shows the label beside the key and the
    rank — '0.0x — paused', '4 — paused'. The cells stay NUMBERS (the label is a number-format suffix after the
    digits). Returns the label ('' when none)."""
    import config                                          # noqa: PLC0415
    lab = config.archetype_status(name, arch)
    if not lab:
        return ""
    for col, fmt in ((key_col, key_format(arch)), (rank_col, FMT_RANK)):
        c = sh.ws.cell(row, _idx(sh, col))
        if isinstance(c.value, str) and c.value.startswith("="):
            # one literal after the digits (never two quoted literals side by side)
            c.number_format = {FMT_X: f'0.0"x — {lab}"', FMT_PCT: f'0.0%" — {lab}"'}.get(fmt, f'0" — {lab}"')
        elif col is rank_col and c.value == "unranked":
            # R21 (decision 5): the label and "unranked" — never ranked on a key of 0
            c.comment = _comment(f"Unranked — {lab}: {config.ARCHETYPE_STATUS_WHY.get((name, arch), lab)}. A paused or "
                                 "off programme is shown with its label and not ranked (Jake 2026-11-25, decision 5); "
                                 "its key shows 0 only where the data says 0.")
        elif col is key_col and isinstance(c.value, str) and c.value in ("n/a", "blocked"):
            c.comment = _comment(f"{lab} — " + (c.comment.text if c.comment else ""))
    return lab


SETTLEMENT_LIVE_DAYS = 7     # R17: a settlement series whose last day is within this of circulating's is still read


def forms_on_when_read(project: str, forms, read_to, ref_last):
    """R41 (config.HISTORY_FILLING["read_lag_projects"], keyed by project; NEAR): the day a still-filling figure forms,
    when its data day is already due but not yet read. `forms` is the DATA day the window first completes on (r0 + 364
    or + 729); `read_to` the series' last day; `ref_last` the reference series' last day (price / circulating). Where
    forms is after read_to (not formed) and on or before ref_last (the calendar has reached it, the series has not), it
    forms on the run that reads that day: forms + the series' current reading lag (ref_last - read_to). Otherwise, and
    for every other project, `forms` unchanged. Without it, NEAR's backfilled leg (r0 2025-12-02) made the date
    2026-12-01 - a day before the 2026-12-02 as-of while the series was read to 2026-11-30 - and the cell read MISSING."""
    import config                                          # noqa: PLC0415
    if project not in ((getattr(config, "HISTORY_FILLING", {}) or {}).get("read_lag_projects") or ()):
        return forms
    f, r, ref = pd.Timestamp(forms), pd.Timestamp(read_to), pd.Timestamp(ref_last)
    lag = int((ref - r).days)
    if lag <= 0 or f <= r or f > ref:
        return forms
    return f + pd.Timedelta(days=lag)


def _settlement_forms_on(groups: dict, project: str, circ: pd.Series) -> str:
    """R17: for a project with NO 365-day settlement sum yet — the dates on which it and its 1-year change first form,
    from the daily settlement series as stored: held without a hole from day r0 to its last day, the 365-day sum first
    holds all 365 days on r0 + 364 and its 1-year change on r0 + 729. '' when there is no daily series, when it has
    stopped (its last day more than SETTLEMENT_LIVE_DAYS before circulating's — nothing forms from a series that is
    no longer read), or when there is no circulating series to judge that by: no date is ever guessed."""
    import config                                                  # noqa: PLC0415
    d = _series(groups, project, (getattr(config, "ARTEMIS_SETTLEMENT", {}) or {}).get("metric",
                                                                                       "settlement_volume_usd"))
    if d.empty or circ.empty or (circ.index.max() - d.index.max()).days > SETTLEMENT_LIVE_DAYS:
        return ""
    days = d.index.sort_values()
    r0 = days[-1]
    for prev in reversed(days[:-1]):
        if (r0 - prev).days != 1:
            break
        r0 = prev
    s_on = forms_on_when_read(project, r0 + pd.Timedelta(days=364), d.index.max(), circ.index.max())     # R41
    k_on = forms_on_when_read(project, r0 + pd.Timedelta(days=729), d.index.max(), circ.index.max())
    return (f": the daily settlement series is held without a hole from {r0.date()}, so the 365-day sum first forms "
            f"on {pd.Timestamp(s_on).date()} and its 1-year change (two years of history) on "
            f"{pd.Timestamp(k_on).date()} — earlier only if the days before {r0.date()} are backfilled "
            + history_marker(730, d.index.max(), k_on))


def settlement_key(groups: dict, project: str, back_days: int = 0) -> tuple[float | None, str]:
    """A1's key (P1-6): (S365 ÷ circulating, now) ÷ (the same a year earlier) − 1. back_days > 0 (P2e-2, the key's
    trajectory): the same 1-year change measured `back_days` before the series' last date — the one formula, its end
    moved back; a day the series does not hold reads n/a with the reason."""
    s = _series(groups, project, "settlement_volume_365d_usd")
    c = _series(groups, project, "circulating_supply_used")
    if s.empty:
        return None, "no trailing-365-day settlement volume series" + _settlement_forms_on(groups, project, c)
    if c.empty:
        return None, "no circulating supply series"
    # R36 (Solana, Jake 2026-11-30): A LEG THAT STOPPED AT ITS SOURCE IS A LABELLED GAP — where the project declares one
    # (config settlement_gap) and the settlement series has stopped (its last day more than SETTLEMENT_LIVE_DAYS before
    # circulating's), the key as of now is that gap: never a figure carried forward from the series' last day
    import config                                          # noqa: PLC0415
    gap = (config.PROJECT_BY_NAME.get(project) or {}).get("settlement_gap")
    if back_days == 0 and gap and (c.index.max() - s.index.max()).days > SETTLEMENT_LIVE_DAYS:
        v, why = settlement_key(groups, project, back_days=-1)
        last = (f"its last measurable value {v:+.1%} ({why}) is not carried forward" if v is not None
                else f"at that day: {why}")
        return None, f"{gap} — the settlement series stops {s.index.max().date()}; {last}"
    back_days = max(back_days, 0)
    end = s.index.max() - pd.Timedelta(days=back_days)
    if end not in s.index:
        return None, (f"no trailing-365-day settlement volume on {end.date()} (the quarter's end); held from "
                      f"{s.index.min().date()}")
    then = end - pd.Timedelta(days=365)
    if then not in s.index:
        # R17: WHEN IT FORMS, SAID AS A DATE — the 365-day sum is held from its first day, so its 1-year change first
        # exists 365 days after that day; said only for the key as of now (back_days 0) and only while the sum is
        # still being read (its last day within SETTLEMENT_LIVE_DAYS of the circulating series' last day): a series
        # that has stopped has no date on which it forms
        forms = ""
        if back_days == 0 and (c.index.max() - s.index.max()).days <= SETTLEMENT_LIVE_DAYS:
            forms = (f" — its 1-year change first forms on {(s.index.min() + pd.Timedelta(days=365)).date()} as the "
                     f"daily series runs on (earlier only if the days before are backfilled) "
                     + history_marker(730, s.index.max(), s.index.min() + pd.Timedelta(days=365)))
        return None, (f"needs the trailing-365-day settlement volume on {then.date()} (two years of history); held "
                      f"from {s.index.min().date()}{forms}")
    cn, ct = c.asof(end), c.asof(then)
    if pd.isna(cn) or pd.isna(ct) or ct <= 0 or cn <= 0:
        return None, f"no circulating supply on {then.date()} or {end.date()}"
    b = float(s.loc[then]) / ct
    if b == 0:
        return None, f"settlement volume 0 on {then.date()}"
    return (float(s.loc[end]) / cn) / b - 1, f"{then.date()} to {end.date()}"


A1_KEY_METRICS = ("settlement_volume_365d_usd", "circulating_supply_used")


def settlement_key_trajectory(groups: dict, project: str, asof, period_days: int = 90, n: int = 4) -> dict:
    """A1's key over the last n quarters (P2e-2), shaped as a Trajectory row for _quarter_change: quarter k is
    settlement_key with its end moved k × period_days back from the series' last date — the key's own function, so
    the latest quarter IS the key cell. "why" holds each quarter's reason; a change of measuring point of either
    series inside the span the compared values read (a year before the earlier quarter's end, to now) is the row's
    series break; a quarter reading a MODELLED stored point is MODELLED."""
    import config                                          # noqa: PLC0415
    import trajectory                                      # noqa: PLC0415
    qs = [settlement_key(groups, project, back_days=k * period_days) for k in range(n)]
    span = 365 + 2 * period_days
    since = pd.Timestamp(asof) - pd.Timedelta(days=span)
    found = trajectory.basis_breaks(project, A1_KEY_METRICS, groups, since)
    brk = "; ".join(f"SERIES BREAK {d.date()} — {m}: {str(a)[:60]} -> {str(b)[:60]}" for d, m, a, b in found)
    s = _series(groups, project, A1_KEY_METRICS[0])
    modelled = []
    if not s.empty:
        for k in range(n):
            end = s.index.max() - pd.Timedelta(days=k * period_days)
            for day in (end, end - pd.Timedelta(days=365)):
                for m in A1_KEY_METRICS:
                    g = groups.get((project, m)) if groups else None
                    if g is None or g.empty or "source" not in g:
                        continue
                    d = pd.to_datetime(g["date"]).dt.normalize()
                    # the stored point the formula reads: settlement on that day, circulating as of it
                    at = d[d <= day].max() if m == "circulating_supply_used" else day
                    rows = g[d == at]
                    if not rows.empty and rows["source"].astype(str).map(config.is_modelled).any():
                        modelled.append(trajectory.LABELS[k])
    return {"vals": [v for v, _w in qs], "why": [w for _v, w in qs], "row": None, "break": brk,
            "modelled": ", ".join(dict.fromkeys(modelled)), "trend": "", "t12m": None, "t12m_prev": None,
            "span_days": span, "where": (f"Working: computed here — the key's own function on the stored "
                                         f"{project}|settlement_volume_365d_usd and {project}|circulating_supply_used "
                                         f"rows, its end moved back a quarter at a time.")}


# ============================================================================================ writing cells
@dataclass
class Col:
    """A reader column: ≤35-character header, full definition, format, block, where its numbers come from."""
    header: str
    definition: str
    fmt: str = FMT_TOK
    block: str = ""
    source: str = ""                        # "<audit sheet>, <header>" or how it is computed
    group: int = 0                          # outline level (collapsed group)
    width: float = 14.0
    letter: str = ""
    audit: tuple | None = None              # (sheet, header) it reproduces, for the column map
    family: str = ""                        # status family for a status-driven 0 (P2a A4)
    is_text: bool = False
    max_len: int = 0                        # R45: a header Jake worded himself may run past MAX_HEADER (0 = the rule)


@dataclass
class Sheet:
    ws: object
    cols: list = field(default_factory=list)
    numbers: int = 0
    texts: int = 0
    codes: int = 0
    value_rows: list = field(default_factory=list)     # project rows (for the blank check)


F_HEAD = Font(name=FONT, size=9, bold=True, color="FFFFFF")
FILL_HEAD = PatternFill("solid", fgColor="1F3864")
F_BODY = Font(name=FONT, size=10)
F_BOLD = Font(name=FONT, size=10, bold=True)
F_TITLE = Font(name=FONT, size=14, bold=True)
F_SUB = Font(name=FONT, size=9, italic=True, color="595959")
F_PARKED = Font(name=FONT, size=10, color="7F7F7F")
FILL_GROUP = PatternFill("solid", fgColor="D9E1F2")
FILL_PARKED = PatternFill("solid", fgColor="EDEDED")
FILL_SELECT = PatternFill("solid", fgColor="FFF2CC")


def _comment(text: str, w: int = 380, h: int = 200) -> Comment:
    c = Comment(text, "token_metrics")
    c.width, c.height = w, h
    return c


def write_headers(sh: Sheet, row: int = 4, block_row: int = 3) -> None:
    ws = sh.ws
    last_block = None
    for i, col in enumerate(sh.cols, start=1):
        assert len(col.header) <= (col.max_len or MAX_HEADER), col.header
        col.letter = get_column_letter(i)
        c = ws.cell(row, i, col.header)
        c.font, c.fill = F_HEAD, FILL_HEAD
        c.alignment = Alignment(wrap_text=True, vertical="top")
        defin = plain(col.definition) + (f"\n\nSource: {col.source}." if col.source else "")
        c.comment = _comment(defin[:2400])
        if col.block and col.block != last_block:
            b = ws.cell(block_row, i, col.block)
            b.font = Font(name=FONT, size=9, bold=True, color="1F3864")
        last_block = col.block
        ws.column_dimensions[col.letter].width = col.width
        if col.group:
            ws.column_dimensions[col.letter].outlineLevel = col.group
            ws.column_dimensions[col.letter].hidden = True
    ws.row_dimensions[row].height = 42
    ws.freeze_panes = ws.cell(row + 1, 3)


def _idx(sh: Sheet, col: Col) -> int:
    return sh.cols.index(col) + 1


_LEAD: dict = {}                            # this build's as-of day for lead sentences (build_reader sets it)
_PERIOD_WORDS = re.compile(r"\b(days?|quarters?|year|annuali[sz]ed|selected period|period chosen|spot|latest|"
                           r"trailing|month|week|as of)\b", re.I)


def lead_sentence(col: Col, project: str) -> str:
    """P2c-7: one plain sentence before a cell's working reference — what the number is (the column's definition, its
    first sentence, which carries the basis), for which project, and its period (said by the definition, else the
    as-of day)."""
    d = plain(col.definition).strip() or col.header
    first = re.split(r"(?<=[.;])\s", d, maxsplit=1)[0].rstrip(".; ")
    if len(first) > 240:
        first = first[:237].rstrip() + "…"
    asof = _LEAD.get("asof")
    period = "" if _PERIOD_WORDS.search(first) or asof is None else f", as of {asof:%Y-%m-%d}"
    return f"{col.header} for {project}: {first}{period}."


def _with_lead(comment: str, col: Col, project: str) -> str:
    """A comment that is only the working reference gets the lead sentence first (P2c-7)."""
    return f"{lead_sentence(col, project)}\n\n{comment.strip()}" if comment.strip().startswith("Working:") \
        else comment


def put_number(sh: Sheet, data: Data, row: int, col: Col, project: str, field_id: str, value: float,
               fill: PatternFill | None = None, comment: str = "", zero_label: str = "") -> str:
    comment = _with_lead(comment, col, project)
    ref = data.put(project, field_id, float(value))
    c = sh.ws.cell(row, _idx(sh, col), f"={ref}")
    c.number_format, c.font = (_zero_format(col.fmt, zero_label) if zero_label and float(value) == 0 else col.fmt), F_BODY
    if fill is not None:
        c.fill = PatternFill("solid", fgColor=fill.fgColor.rgb)
    if comment:
        # R13: a note longer than the comment's room is cut in its middle, never at its end — the number keeps the
        # "Working: <audit cell>" reference that says where it comes from (a long audit note used to push it out)
        tail = comment.rfind("\n\nWorking:")
        if len(comment) > 2400 and 0 < tail and len(comment) - tail < 600:
            comment = comment[:2400 - (len(comment) - tail) - 2].rstrip() + " …" + comment[tail:]
        c.comment = _comment(comment[:2400])
    sh.numbers += 1
    return c.coordinate


def put_formula(sh: Sheet, row: int, col: Col, formula: str, fill: PatternFill | None = None,
                comment: str = "") -> str:
    c = sh.ws.cell(row, _idx(sh, col), formula)
    c.number_format, c.font = col.fmt, F_BODY
    if fill is not None:
        c.fill = PatternFill("solid", fgColor=fill.fgColor.rgb)
    if comment:
        c.comment = _comment(comment[:2400])
    sh.numbers += 1
    return c.coordinate


def _row_project(sh: Sheet, row: int) -> str:
    return str(sh.ws.cell(row, 1).value or "this project")


def put_code(sh: Sheet, row: int, col: Col, code: str, reason: str, fill: PatternFill | None = None) -> str:
    reason = _with_lead(reason or "", col, _row_project(sh, row)) or reason
    # R17 (config.NOT_VERIFIED): a code cell nothing can evidence reads "not verified", grey, with what was searched
    import config                                          # noqa: PLC0415 — as the module's other late imports
    nv = config.not_verified(_row_project(sh, row) or "", col.header) if code not in ("by design", "secondary") else None
    if nv:
        code, fill = config.NOT_VERIFIED_CODE, FILL_NOT_VERIFIED
        reason = (f"NOT VERIFIED — no source can evidence this cell. Searched ({nv['read_on']}): {nv['searched']}. "
                  f"The build's own reason: {reason}")
    hf = history_filling_text(reason, _BUILD_ASOF.get("day")) if code in ("n/a", "blocked") else ""
    c = sh.ws.cell(row, _idx(sh, col), hf or code)
    c.font = Font(name=FONT, size=9, italic=True, color=CODES["history filling" if hf else code])
    c.alignment = Alignment(horizontal="right")
    if hf:
        fill = FILL_HISTORY
    if fill is not None:
        c.fill = PatternFill("solid", fgColor=fill.fgColor.rgb)
    c.comment = _comment(reason or code)
    sh.codes += 1
    return c.coordinate


def put_dash(sh: Sheet, row: int, col: Col, reason: str) -> str:
    """R45 (Jake 2026-12-09): a change or a trend that cannot be worked out from stored series shows a grey dash, the
    reason on hover. Never n/a, never 0, never an estimate."""
    import reader_words                                    # noqa: PLC0415
    c = sh.ws.cell(row, _idx(sh, col), reader_words.DASH)
    c.font = Font(name=FONT, size=9, color=CODES["by design"])
    c.alignment = Alignment(horizontal="center")
    c.comment = _comment(_with_lead(reason or "", col, _row_project(sh, row)) or reason)
    sh.codes += 1
    return c.coordinate


def put_text(sh: Sheet, row: int, col: Col, text: str, comment: str = "", bold: bool = False) -> str:
    comment = _with_lead(comment, col, _row_project(sh, row)) if comment and col.header != "Project" else comment
    c = sh.ws.cell(row, _idx(sh, col), text)
    c.font = F_BOLD if bold else F_BODY
    c.number_format = TEXT_FMT                     # a descriptor, never a value cell (P1-2)
    if comment:
        c.comment = _comment(comment[:2400])
    sh.texts += 1
    return c.coordinate


def blank_reason(p: dict, src: Src | None, col: Col) -> tuple[str, str]:
    """(code, reason) for an audit cell that is EMPTY by construction (P2a A2: no blank cell on the reader)."""
    import config                                          # noqa: PLC0415
    name = p["name"]
    h = (src.header if src else "") or col.header
    if parked_reason(name):
        return "n/a", parked_reason(name)
    if h.startswith("Payout ratio") or col.header.startswith("Payout ratio"):
        if "holder_value_revenue_usd" not in config.metrics_for_project(p) and name in config.BUYBACK_ROUTE_OVERRIDE:
            # P3-1a: a mechanism that exists but is not measured is unknown — never "returns no value" by design
            return "n/a", f"No credited holder value to divide: {config.buyback_route(name)['reason']}"
        if "holder_value_revenue_usd" not in config.metrics_for_project(p):
            return "by design", (f"{name} returns no revenue-funded value to holders — no buyback, revenue-funded burn "
                                 "or distribution is credited — so there is no payout to divide by revenue.")
    if ("TOTAL DILUTION" in h or col.header.startswith("Total dilution")) and "outflows" not in h \
            and not config.has_unlock_leg(name) and config.unlock_leg_pending(name):
        # R38b: the unlock leg exists but is not measured — BLOCKED with its clear-by date, never "no wallet set"
        return "n/a", ("Not formed on this tab: its total dilution is emissions + unlocks, and the unlock leg is not "
                       "measured — unknown, not zero. " + config.unlock_leg_pending(name))
    if ("TOTAL DILUTION" in h or col.header.startswith("Total dilution")) and "outflows" not in h \
            and not config.has_unlock_leg(name):
        # PR1.S9 (Jake 2026-11-05: Sky's A3 / A4 cells said "no outflow has a series" beside 183M of emissions): the
        # A-tab's total dilution is emissions + unlocks, and it is left empty where no unlock leg is measured
        return "n/a", (f"Not formed on this tab: its total dilution is emissions + unlocks, and no non-circulating "
                       f"wallet set is declared for {name}, so the unlock leg is not measured here — unknown, not zero. "
                       "The emissions alone are this tab's emissions column; every outflow together (security "
                       "emissions, incentives, grants, unlocks) is Summary's total dilution.")
    if ("TOTAL DILUTION" in h or col.header.startswith("Total dilution")) and not config.has_unlock_leg(name) \
            and config.unlock_leg_pending(name):
        # R39 (keyed by config.UNLOCK_LEG_PENDING): no outflow series is formed, but the unlock leg exists and is not
        # measured — BLOCKED with its clear-by date (the date first), never "no outflow has a series"
        return "n/a", (config.unlock_leg_pending(name) + f" — so {name}'s total dilution is not formed: its only "
                       "outflow is the unlock leg, which is not measured — unknown, not zero.")
    if "TOTAL DILUTION" in h or col.header.startswith("Total dilution"):
        return "n/a", (f"No outflow (security emissions, incentives, grants or unlocks) has a series for {name}, so "
                       "total dilution is not formed.")
    if h.startswith("Emissions — the rate IN FORCE") and name not in config.CURRENT_EMISSION_RATE \
            and any(m in config.metrics_for_project(p) for m in config.absorption_emission_metrics(name)):
        # PR1.S9: "does not apply" beside measured emissions was false — no SCHEDULED rate is declared, so the rate in
        # force is the measured one
        return "n/a", (f"No scheduled emission rate is declared for {name} (this column shows a declared schedule "
                       "only): the rate in force is the measured one — this tab's emissions over the last 90 days, "
                       "annualised, the rate the A3 key uses.")
    return "by design", (f"'{col.header}' does not apply to {name}: the audit cell is empty by construction (the column "
                         "is formed for other projects on its tab).")


def numerator_label_cell(sh: Sheet, coord: str, project: str, audit_header: str) -> None:
    """P5-1C.C5 (Jake 2026-11-04): a number copied from an audit figure that is, or is built on, a customer revenue
    declared in config.NUMERATOR_LABEL shows what that revenue is beside the number (Morpho: gross borrower interest);
    the audit cell's comment, copied into this one, says why."""
    import config                                          # noqa: PLC0415
    lab = config.numerator_label(project, audit_header)
    if lab:
        c = sh.ws[coord]
        lit = '"' + lab[0].replace('"', "'") + '"'
        c.number_format = ";".join(sec + lit for sec in (c.number_format or "General").split(";"))


# PR1.S8 / PR1.S13 (Jake 2026-11-05): the words an audit number carries about WHAT it is — the net-supply kind (" burn
# only", " issuance − burn", " release − burn") and the revenue line (config.REVENUE_TIER_SUFFIX) — are carried onto the
# reader's copy of the number, never dropped by the reader's own format
_AUDIT_WB: dict = {}
CARRIED_SUFFIXES = (" burn only", " issuance − burn", " release − burn")


def carried_suffix(src: Src | None) -> str:
    """The declared kind / line suffix the audit cell's number format ends with ('' when none)."""
    import config                                          # noqa: PLC0415
    wb = _AUDIT_WB.get("wb")
    if src is None or wb is None or src.sheet not in wb.sheetnames:
        return ""
    fmt = str(wb[src.sheet][src.coord].number_format or "").split(";")[0]
    # R12.1: the as-published flag (which category, its last published day, how long it stays revisable) is built per
    # build — carried whole, by its declared prefix
    ap = fmt.rfind('"' + config.AS_PUBLISHED_FLAG_PREFIX)
    if ap >= 0 and fmt.endswith('"'):
        return fmt[ap + 1:-1]
    for suf in CARRIED_SUFFIXES + tuple(config.REVENUE_TIER_SUFFIX.values()):
        if fmt.endswith('"' + suf.replace('"', "'") + '"'):
            return suf
    return ""


REV30_HEADER = "Revenue change, 30d vs prior 30d"
BURN30_HEADER = "Burn change, 30d vs prior 30d"
_DATA_NOW, _DATA_M1 = "Now (flow: trailing 30d sum · stock: latest)", "Prior 30d (flow: 30d ending -30d · stock: value at -30d)"
_DATA_NOW_DAYS, _DATA_M1_DAYS = "Now: days of the 30 the series covered", "Prior 30d: days covered"


_DATA_LAG = "Q0: days after the last row (read lag; not covered, not annualised over)"


def _thirty_day_change(sh: Sheet, ctx, row: int, col: Col, p: dict, metric: str, label: str,
                       lumpy: bool = False) -> None:
    """PR1.U1: a flow's latest 30 days against the 30 before, from the audit Data row. PR1.S1: each window is a rate over
    the days it covered (numerator and denominator over the same kind of days); the latest window may lack only the read
    lag (the days after the last row, the same for both windows' end), never a hole."""
    A, data, name = ctx.A, ctx.data, p["name"]
    key = f"{name}|{metric}"
    now, m1 = A.data_field(key, _DATA_NOW), A.data_field(key, _DATA_M1)
    dn, dm = A.data_field(key, _DATA_NOW_DAYS), A.data_field(key, _DATA_M1_DAYS)
    lag = A.data_field(key, _DATA_LAG)
    lag = lag if isinstance(lag, (int, float)) else 0
    if (not all(isinstance(x, (int, float)) for x in (now, m1, dn, dm)) or dn <= 0 or dn + lag < 30 or dm < 30
            or not m1):
        put_code(sh, row, col, "n/a", f"No complete pair of 30-day windows for {key}: latest {now!r} over {dn!r} of 30 "
                 f"days ({lag!r} day(s) of read lag allowed), prior {m1!r} over {dm!r} of 30 days (a missing day is "
                 f"never 0).\n\nWorking: audit file, Data {key}.")
        return
    # R45b 8c (Jake 2026-12-10: "apply the lumpy rule inside the 30-day revenue change"): config.LUMPY_SHARE, the same
    # test the other growth columns use (build_workbook._lumpy_of on the Data tab's own 'now' and 'm1' windows). A pair
    # of windows either of which is carried by a few days reads "lumpy", the change it would read in the note.
    bw = getattr(ctx, "bw", None)
    lum = bw._lumpy_of(name, [metric], ("now", "m1")) if lumpy and bw is not None else None
    if lum:
        would = (float(now) / float(dn)) / (float(m1) / float(dm)) - 1
        put_code(sh, row, col, "lumpy", f"{lum[1]}\n\nThe latest 30 days against the prior 30, per covered day, would "
                 f"read {would:+.1%} ({now:,.0f} over {dn:,.0f} days against {m1:,.0f} over {dm:,.0f} days).\n\n"
                 f"Working: audit file, Data {key}.")
        return
    rn, rp = data.put(name, f"{label}30|now", float(now)), data.put(name, f"{label}30|prior", float(m1))
    cn, cp = data.put(name, f"{label}30|now_days", float(dn)), data.put(name, f"{label}30|prior_days", float(dm))
    put_formula(sh, row, col, f"=({rn}/{cn})/({rp}/{cp})-1", None, f"{label.capitalize()} per covered day over the "
                f"latest 30 days ({now:,.0f} over {dn:,.0f} days) ÷ per covered day over the prior 30 ({m1:,.0f} over "
                f"{dm:,.0f} days) − 1 (PR1.S1: the latest window lacks only the {lag:,.0f}-day read lag).\n\nWorking: "
                "audit file, Data {key} ('Now', 'Prior 30d' and their covered days).".replace("{key}", key))


def _tier_suffix(sh: Sheet, coord: str, tl) -> None:
    """PR1.S13: the revenue line's words on a number the reader computes itself (config.revenue_tier_label)."""
    if tl:
        lit = '"' + tl[0].replace('"', "'") + '"'
        sh.ws[coord].number_format = ";".join(sec + lit for sec in (sh.ws[coord].number_format or "General").split(";"))


def put_src(sh: Sheet, data: Data, row: int, col: Col, p: dict, src: Src | None, why: str = "",
            extra: str = "") -> str:
    """An audit cell's number as a formula on `_data` (its fill, its comment), or its code. A BLANK audit cell gets a
    code with the reason (P2a A2). A status-driven 0 shows its status beside the 0 (P2a A4)."""
    name = p["name"]
    if src is not None and src.num is None and not str(src.text or "").strip():
        code, reason = blank_reason(p, src, col)
        return put_code(sh, row, col, code, f"{reason}\n\nWorking: {src.where} (empty).")
    if src is not None and src.num is not None:
        note = plain(src.comment) if src.comment else ""
        zl = status_note(p, col.family) if col.family else ""
        lines = [f"{zl[:1].upper()}{zl[1:]}: the figure is 0 because the programme {zl}."] if zl and src.num == 0 else []
        lines += [x for x in (extra, note) if x]
        coord = put_number(sh, data, row, col, name, f"{src.sheet}|{src.coord}", src.num, src.fill,
                           "\n\n".join(lines + [f"Working: {src.where}."]), zero_label=zl if src.num == 0 else "")
        numerator_label_cell(sh, coord, name, src.header)
        suf = carried_suffix(src)
        if suf and suf not in str(sh.ws[coord].number_format):
            lit = '"' + suf.replace('"', "'") + '"'
            sh.ws[coord].number_format = ";".join(sec + lit for sec in (sh.ws[coord].number_format or "General")
                                                  .split(";"))
        return coord
    if src is None:
        code, reason = blank_reason(p, None, col)
        return put_code(sh, row, col, code, why or reason)
    return put_code(sh, row, col, code_of(src.text), _code_reason(src, why), src.fill)


def icon_arrows(ws, rng: str) -> None:
    """▲ / ► / ▼ for a change: down below −1%, flat within ±1%, up from +1% (P1-2)."""
    iset = IconSet(iconSet="3Arrows", showValue=None, reverse=None,
                   cfvo=[FormatObject(type="num", val=-1e12), FormatObject(type="num", val=-0.01),
                         FormatObject(type="num", val=0.01)])
    ws.conditional_formatting.add(rng, Rule(type="iconSet", iconSet=iset))


def code_style(ws, rng: str) -> None:
    """A period formula that returns n/a is shown as a code (grey, italic) — its reason is the cell's comment."""
    first = rng.split(":")[0].replace("$", "")
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f"ISTEXT({first})"],
                                                   font=Font(italic=True, color=CODES["n/a"])))


def grey_row(sh: Sheet, row: int) -> None:
    for c in range(1, len(sh.cols) + 1):
        cell = sh.ws.cell(row, c)
        cell.fill = FILL_PARKED
        if cell.font is None or not cell.font.color or cell.font.color.rgb in (None, "FF000000"):
            cell.font = Font(name=FONT, size=10, color="7F7F7F", italic=bool(cell.font and cell.font.i))


# ============================================================================================ the build
def _green(fill) -> bool:
    import build_workbook as bw                            # noqa: PLC0415
    return fill is not None and str(fill.fgColor.rgb)[-6:] == str(bw.FILL_GREEN.fgColor.rgb)[-6:]


def _primary(p: dict) -> int:
    a = p.get("archetypes") or []
    return int(a[0]) if a else 0


_TIEBREAK: dict = {}                        # P3-2b: {project: net holder yield} for this build (build_reader fills it)


def _tb_value(tb: dict, name: str):
    t = tb.get(name)
    return float(t) if isinstance(t, (int, float)) and not isinstance(t, bool) and t == t else None


def key_number(src: Src | None) -> float | None:
    """The rank key an audit key cell holds: its number; NO_NEW_SUPPLY_KEY (above every number) for A3's code 'no new
    supply' (P4-Q5a: emissions + unlocks a measured 0, burn above 0 — it ranks first); else None (unranked)."""
    if src is None:
        return None
    if src.num is not None:
        return src.num
    return NO_NEW_SUPPLY_KEY if code_of(src.text) in (NO_NEW_SUPPLY, NO_EMISSIONS) else None


def key_format(arch: int) -> str:
    """PR1.S11: the number format of an archetype's key — A1's is a 1-year change (%), A2-A4's a ratio (x)."""
    return FMT_PCT if arch == 1 else FMT_X


def _fmt_key(v) -> str:
    return NO_NEW_SUPPLY if v == NO_NEW_SUPPLY_KEY else f"{v:,.4g}"


def _rank_rows(keys: dict, tiebreak: dict | None = None) -> list:
    """[(project, rank or None, key or None)] — measured keys high to low, then the unmeasured by name, UNRANKED
    (P2a A1). P3-2b (DEFINITION R3, Jake 2026-11-02): a TIE on the key is broken by net holder yield, higher first (a
    project with no net holder yield after those with one; otherwise the order as listed). `tiebreak` defaults to this
    build's net holder yields (_TIEBREAK), so Summary and every archetype tab rank by the same order. A3's 'no new
    supply' (NO_NEW_SUPPLY_KEY, P4-Q5a) is above every number, so it ranks first; several tie, broken the same way."""
    tb = _TIEBREAK if tiebreak is None else tiebreak

    def order(kv):
        t = _tb_value(tb, kv[0])
        return (-kv[1], t is None, -(t or 0.0))
    have = sorted((k for k in keys.items() if k[1] is not None), key=order)
    rest = sorted(k for k, v in keys.items() if v is None)
    out = [(p, i + 1, v) for i, (p, v) in enumerate(have)]
    return out + [(p, None, None) for p in rest]


def _arch_ranking(keys: dict, arch: int, tiebreak: dict | None = None) -> list:
    """P2e-1: THE ranking of archetype `arch` — [(project, rank or None, key or None)] over the projects whose PRIMARY
    archetype it is, parked ones left out, by _rank_rows. Summary and the archetype tab both show it, so a project's
    rank is the same on both (a tie on the key broken by net holder yield, P3-2b). R21 (Jake 2026-11-25, decision 5):
    a programme labelled paused / off (config.ARCHETYPE_STATUS) is not ranked on its key — it reads "unranked", last."""
    import config                                          # noqa: PLC0415
    return _rank_rows({n: (None if config.archetype_status(n, arch) else k[1]) for n, k in keys.items()
                       if k[0] == arch and not parked_reason(n)}, tiebreak)


def _tie_note(name: str, ranking: list, tiebreak: dict | None = None) -> str:
    """' Tied on the key with …; broken by net holder yield …' where `name` shares its key with another ranked project
    of `ranking` (_arch_ranking's rows), else ''."""
    tb = _TIEBREAK if tiebreak is None else tiebreak
    mine = next((v for n, rk, v in ranking if n == name and rk is not None), None)
    if mine is None:
        return ""
    tied = [n for n, rk, v in ranking if rk is not None and v == mine and n != name]
    if not tied:
        return ""

    def fmt(n):
        t = _tb_value(tb, n)
        return f"{n} {t:+.2%}" if t is not None else f"{n} no net holder yield"
    return (f" Tied on the key ({_fmt_key(mine)}) with {', '.join(tied)}; the tie is broken by net holder yield, higher "
            f"first (DEFINITION R3, P3-2b): {'; '.join(fmt(n) for n in [name, *tied])}.")


def _net_holder_yields(A, projects) -> dict:
    """{project: NET HOLDER YIELD} — the CP tab's number (Summary's net holder yield column), None where it is not one."""
    out = {}
    for p in projects:
        src = A.cell(CP_TAB, SUMMARY_SOURCES["nhy"][1], p["name"])
        out[p["name"]] = src.num if src is not None else None
    return out


def build_reader(wb, path, *, asof, groups: dict, headline_cells: list, projects: list,
                 previous: dict | None = None) -> dict:
    """Write the reader workbook at `path` from the built (audit) workbook `wb`. Returns its STATS. Before it is saved
    the Highlights tab is added first and the look applied (reader_layout, P4-Q8: one reader file)."""
    import build_workbook as bw                            # noqa: PLC0415
    import config                                          # noqa: PLC0415
    HEADLINE_LOCATIONS.clear()
    STATS.clear()
    COLUMN_MAP.clear()
    asof = pd.Timestamp(asof).normalize()
    _AERO_PARK.clear()
    _AERO_PARK["day"] = asof
    _BUILD_ASOF["day"] = asof                # R20: put_code judges "history filling" against the build's as-of
    _LEAD["asof"] = asof
    A = Audit(wb)
    _AUDIT_WB["wb"] = wb
    import reader_words                                    # noqa: PLC0415 — R45: a note names a Data row by its cell
    reader_words.DATA_ROW["fn"] = A.data_row
    out = Workbook()
    ws_about = out.active
    ws_about.title = ABOUT
    tabs = [SUMMARY, A1_TAB, A2_TAB, A3_TAB, A4_TAB, COMPARISON, BUSINESS]
    wss = {t: out.create_sheet(t) for t in tabs}
    ws_notes = out.create_sheet(NOTES)                     # P3-6: after Business, before Charts
    ws_charts = out.create_sheet(CHARTS)
    ws_def = out.create_sheet(DEFS)
    ws_data = out.create_sheet(DATA_SHEET)
    ws_data.sheet_state = "hidden"
    ws_ser = out.create_sheet(SERIES_SHEET)
    ws_ser.sheet_state = "hidden"
    data = Data(ws_data)
    ser = SeriesSheet(ws_ser, asof)
    sheets = {t: Sheet(wss[t]) for t in tabs}
    ctx = Ctx(A, data, ser, groups, projects, asof, config, bw, {(h["sheet"], h["project"], h["header"]): h
                                                                  for h in headline_cells}, sheets)
    keys = _archetype_keys(A, groups, projects, config, bw)
    ctx.keys = keys
    ctx.notes = []
    _TIEBREAK.clear()                                      # P3-2b: ties on a key are broken by net holder yield
    _TIEBREAK.update(_net_holder_yields(A, projects))
    # R45 B4: the old Summary is written whole on a scratch sheet; its columns then move to All projects and Compare
    legacy = Sheet(out.create_sheet(LEGACY_SUMMARY))
    sheets[LEGACY_SUMMARY] = legacy
    C = _write_summary(legacy, ctx, keys)
    for spec in tab_specs(bw):
        _write_arch_tab(sheets[spec.tab], ctx, spec)
    _write_comparison(sheets[COMPARISON], ctx, keys)
    moved = _move_summary(legacy, C, sheets[COMPARISON], ctx)
    N = _write_all_projects(sheets[SUMMARY], ctx, keys, legacy, C)
    _relocate_headlines(legacy, C, {**{k: (COMPARISON, sheets[COMPARISON], col) for k, col in moved.items()},
                                    **{k: (SUMMARY, sheets[SUMMARY], N[k]) for k in ALL_KEEP}})
    del sheets[LEGACY_SUMMARY]
    out.remove(legacy.ws)
    _write_business(sheets[BUSINESS], ctx)
    sheets[NOTES] = _write_project_notes(ws_notes, ctx)
    chart_notes = _write_charts(ws_charts, ctx, keys)
    _write_definitions(ws_def, sheets, about_more())
    _write_about(ws_about, asof, sheets, projects)
    blanks = (_blank_unexplained({k: v for k, v in sheets.items() if k != NOTES})
              + _notes_blanks(sheets[NOTES]))
    import reader_layout                                   # noqa: PLC0415 — P4-Q8: Highlights first, then the look
    reader_layout.apply_layout(out, ctx)
    out.save(path)
    import workbook_values                                 # noqa: PLC0415
    vals = workbook_values.store_values(path, out)
    STATS.update({"path": str(path), "tabs": [ws.title for ws in out.worksheets],
                  "columns": {n: len(s.cols) for n, s in sheets.items()},
                  "numbers": {n: s.numbers for n, s in sheets.items()},
                  "texts": {n: s.texts for n, s in sheets.items()},
                  "codes": {n: s.codes for n, s in sheets.items()},
                  "blank_unexplained": len(blanks), "blank_cells": blanks[:20], "charts": chart_notes,
                  "formulas": vals.get("formulas"), "failed": vals.get("failed")})
    _write_column_map(Path(path).with_name("reader_column_map.csv"), A, sheets)
    return dict(STATS)


# P2c-4: the A3 cells a parked project shows as the code "parked" where they hold no number, headline or not
PARKED_CODE_HEADERS = ("Net absorption Q0", "Net absorption incl. unlocks", "RETIREMENT ÷ DILUTION")


@dataclass
class Ctx:
    A: Audit
    data: Data
    ser: SeriesSheet
    groups: dict
    projects: list
    asof: pd.Timestamp
    config: object
    bw: object
    headlines: dict
    sheets: dict = None                     # reader tab -> Sheet (P2c-4: a parked headline's code is rewritten)
    keys: dict = None                       # _archetype_keys (P2e-1: the archetype tabs rank by the same keys)
    notes: list = None                      # P3-6: the cells lifted off the archetype tabs for Project notes

    def p(self, name: str) -> dict:
        return next(p for p in self.projects if p["name"] == name)

    def record(self, src: Src | None, sheet: str, cell: str, project: str) -> None:
        """A headline shown on the reader is read there by the guard (P1-9). P2c-4: a PARKED project's headline that
        holds no number reads the code "parked" (not n/a or blocked), the one-line park reason first in its comment."""
        if src is not None and cell and ((src.sheet, project, src.header) in self.headlines
                                         or src.header.startswith(PARKED_CODE_HEADERS)):
            if (src.sheet, project, src.header) in self.headlines:
                HEADLINE_LOCATIONS[(src.sheet, project, src.header)] = (sheet, cell)
            park_cell((self.sheets or {}).get(sheet), cell, project)


def park_cell(sh: Sheet | None, cell: str, project: str) -> None:
    """P2c-4 / P2e-5: ONE code for a parked row's state — a PARKED project's code cell is rewritten to "parked", the
    one-line park reason first in its comment and the underlying state kept after it ("Behind it: blocked — …"). A
    number is left as it is: a parked project's figures are shown, outside the ranks."""
    why = parked_reason(project)
    if sh is None or not why or not cell:
        return
    c = sh.ws[cell]
    if not isinstance(c.value, str) or c.value.startswith("=") or c.value == "parked":
        return
    code, under = c.value, (c.comment.text if c.comment else "").strip()
    under = under if under.startswith(code) else f"{code} — {under}" if under else code
    c.value = "parked"
    c.font = Font(name=FONT, size=9, italic=True, color=CODES["parked"])
    c.comment = _comment(f"{why}\n\nBehind it: {under}"[:2400])


def _blank_unexplained(sheets: dict) -> list:
    """Every empty value cell on a project row (P2a E: BLANK-UNEXPLAINED is 0 on the reader)."""
    out = []
    for name, sh in sheets.items():
        for r in sh.value_rows:
            for i, col in enumerate(sh.cols, start=1):
                v = sh.ws.cell(r, i).value
                if v is None or (isinstance(v, str) and not v.strip()):
                    out.append(f"{name}!{get_column_letter(i)}{r} ({col.header})")
    return out


FLOWS_BLOCK = "FLOWS BLOCK"


def flow_blocks_of(wb, bw) -> dict:
    """PR1.S12: {project: why} — the projects the audit file's Flows tab blocks (bw.flow_blocks over its Token flow
    lines, read back from the tab, so the reader follows the file it is built from)."""
    if bw.FLOWS_SHEET not in wb.sheetnames:
        return {}
    ws = wb[bw.FLOWS_SHEET]
    hr = next((r for r in range(1, 10) if ws.cell(r, 1).value == "Project" and ws.cell(r, 2).value == "Statement"),
              None)
    if hr is None:
        return {}
    heads = [ws.cell(hr, c).value for c in range(1, ws.max_column + 1)]
    rows = [{h: ws.cell(r, c).value for c, h in enumerate(heads, start=1) if h}
            for r in range(hr + 1, ws.max_row + 1) if ws.cell(r, 1).value]
    return bw.flow_blocks(rows)


def _archetype_keys(A: Audit, groups, projects, config, bw) -> dict:
    """{project: (primary archetype, key number or None, Src or None, why)} (P1-6). PR1.S12: a project the Flows tab
    blocks (an unexplained Q0 token-flow residual beyond tolerance) has no RANKED key: its key cell still shows what the
    key reads, its rank reads "unranked" with the block."""
    out = {}
    blocks = flow_blocks_of(A.wb, bw)
    for p in projects:
        n, arch = p["name"], _primary(p)
        if arch == 1:
            v, why = settlement_key(groups, n)
            if n in blocks:
                v, why = None, (f"key {v:+.1%} measured, not ranked — " if v is not None else "") + blocks[n]
            out[n] = (arch, v, None, why)
            continue
        sheet, head = {2: (AUDIT_A2, "Customer revenue ÷ emissions value (x)"),
                       3: (AUDIT_A3, bw.A3_KEY_HEAD),
                       4: (AUDIT_A4, "BURN ÷ ISSUANCE (x)")}.get(arch, (None, None))
        src = A.cell(sheet, head, n) if sheet else None
        if arch in (2, 3) and config.zero_new_supply(n) and not (arch == 2 and config.a2_no_emissions(n)):
            # R24: zero new supply — the key is NET HOLDER YIELD (labelled), ranked on it; no ratio and no "n/a"
            nsrc = A.cell(CP_TAB, "NET HOLDER YIELD", n)
            out[n] = (arch, nsrc.num if nsrc is not None else None, nsrc,
                      f"{config.ZERO_NEW_SUPPLY_LABEL} (new supply is zero: no ratio is shown)")
            continue
        if n in blocks:
            out[n] = (arch, None, src, blocks[n])
            continue
        out[n] = (arch, key_number(src), src,
                  "" if src is not None else f"{n} has no row on {sheet}" if sheet else "no archetype declared")
    return out


def _period_formula_cell(sh: Sheet, ctx: Ctx, row: int, col: Col, name: str, metric: str, kind: str, label: str,
                         fill=None, extra: str = "") -> str:
    """A selected-period growth (flow) or change (stock) of the stored daily series, as a formula on _series."""
    L = _held_series(ctx, name, metric, kind)
    drow = ctx.A.data_row(f"{name}|{metric}")
    where = f"audit file, Data!A{drow} ({name}|{metric})" if drow else f"the stored series {name}|{metric}"
    if L is None:
        import config                                      # noqa: PLC0415
        pend = config.SERIES_PENDING.get((name, metric))   # R38b: a series not read yet says so, with its clear-by date
        return put_code(sh, row, col, "n/a", (f"{pend}\n\n" if pend else "") + f"No daily {label} series is held for "
                        f"{name}, so there is no change over the selected period.\n\nWorking: {where}.")
    mon = _monthly_growth_cell(sh, ctx, row, col, name, metric, kind, label, fill, where)
    if mon is not None:
        return mon
    how = ("the sum over the last N days to the last day held ÷ the sum over the N days before − 1; every day of "
           "both windows must hold a row" if kind == "flow" else
           "the value on the last day held ÷ the value N days earlier − 1; both days must hold a row")
    body = ctx.ser.flow_growth(L) if kind == "flow" else ctx.ser.stock_change(L)
    zz = ctx.config.ZERO_FLOW_GROWTH_TEXT.get((name, metric)) if kind == "flow" else None
    if zz:
        # PR4.2: both windows a MEASURED 0 (Morpho's revenue while the fee switch is off) — the cell keeps its code
        # (n/a, a reader code), and its comment says why: 0 ÷ 0 is no growth (done_check reads the declared reason)
        extra = "\n\n".join(x for x in (f"Where both windows read 0: {zz}", extra) if x)
    gp = (getattr(ctx.config, "PERIOD_GROWTH_PENDING", None) or {}).get((name, metric))
    if gp:
        # R41 (fix 12): a series stored too briefly for two full periods says when they are held (its dated reason; the
        # cell keeps the formula and reads n/a until then)
        extra = "\n\n".join(x for x in (f"Where it reads n/a: {gp}", extra) if x)
    if kind == "flow":                                  # PR1B.10a: a lumpy window at a fixed period reads "lumpy"
        body, lnote = period_lumpy_formula(ctx, name, metric, body)
        extra = "\n\n".join(x for x in (lnote, extra) if x)
    return put_formula(sh, row, col, "=" + body, fill,
                       f"{label[:1].upper()}{label[1:]}, change over the selected period (cell B2 on Summary; N days): "
                       f"{how}. n/a when the history is shorter or a day is missing. The series is "
                       f"{ctx.ser.describe(f'{name}|{metric}')}." + _excluded_note(ctx, name, metric, kind)
                       + (f"\n\n{extra}" if extra else "") + f"\n\nWorking: {where}.")


def _monthly_growth_cell(sh: Sheet, ctx: Ctx, row: int, col: Col, name: str, metric: str, kind: str, label: str,
                         fill, where: str) -> str | None:
    """PR3B.2 (Jake 2026-11-11): A MONTHLY FLOW (config.series_granularity 'monthly' — Maple's revenue from its own page)
    has no N-day windows: its period growth is the LATEST COMPLETE PUBLISHED MONTH (build_workbook._published_last: never
    the current, incomplete month; a month not yet published is publication lag) against the month before, whatever
    period the selector holds. None for any other series (the N-day rule stands)."""
    if kind != "flow" or ctx.config.series_granularity(name, metric) != "monthly":
        return None
    s = _series(ctx.groups, name, metric)
    if s is None or s.empty:
        return None
    s = s.groupby(s.index.to_period("M")).sum()
    last = ctx.bw._published_last(s.set_axis(s.index.to_timestamp()), ctx.asof)
    cur, prev = s.get(last), s.get(last - 1)
    rule = (f"A MONTHLY series ({name}'s {metric} is published once a month): the selector's N-day windows do not apply. "
            f"Rule (PR3B.2): the latest complete published month against the month before — {last} vs {last - 1}")
    if cur is None or prev is None or not prev:
        return put_code(sh, row, col, "n/a", f"{rule}: {'no' if cur is None else 'a'} {last} total and "
                        f"{'no' if prev is None else 'a zero'} {last - 1} total, so no change.\n\nWorking: {where}.")
    a = ctx.data.put(name, f"{metric}|month|{last}", float(cur))       # the two month totals on _data (P1-2)
    b = ctx.data.put(name, f"{metric}|month|{last - 1}", float(prev))
    return put_formula(sh, row, col, f"={a}/{b}-1", fill,
                       f"{label[:1].upper()}{label[1:]}: {rule}: {float(cur):,.0f} ÷ {float(prev):,.0f} − 1."
                       f"\n\nWorking: {where}.")


def _held_series(ctx: Ctx, name: str, metric: str, kind: str) -> str | None:
    """The `_series` column of a stored daily series (SeriesSheet.add), a stock's excluded one-day prints with it."""
    ex = (getattr(ctx.bw, "BAD_PRINTS", {}) or {}).get((name, metric), ()) if kind == "stock" else ()
    return ctx.ser.add(f"{name}|{metric}", _series(ctx.groups, name, metric), complete_only=(kind == "flow"),
                       excluded=ex)


def _excluded_items(ctx: Ctx, name: str, metric: str, kind: str) -> str:
    """P3-A2: the one-day prints of this stock the build excluded on the days `_series` holds — any of them a period
    could have read — each 'one-day print excluded: <date> <value>'; '' when none (and for every flow)."""
    ex = (ctx.ser.meta.get(f"{name}|{metric}") or {}).get("excluded") or [] if kind == "stock" else []
    return ctx.bw.bad_print_text([(str(d.date()), v) for d, v in ex]) if ex else ""


def _excluded_note(ctx: Ctx, name: str, metric: str, kind: str) -> str:
    items = _excluded_items(ctx, name, metric, kind)
    return (f"\n\n{items}. (A value more than 25% off both neighbouring stored days, which agree within 5%, is read by "
            "nothing; a period starting on it reads the nearest kept day before it.)") if items else ""


def _revenue_metric(config, name: str) -> str:
    return config.revenue_headline_metric(name)


# P2e-3 (Jake 2026-10-28): Summary's revenue column reads revenue_headline_metric — PROTOCOL revenue on every row
# (revenue_usd, or the sum of the protocol revenue streams), never customer revenue; the header says so
REV_HEADER = "Protocol revenue, annualised"
_DATA_Q0 = ("Q0 (flow: trailing 90d sum, or 3 complete months for a monthly series — see Q0 basis · stock: 90d "
            "avg)")
# the source field a stored source string reads (fetch/llama.py: dailyRevenue -> revenue_usd)
_SOURCE_FIELD = {("defillama", "revenue_usd"): "DefiLlama {slug}: dailyRevenue (its 'Revenue' line)",
                 ("defillama:near-intents", "intents_revenue_usd"): "DefiLlama near-intents: dailyRevenue",
                 ("maple_page:island.ALL.revenueUsd", "revenue_usd"): "Maple's own page (island.ALL.revenueUsd)"}


def _series_name(ctx, p: dict, metric: str) -> str:
    """'<label>' from <source> — the stored series a revenue cell reads, as the audit file's Data row names it."""
    A, name = ctx.A, p["name"]
    key = f"{name}|{metric}"
    label = A.data_field(key, "Label") or metric
    src = str(A.data_field(key, "Source (of latest point)") or "").strip()
    where = _SOURCE_FIELD.get((src, metric), src or "no stored row").format(
        slug=p.get("defillama_fees_slug") or name.lower())
    return f"{name}|{metric} '{str(label).split(' — ')[0]}' from {where}"


def revenue_series_note(ctx, p: dict, metric: str, value) -> str:
    """P2e-3: the exact series the protocol-revenue cell reads (each leg where it sums several) and, where it reads 0,
    what the source reports — the stored rows' own count — and the reason ONLY where the project's record (its fee
    split, with its source and date) gives one; otherwise that no reason is published. Never inferred."""
    config, A, name = ctx.config, ctx.A, p["name"]
    legs = list((getattr(config, "REVENUE_TOTAL", {}) or {}).get(name) or ()) if metric == "revenue_total_usd" else []
    parts = [(f"Series: {name}|{metric} = the sum of " + "; ".join(_series_name(ctx, p, m) for m in legs) + ".")
             if legs else f"Series: {_series_name(ctx, p, metric)}."]
    if value == 0:
        held = []
        for m in legs or [metric]:
            k = f"{name}|{m}"
            d = A.data_field(k, "Q0: days of the 90 the series existed for")
            ev = A.data_field(k, "Q0: days with a non-zero value (events)")
            held.append(f"{m}: a stored row on {int(d) if isinstance(d, (int, float)) else '?'} of the 90 days, "
                        f"{int(ev) if isinstance(ev, (int, float)) else '?'} of them non-zero")
        parts.append(f"It reads 0 because the source reports 0 — a measured 0, not a missing figure ({'; '.join(held)}).")
        fs = p.get("fee_split") or {}
        if str(fs.get("status") or "").lower() == "off" and fs.get("note"):
            parts.append(f"The reason, from {name}'s own record (fee split, source {fs.get('source_url', '?')}, read "
                         f"{fs.get('source_date', '?')}): \"{str(fs['note']).split(' See ')[0].strip()}\"")
        else:
            parts.append("The source publishes no reason for the 0.")
        if "customer_revenue_usd" in config.metrics_for_project(p):
            cr = A.data_field(f"{name}|customer_revenue_usd", _DATA_Q0)
            parts.append("Customer revenue (what users pay — the A2 tab's figure) is a different series and is not "
                         "counted here" + (f": {cr:,.0f} over the last 90 days." if isinstance(cr, (int, float))
                                           else "."))
    return " ".join(parts)


def _tvl_metric(p: dict) -> str:
    # R42 (lane HE): the SAME rule as Master's TVL column (build_workbook._master_tvl_metric, G11 C4): the chain's own TVL
    # for an A1 name that is a chain, the protocol's otherwise. It read the PRIMARY archetype, so Hyperliquid (A3 first,
    # an A1 chain) showed Master's chain TVL under Business "TVL" and the protocol TVL's change beside it.
    # R44 lane PL: the series Master's cell reads for it (config.metric_alias, as Refs.D applies on Master's row): a
    # project that declares its own protocol TVL series (Plume: its vault deposits) reads it here too.
    import config                                          # noqa: PLC0415 — as the module's other late imports
    m = "tvl_usd" if 1 in (p.get("archetypes") or []) and p.get("is_chain") else "protocol_tvl_usd"
    return config.metric_alias(p.get("name") or "", m)


# ---------------------------------------------------------------------------------------------- Summary
SUMMARY_SOURCES = {
    "mcap": ("Master", "Market cap ($)"),
    "fdv": ("Master", "FDV ($)"),
    "rev_q0": ("Master", "Revenue Q0 ($)"),
    "hvy": (CP_TAB, "HOLDER VALUE YIELD"),
    "dil": (CP_TAB, "TOTAL DILUTION = outflows a+b+c+d+e+f (annualised) ÷ free float"),
    "float": (CP_TAB, "FREE FLOAT (tokens)"),          # R20: the one free float (was CP's TRADEABLE FLOAT)
    "nhy": (CP_TAB, "NET HOLDER YIELD"),
    "dil_mc": (CP_TAB, "DILUTION, % OF MARKET CAP"),   # R20: what net holder yield subtracts, on its own base
    "buy": (CP_TAB, "BUYING PRESSURE ON FLOAT"),       # R20: net float pressure's demand side
    "nfp": (CP_TAB, "NET FLOAT PRESSURE"),             # R20
    "nsc_pct": ("Master", "Net supply change, annualised % of circulating"),
    "nsc_tok": ("Master", "NET SUPPLY CHANGE Q0 (tokens)"),
    "payout": (CP_TAB, "Payout ratio — the project's own net basis"),
    "payout_gross": (CP_TAB, "Payout ratio — gross"),
}
# the figures "What changed" follows over the selected period: (label, metric or a function of the project, kind)
WHAT_CHANGED = (("Price", "price_usd", "stock"), ("Market cap", "market_cap_usd", "stock"),
                ("Revenue", "@revenue", "flow"), ("Fees", "@fees", "flow"), ("TVL", "@tvl", "stock"),
                ("Circulating supply", "circulating_supply_used", "stock"))


def _write_summary(sh: Sheet, ctx: Ctx, keys: dict) -> dict:
    ws = sh.ws
    C = {k: Col(*v) for k, v in {
        "project": ("Project", "The project.", FMT_TOK, "", "", 0, 16),
        "token": ("Token", "The token's symbol.", FMT_TOK, "", "", 0, 8),
        "arch": ("Archetypes", "The archetypes the project is assessed under — how value reaches the token today — "
                 "primary (the biggest route) first: A1 infrastructure, A2 coordination, A3 revenue to holders, A4 "
                 "permanent burn. A status beside a tag (A3 paused, A3 off) is the programme's.", FMT_TOK, "", "", 0, 11),
        "mcap": ("Market cap", "Price × the circulating supply the token ratios use.", FMT_USD, "Size",
                 "Master, Market cap ($)", 0, 12),
        "fdv": ("FDV", "Fully diluted value: price × the total supply FDV uses.", FMT_USD, "Size", "Master, FDV ($)",
                0, 12),
        # P2e-3: the column is PROTOCOL revenue on every row (revenue_usd — DefiLlama dailyRevenue, Maple's own
        # page — or the sum of the protocol revenue streams for NEAR and Hyperliquid), never customer revenue
        "rev": (REV_HEADER, "Protocol revenue (what the protocol keeps — DefiLlama's 'Revenue', or the project's own "
                "revenue figure where it publishes one; all revenue streams where a project has more than one) over "
                "the last 90 days × 365 ÷ the days the series covers. Not customer revenue (what users pay, e.g. a "
                "lending protocol's borrower interest — the A2 tab's figure). Each cell's comment names its series.",
                FMT_USD, "Business", "Master, Revenue Q0 ($) and Data coverage", 0, 13),
        "growth": ("Revenue growth, selected period", "Revenue over the selected period (cell B2) to the series' last "
                   "complete day ÷ revenue over the same number of days before it − 1. n/a where the history is "
                   "shorter or a day is missing.", FMT_PCT, "Business", "computed from the stored daily revenue series",
                   0, 13),
        "key": ("Archetype key", "The primary archetype's ranking key, higher is better, each in its own unit (A1's "
                "is a 1-year change, in %; A2–A4's are ratios, in x) — see Definitions: "
                + " · ".join(f"A{a}: {k[0]}" for a, k in ARCHETYPE_KEYS.items()), FMT_X, "Rank", "A-tab key columns",
                0, 17),
        "rank": ("Rank in archetype", "Position within the primary archetype by its key. A project with no measured "
                 "key reads 'unranked' and sorts last; a parked project reads 'parked' and is outside the ranks.",
                 FMT_RANK, "Rank", "computed", 0, 12),
        "hvy": ("Holder value yield", "Revenue-funded value to holders a year (retired + distributed + liquid voter "
                "bribes) ÷ the average market cap over the same days.", FMT_PCT, "Holders", "CP Comparability, HOLDER VALUE YIELD", 0, 11),
        # R20 (Jake 2026-11-24, item 5): the two nets, each with the same base on both sides. Net holder yield = holder
        # value yield − dilution, BOTH ÷ market cap; net float pressure = buying pressure − total dilution, BOTH ÷ the
        # free float. Was: holder value yield (÷ market cap), total dilution (% of float), net holder yield.
        "dil_mc": ("Dilution, % of market cap", "Every outflow a year (security emissions, supply- and demand-side "
                   "incentives, grants, unlocks) at each day's price ÷ the average market cap over the same days — the "
                   "term net holder yield subtracts.", FMT_PCT, "Holders",
                   "CP Comparability, DILUTION, % OF MARKET CAP", 0, 11),
        "nhy": ("Net holder yield", "Holder value yield − dilution, both as % of market cap (the two columns to the "
                "left): every outflow a year at each day's price ÷ the average market cap over the same days.",
                FMT_PCT, "Holders", "CP Comparability, NET HOLDER YIELD", 0, 11),
        "nfp": ("Net float pressure", "Revenue-funded buying + burns − new supply − bought tokens returned to the "
                "float, all as % of the free float a year (R21; the parts are on CP and Comparison). Above 0 the free "
                "float shrinks.", FMT_PCT, "Holders", "CP Comparability, NET FLOAT PRESSURE", 0, 11),
        "buy": ("Buying pressure on float, % a year", "Revenue-funded buying (held, or paid to stakers or customers) in "
                "tokens a year ÷ the free float; a burned buyback is a burn, not buying (R21).", FMT_PCT, "Holders",
                "CP Comparability, BUYING PRESSURE ON FLOAT", 0, 11),
        "dil": ("Total dilution, % of float", "Every outflow a year (security emissions, supply- and demand-side "
                "incentives, grants, unlocks) ÷ the free float — the supply side of net float pressure.", FMT_PCT,
                "Holders", "CP Comparability, TOTAL DILUTION ÷ free float", 0, 11),
        "dil_tok": ("Total dilution, tokens a year", "Total dilution % × the free float, in tokens a year.",
                    FMT_TOK, "Holders", "computed: CP total dilution × CP free float", 0, 13),
        # PR1.S8 (Jake 2026-11-05): the net supply change IS the change in circulating supply, everywhere
        "nsc_pct": ("Net supply change, % a year", "The change in circulating supply over the last 90 days (closing − "
                    "opening circulating), × 365 ÷ 90, % of circulating supply now (+ is a growing circulating "
                    "supply). It counts every release into circulation (unlocks, grants, emissions) and every burn; "
                    "n/a where the circulating supply has a missing day or changes basis in the window.", FMT_PCT,
                    "Supply", "Master, Net supply change, annualised % of circulating", 0, 11),
        "nsc_tok": ("Net supply change, 90 days", "Closing − opening circulating supply over the last 90 days, in "
                    "tokens.", FMT_TOK, "Supply", "Master, NET SUPPLY CHANGE Q0 (tokens) = closing − opening "
                    "circulating supply", 0, 14),
        "payout": ("Payout ratio", "Credited holder value ÷ revenue on the project's own revenue basis. Above 1.0x the "
                   "comment says what funds the excess. In x (1.0x = the whole revenue credited).", FMT_X, "Holders",
                   "CP Comparability, Payout ratio (net basis)", 0, 10),
        "price": ("Price change, selected period", "Price on the last day held ÷ price the selected number of days "
                  "before − 1.", FMT_PCT, "Market", "computed from the stored daily price series", 0, 12),
        "conf": ("Confidence (share green)", "The share of this row's numbers whose source cell is GREEN "
                 "(verified source, confirmed mechanism, no partial window).", FMT_PCT, "Quality", "computed", 0, 11),
        "changed": ("What changed", "The figures on this row that moved more than 10% over the selected period "
                    "(cell B2): price, market cap, revenue, fees, TVL and circulating supply.", TEXT_FMT, "Quality",
                    "computed from the stored daily series", 0, 40),
    }.items()}
    for k, v in SUMMARY_SOURCES.items():
        if k in C:
            C[k].audit = v
    for k in ("hvy", "payout", "key"):
        C[k].family = "buyback"
    C["changed"].is_text = True
    sh.cols = list(C.values())
    ws.cell(1, 1, "Summary — every project, grouped by primary archetype and ranked by its key").font = F_TITLE
    ws.cell(3, 1, f"As of {ctx.asof.date()} · hover any header for its definition, any cell for its source").font = F_SUB
    write_headers(sh)
    row = 5
    by_arch: dict = {}
    for p in ctx.projects:
        by_arch.setdefault(keys[p["name"]][0], []).append(p)
    for arch in sorted(by_arch):
        g = ws.cell(row, 1, f"{ARCHETYPE_NAMES.get(arch, 'No archetype')} — ranked by "
                    f"{ARCHETYPE_KEYS.get(arch, ('no key',))[0].lower()}")
        g.font, g.fill = F_BOLD, FILL_GROUP
        for c in range(2, len(sh.cols) + 1):
            ws.cell(row, c).fill = FILL_GROUP
        row += 1
        parked = [p for p in by_arch[arch] if parked_reason(p["name"])]
        for name, rank, _kv in _arch_ranking(keys, arch):
            _summary_row(sh, ctx, C, row, ctx.p(name), rank, keys[name])
            row += 1
        for p in sorted(parked, key=lambda q: q["name"]):
            _summary_row(sh, ctx, C, row, p, None, keys[p["name"]], parked=True)
            grey_row(sh, row)
            row += 1
    last = row - 1
    for k in ("growth", "price"):
        code_style(ws, f"{C[k].letter}5:{C[k].letter}{last}")
    ws.auto_filter.ref = None
    return C


def _selector(ws) -> None:
    """The period selector (P1-5, P2a): B2 picks the period; D2 holds the days when B2 is 'custom'."""
    ws.cell(2, 1, "Period").font = F_BOLD
    sel = ws.cell(2, 2, DEFAULT_PERIOD)
    sel.font, sel.fill = Font(name=FONT, size=11, bold=True, color="1F3864"), FILL_SELECT
    sel.comment = _comment("Choose the period every growth and price-change column on every tab uses: "
                           + ", ".join(p for p, _d in PERIODS) + ". 6M = 182 days, 1Y = 365, 3Y = 1,095; 'custom' "
                           "uses the number of days in D2.")
    dv = DataValidation(type="list", formula1='"' + ",".join(p for p, _d in PERIODS) + '"', allow_blank=False)
    ws.add_data_validation(dv)
    dv.add("B2")
    ws.cell(2, 3, "Custom days").font = F_SUB
    cd = ws.cell(2, 4, DEFAULT_CUSTOM_DAYS)
    cd.fill, cd.font = FILL_SELECT, Font(name=FONT, size=10, bold=True, color="1F3864")
    cd.comment = _comment("Days for the 'custom' period (a whole number, at least 1). Used only when B2 is 'custom'.")
    dv2 = DataValidation(type="whole", operator="between", formula1="1", formula2="3650", allow_blank=False)
    ws.add_data_validation(dv2)
    dv2.add("D2")


def _period_ref(sheet: str) -> str:
    return "the period chosen in Compare!B2" if sheet != COMPARISON else "the period in B2"


def _summary_row(sh, ctx: Ctx, C, row, p, rank, key, parked: bool = False) -> None:
    A, data, config = ctx.A, ctx.data, ctx.config
    name = p["name"]
    sh.value_rows.append(row)
    put_text(sh, row, C["project"], name, parked_reason(name) if parked else "", bold=True)
    put_text(sh, row, C["token"], p.get("symbol") or "—")
    put_text(sh, row, C["arch"], ", ".join(
        f"A{a}" + (f" {ctx.config.archetype_status(name, a)}" if ctx.config.archetype_status(name, a) else "")
        for a in (p.get("archetypes") or [])) or "—")
    greens, nums = 0, 0
    srcs = {k: A.cell(sheet, head, name) for k, (sheet, head) in SUMMARY_SOURCES.items()}

    def number(k, src, extra=""):
        nonlocal greens, nums
        cell = put_src(sh, data, row, C[k], p, src, extra=extra)
        ctx.record(src, LEGACY_SUMMARY, cell, name)
        if src is not None and src.num is not None:
            nums += 1
            greens += _green(src.fill)

    number("mcap", srcs["mcap"], _mcap_basis_note(config, name, A, p.get("symbol") or ""))
    number("fdv", srcs["fdv"])
    rq = srcs["rev_q0"]
    metric = _revenue_metric(config, name)
    days = A.data_field(f"{name}|{metric}", "Q0: days of the 90 the series existed for")
    if rq is not None and rq.num is not None and isinstance(days, (int, float)) and days > 0:
        ref_q = data.put(name, "rev_q0", rq.num)
        ref_d = data.put(name, "rev_q0_days", float(days))
        data.put(name, "rev_ann", rq.num * 365 / float(days))
        tl = config.revenue_tier_label(name, "Revenue Q0 ($)")          # PR1.S13: which revenue line it is
        coord = put_formula(sh, row, C["rev"], f"={ref_q}*365/{ref_d}", rq.fill,
                            (f"{tl[1]}\n\n" if tl else "") +
                            f"Protocol revenue over the last 90 days {rq.num:,.0f} × 365 ÷ {int(days)} covered days."
                            f"\n\n{revenue_series_note(ctx, p, metric, rq.num)}\n\nWorking: {rq.where}; Data "
                            f"{name}|{metric}.")
        _tier_suffix(sh, coord, tl)
        nums += 1
        greens += _green(rq.fill)
    elif rq is not None and rq.num is None and not str(rq.text or "").strip():
        code, why = blank_reason(p, rq, C["rev"])
        put_code(sh, row, C["rev"], code, f"{why}\n\n{revenue_series_note(ctx, p, metric, None)}\n\nWorking: "
                 f"{rq.where} (empty).")
    else:
        # a figure with no covered day is unknown, never 0 (P2e-3: 0 is not n/a, unknown is never 0)
        no_days = rq is not None and rq.num is not None
        put_code(sh, row, C["rev"], code_of(rq.text if rq else ""),
                 _code_reason(rq, ("no day of the last 90 is covered by the series (no covered-days count on its "
                                   "Data row)" if no_days else "no revenue figure") + ". "
                              + revenue_series_note(ctx, p, metric, None)),
                 rq.fill if rq else None)
    _period_formula_cell(sh, ctx, row, C["growth"], name, metric, "flow", "revenue")
    _period_formula_cell(sh, ctx, row, C["price"], name, "price_usd", "stock", "price")
    # the archetype key and the rank (P2a A1: no measured key reads "unranked"; a parked project "parked")
    arch, kv, ksrc, kwhy = key
    if kv is not None:
        if ksrc is not None:
            cell = put_src(sh, data, row, C["key"], p, ksrc)
            ctx.record(ksrc, LEGACY_SUMMARY, cell, name)
            if ksrc.num is not None:                       # 'no new supply' (P4-Q5a) is a code, ranked first
                nums += 1
                greens += _green(ksrc.fill)
        else:
            put_number(sh, data, row, C["key"], name, "key", kv, None, f"{ARCHETYPE_KEYS[arch][1]}\n\n{kwhy}.\n\n"
                       f"Working: audit file, Data rows {name}|settlement_volume_365d_usd and "
                       f"{name}|circulating_supply_used.")
            nums += 1
    elif ksrc is not None:
        put_src(sh, data, row, C["key"], p, ksrc, f"No measured key: {kwhy}" if kwhy else "No measured key.",
                extra=kwhy if kwhy.startswith(FLOWS_BLOCK) else "")
    else:
        iv, ihow = interim_key(ctx.groups, name) if arch == 1 else (None, "")
        if iv is not None:
            # R20: the 1-year key cannot form — the labelled 6-on-6 figure is the cell's TEXT (not a number: it is
            # never ranked and never read as the key)
            put_text(sh, row, C["key"], f"interim 6m on 6m: {iv:+.1%}",
                     f"INTERIM — {ctx.config.A1_INTERIM_KEY['label']}. Settlement volume per circulating token, "
                     f"{ihow}. Shown only while the 1-year key cannot form; dropped for this chain on the day it "
                     f"does.\n\nThe 1-year key: n/a — {kwhy}.\n\nWorking: computed here from the stored daily "
                     f"settlement series and {name}|circulating_supply_used.")
            sh.ws.cell(row, _idx(sh, C["key"])).alignment = Alignment(horizontal="right")
        else:
            put_code(sh, row, C["key"], "n/a", f"No measured {ARCHETYPE_KEYS.get(arch, ('key',))[0].lower()}"
                     + (f": {kwhy}" if kwhy else "") + ".")
    # PR1.S11 (Jake 2026-11-05: Ethereum's A1 key −0.135 read "-0.1x"): each key in its own unit — A1's is a 1-year
    # change (%), A2-A4's a ratio (x)
    kc = sh.ws.cell(row, _idx(sh, C["key"]))
    if kc.number_format == C["key"].fmt:
        kc.number_format = key_format(arch)
    if parked:                              # P2e-5: one code on a parked row — the key's code reads "parked" too
        park_cell(sh, f"{C['key'].letter}{row}", name)
        put_code(sh, row, C["rank"], "parked", _parked_rank_note(name))
    elif rank is not None:
        put_number(sh, data, row, C["rank"], name, "rank", rank, None,
                   f"{rank} in {ARCHETYPE_NAMES.get(arch, '')} by {ARCHETYPE_KEYS.get(arch, ('',))[0].lower()}."
                   f"{_tie_note(name, _arch_ranking(ctx.keys or {}, arch))}\n\n"
                   "Working: computed here from the archetype key column.")
    else:
        put_code(sh, row, C["rank"], "unranked",
                 (f"Unranked, sorted last in its group — {kwhy}" if FLOWS_BLOCK in kwhy else
                  f"Unranked, sorted last in its group: no measured {ARCHETYPE_KEYS.get(arch, ('key',))[0].lower()}"
                  + (f" — {kwhy}" if kwhy else "") + (f" — {plain(ksrc.text)}" if ksrc is not None and ksrc.text
                                                      else "") + "."))
    status_label_cells(sh, row, C["key"], C["rank"], name, arch)        # R20: "0.0x — paused", "4 — paused"
    number("hvy", srcs["hvy"])
    number("dil_mc", srcs["dil_mc"])
    number("nhy", srcs["nhy"])
    number("nfp", srcs["nfp"])
    number("buy", srcs["buy"])
    number("dil", srcs["dil"])
    d, f = srcs["dil"], srcs["float"]
    if d is not None and d.num is not None and f is not None and f.num is not None:
        rd, rf = data.put(name, "dil_pct", d.num), data.put(name, "float", f.num)
        # PR1B.1: the dilution's one-off, on the same figure in tokens; R42b: its declared sentence first
        oo = "\n\n".join(x for x in (_one_off_para(d.comment, config.ONE_OFF_CELL_NOTE_MARK),
                                      _one_off_para(d.comment)) if x)
        put_formula(sh, row, C["dil_tok"], f"={rd}*{rf}", d.fill,
                    f"{d.num:.2%} × free float {f.num:,.0f}." + (f"\n\n{oo}" if oo else "")
                    + f"\n\nWorking: {d.where}; {f.where}.")
        # R45b 8a (Jake 2026-12-10: "'Total dilution, tokens a year' stops counting twice"): it has no source cell of
        # its own and shows the fill of "Total dilution, % of float", which is counted above, so it is not counted
        # again (was: nums += 1; greens += _green(d.fill))
    else:
        bad = d if d is None or d.num is None else f
        if bad is not None and bad.num is None and not str(bad.text or "").strip():
            code, why = blank_reason(p, bad, C["dil"])
            put_code(sh, row, C["dil_tok"], code, f"{why}\n\nWorking: {bad.where} (empty).")
        else:
            put_code(sh, row, C["dil_tok"], code_of(bad.text if bad else ""),
                     _code_reason(bad, "no total dilution or no free float"), bad.fill if bad else None)
    # PR1.S8: Master's net supply change is the circulating change (no burn-only note: it is not the mint − burn)
    for k in ("nsc_pct", "nsc_tok"):
        why = nsc_not_carried(p, srcs[k], srcs["dil"])
        if why:                     # PR1.S9: unknown, never "by design" beside a supply that moves
            ctx.record(srcs[k], LEGACY_SUMMARY, put_code(sh, row, C[k], "n/a", why), name)
        else:
            number(k, srcs[k])
    number("payout", srcs["payout"], _payout_note(p, srcs["payout"], srcs["payout_gross"]))
    if nums:
        put_number(sh, data, row, C["conf"], name, "confidence", greens / nums, None,
                   f"{greens} of {nums} numbers on this row come from GREEN cells.\n\nWorking: computed here from the "
                   "fills of this row's source cells (each named in its own comment).")
    else:
        # R39 (config.CONFIDENCE_PENDING, keyed by project): a row with no number because its series are not read yet
        # says so, with the clear-by date
        pend = (getattr(ctx.config, "CONFIDENCE_PENDING", {}) or {}).get(name)
        put_code(sh, row, C["conf"], "n/a", "No number on this row." + (f" {pend}" if pend else ""))
    _what_changed(sh, ctx, row, C["changed"], p)


NOT_CARRIED = "not applicable to this project's archetypes"


def nsc_not_carried(p: dict, src: Src | None, dil: Src | None) -> str:
    """PR1.S9 (Jake 2026-11-05: Pendle, Morpho and Ether.fi read "by design" for the net supply change while their
    supply moves): a net supply change that is empty because gross issuance is NOT CARRIED for the project's archetypes
    (Data: "not applicable to this project's archetypes" — the archetype library, not a declaration that it cannot
    exist) is unknown, said so with what does move. '' where the cell is anything else."""
    if src is None or src.num is not None or NOT_CARRIED not in str(src.text or ""):
        return ""
    name = p["name"]
    arch = ", ".join(f"A{a}" for a in (p.get("archetypes") or [])) or "none"
    moves = (f" Its supply does move: total dilution reads {dil.num:.2%} of float a year (this row)."
             if dil is not None and dil.num else
             " Whether it moves is not measured here either (no total dilution figure on this row).")
    return (f"Not measured for {name}: the net supply change is the change in circulating supply (PR1.S8), and the "
            f"series it reads is not carried for {name}'s archetypes ({arch}) — so the figure is unknown here, not "
            f"zero.{moves}\n\nWorking: {src.where} (outside {name}'s archetypes' metrics).")


def _mcap_basis_note(config, name: str, A=None, symbol: str = "") -> str:
    """The circulating basis market cap uses (P2a D6: the reader's market cap comment states it). R45 A4: the note's
    figures are this build's stored ones with their dates (_mcap_basis_figures), never typed."""
    note = (getattr(config, "MCAP_BASIS_NOTE", {}) or {}).get(name)
    if not note:
        return ""
    figs = _mcap_basis_figures(A, name, symbol) if A is not None else ""
    return note + (" " + figs if figs else "")


def _mcap_basis_figures(A, name: str, symbol: str = "") -> str:
    """R45 A4 (Jake 2026-12-09): the circulating figure in use and CoinGecko's stored figure, each with the last day it
    holds, and the gap between them — read from the audit's Data tab at build time. '' when either is not held: a
    figure that is not stored is not stated."""
    def latest(metric):
        key = f"{name}|{metric}"
        try:
            v, d = A.data_field(key, _DATA_NOW), A.data_field(key, "Latest date")
            src = str(A.data_field(key, "Source (of latest point)") or "")
        except Exception:  # noqa: BLE001 — no Data row: nothing to state
            return None, "", ""
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not v or d in (None, ""):
            return None, "", ""
        return float(v), str(d)[:10], src
    used, d_used, _ = latest("circulating_supply_used")
    unit = f" {symbol}" if symbol else ""
    import config                                          # noqa: PLC0415
    own_m = config.own_view_metric(name)
    if own_m:
        # R45b 8d (Jake 2026-12-10): circulating is CoinGecko's figure (the industry rule); our own figure is the free
        # float's basis. The sentence states both as stored, each with its last day held.
        own, d_own, _ = latest(own_m)
        if used is None or own is None:
            return ""
        gap = own - used
        return (f"THIS BUILD: the figure in use is CoinGecko's, {used / 1e6:,.2f}M{unit} (last day held {d_used}). "
                f"{name}'s own figure, which the free float starts from, is {own / 1e6:,.2f}M (last day held "
                f"{d_own}), {abs(gap) / 1e6:,.2f}M ({abs(gap) / used:.1%}) {'higher' if gap > 0 else 'lower'}.")
    cg, d_cg, src = latest("circulating_supply")
    if used is None or cg is None or not src.startswith("coingecko"):
        return ""
    gap = cg - used
    return (f"THIS BUILD: the figure in use is {used / 1e6:,.2f}M{unit} (last day held {d_used}). CoinGecko's circulating "
            f"figure as stored is {cg / 1e6:,.2f}M (last day held {d_cg}), {abs(gap) / 1e6:,.2f}M "
            f"({abs(gap) / used:.1%}) {'lower' if gap < 0 else 'higher'}.")


def _premint_note(p: dict, src: Src | None) -> str:
    if src is None or src.num is None or not is_premint(p, src):
        return ""
    if "BURN ONLY" in str(src.comment or ""):
        return ""           # PR1.U10: the audit cell's own comment says it (and is carried) — never said twice
    if src.num != 0:
        # P5-1C.B2 (Jake 2026-11-04: GEODNET's −9.365M read as a circulating change beside a derived +2.33M): on a
        # pre-minted supply the figure is mint − burn = BURN ONLY — said, with where the circulating change is
        return ("BURN ONLY — a pre-minted supply: no new tokens are minted, so issuance − burn is minus the burn. It is "
                "not the net supply change, which is the change in circulating supply (PR1.S8: Summary 'Net supply "
                "change'); releases from the pre-minted pools appear under dilution (total dilution), not here.")
    return ("A pre-minted supply: no new tokens are minted, so issuance − burn is 0. Releases from the pre-minted pools "
            "appear under dilution (total dilution), and the net supply change (the change in circulating supply, "
            "PR1.S8) is on Summary.")


def _payout_note(p: dict, net: Src | None, gross: Src | None) -> str:
    """Above 1.0x: what funds the excess (P2a A3) — said from the gross payout on fees."""
    import config                                          # noqa: PLC0415
    bc = (config.HOLDER_VALUE.get(p["name"]) or {}).get("burn_credited")
    if bc and bc.get("with_buyback"):
        bc = None        # R10.B2b (Near): the burn is credited beside a buyback — the ratio is a payout, read as one
    if bc and net is not None and net.num is not None:
        # P3-1c (R2): the credited value IS the revenue (the fee burn) — 1.0 by definition; the ratio is the burn as
        # measured (on chain) over the revenue figure (an aggregator's), and its distance from 1.0 is their difference
        return (f"The fee burn is {p['name']}'s protocol revenue and is credited in full (payout ratio "
                f"{bc.get('share_of_revenue', 1.0):.1f}x by definition). This cell measures it: the burn as stored "
                f"({bc['metric']} a day x that day's price) ÷ the revenue series ({net.num:.2f}x) — the two are the same "
                f"burn from two sources, so the distance from 1.0 is their difference (day boundaries; the burn "
                f"series' declared handover between its legs), not a payout above or below revenue.")
    if net is None or net.num is None or net.num <= 1.0:
        return ""
    g = gross.num if gross is not None else None
    if p["name"] in (getattr(config, "VALUE_TIMING", {}) or {}) and g is not None:
        # PR1.U10 (Uniswap read "the excess is paid out of fees the revenue basis does not count", false: PR1.U7): the
        # P2a-A3 line with its true reason — the same tokens valued twice (config.VALUE_TIMING); other projects unchanged
        return (f"Above 1.0x: credited holder value is {net.num:.2f}x revenue on the project's own revenue basis and "
                f"{g:.2f}x gross fees — nothing is paid from outside revenue: revenue and holder value are the same "
                f"tokens, valued at release and at landing (config.VALUE_TIMING; the Flows value statement shows it in "
                f"tokens). Working: {gross.where}.")
    declared = (getattr(config, "PAYOUT_ABOVE_ONE", {}) or {}).get(p["name"])
    if declared and g is not None and "{live}" not in declared:
        # R42g (Jake 2026-12-04, R42d B5): a project whose excess has a declared reason (Hyperliquid's and OriginTrail's
        # timing) says that reason — not the generic "paid out of fees the revenue basis does not count", which is not why
        return (f"Above 1.0x: credited holder value is {net.num:.2f}x revenue on the project's own revenue basis and "
                f"{g:.2f}x gross fees. {declared} Working: {gross.where}.")
    if g is not None and g <= 1.0:
        return (f"Above 1.0x: credited holder value is {net.num:.2f}x revenue on the project's own revenue basis but "
                f"{g:.2f}x gross fees — the excess over revenue is paid out of fees the revenue basis does not count "
                f"(the fees are the funding; the revenue basis is narrower than what the programme spends). Working: "
                f"{gross.where}.")
    if g is not None:
        return (f"Above 1.0x on both bases (revenue {net.num:.2f}x, gross fees {g:.2f}x): the programme spent more than "
                f"the window's fees — the excess is funded from the treasury or from revenue earned before the window. "
                f"Working: {gross.where}.")
    return "Above 1.0x: credited holder value exceeds revenue on the project's own basis; no gross payout to say more."


def _what_changed(sh, ctx: Ctx, row: int, col: Col, p: dict) -> None:
    """The figures that moved more than 10% over the selected period (P2a A7), as one formula on `_data` helpers."""
    name, config, data = p["name"], ctx.config, ctx.data
    parts, used = [], []
    for label, metric, kind in WHAT_CHANGED:
        m = {"@revenue": _revenue_metric(config, name), "@fees": config.fees_headline_metric(name),
             "@tvl": _tvl_metric(p)}.get(metric, metric)
        L = _held_series(ctx, name, m, kind)
        if L is None:
            continue
        body = ctx.ser.flow_growth(L) if kind == "flow" else ctx.ser.stock_change(L)
        ref = data.put(name, f"chg|{label}", "=" + body)
        parts.append(f'IF(ISNUMBER({ref}),IF(ABS({ref})>{MOVE_THRESHOLD},"{label} "&TEXT({ref},"+0%;-0%")&" · ",""),"")')
        ex = _excluded_items(ctx, name, m, kind)
        used.append(f"{label} ({name}|{m})" + (f" [{ex}]" if ex else ""))
    if not parts:
        put_text(sh, row, col, "no daily series held", "No daily series is held for this project.")
        return
    joined = "&".join(parts)
    f = (f'=IF(({joined})="","no figure moved more than {MOVE_THRESHOLD:.0%} over "&{SELECT_CELL},'
         f'"over "&{SELECT_CELL}&": "&{joined})')
    c = sh.ws.cell(row, _idx(sh, col), f)
    c.font, c.number_format = F_BODY, "General"
    c.comment = _comment("Moves above 10% over the selected period (Summary!B2), each computed on its stored daily "
                         "series as the period columns are: " + "; ".join(used) + ".\n\nWorking: audit file, Data rows "
                         "of these series.")
    sh.texts += 1


# ---------------------------------------------------------------------------------------------- R45: All projects
# B4 (Jake 2026-12-09): the old Summary is written whole on a scratch sheet (LEGACY_SUMMARY, removed before the file is
# saved) by the unchanged _write_summary / _summary_row. Four of its columns stay on the front page (ALL_KEEP); every
# other column moves, cell for cell, into a collapsed group on Compare (_move_summary). Nothing is deleted and no value
# is recomputed. All projects then adds the fixed 30- and 90-day changes, the two trend lines, the S13 revenue lines
# annualised, the two ratios computed here, and the Data label.
LEGACY_SUMMARY = "_summary_build"
ALL_KEEP = {"fdv": "FDV", "hvy": "Holder value yield", "dil_mc": "Dilution % of market cap", "nhy": "Net holder yield"}
MOVED_BLOCK = "Moved from the old Summary"
MOVED_SUFFIX = " (moved)"                   # a moved column whose header Compare already holds keeps its own name
CATEGORY = {1: "Chains", 2: "Networks", 3: "Pays holders", 4: "Burns tokens"}
COMPUTED_HERE = "computed here"
ALL_HEADERS = ("Project", "Token", "Category", "Price", "Price 30d", "Price 90d", "Price trend", "FDV",
               "Revenue (annualised)", "Revenue 30d", "Revenue trend", "Holder revenue (annualised)",
               "Holder value yield", "Dilution % of market cap", "Net holder yield", "FDV ÷ revenue",
               "Free-float market cap ÷ holder revenue", "Data", "Updated")
PROVISIONAL_LABEL = "Not yet frozen: provisional, not counted in the frozen projects above"
S13_HEADS = {"revenue": "REVENUE Q0 ($) — S13", "holder_revenue": "HOLDER REVENUE Q0 ($) — S13", "fees": "FEES Q0 ($) — S13"}
_Q0_DAYS = "Q0: days of the 90 the series existed for"


def _copy_cell(src, dst) -> None:
    """Value or formula, number format, font, fill, alignment and comment of one cell onto another."""
    dst.value, dst.number_format = src.value, src.number_format
    dst.font, dst.fill, dst.alignment = copy(src.font), copy(src.fill), copy(src.alignment)
    if src.comment is not None:
        dst.comment = _comment(src.comment.text, src.comment.width, src.comment.height)


_STATUS_SUFFIX = re.compile(r'^(?P<head>.*;)(?P<zero>[^;"]*)" — (?P<label>[^"]+)"$')


def _status_to_note(cell) -> None:
    """A front-page number whose format carries a status beside a zero ('0.0% — halted since 2026-05-11') shows the
    short number; the status moves to the first line of its hover note. The value is unchanged. The detail pages keep
    the words beside the number."""
    m = _STATUS_SUFFIX.match(str(cell.number_format or ""))
    if not m:
        return
    cell.number_format = m.group("head") + m.group("zero")
    lead = f"Status: {m.group('label')}."
    old = cell.comment.text if cell.comment is not None else ""
    cell.comment = _comment(f"{lead}\n\n{old}" if old else lead)


def _move_summary(legacy: Sheet, C: dict, cmp_sh: Sheet, ctx) -> dict:
    """Every old Summary column that leaves the front page, moved whole into a collapsed group on Compare (closed by
    default). Returns {summary key: the Compare column}. A headline read on the scratch sheet follows its cell."""
    lws, cws = legacy.ws, cmp_sh.ws
    lrow = {lws.cell(r, 1).value: r for r in legacy.value_rows}
    crow = {cws.cell(r, 1).value: r for r in cmp_sh.value_rows}
    have = {c.header for c in cmp_sh.cols}
    moved = {}
    for k, old in C.items():
        if k in ("project", "token") or k in ALL_KEEP:
            continue
        header = old.header + (MOVED_SUFFIX if old.header in have else "")
        col = Col(header, old.definition, old.fmt, MOVED_BLOCK, old.source, 1, old.width, audit=old.audit,
                  family=old.family, is_text=old.is_text, max_len=MAX_HEADER + len(MOVED_SUFFIX))
        cmp_sh.cols.append(col)
        moved[k] = col
    write_headers(cmp_sh)
    for k, col in moved.items():
        ci, li = _idx(cmp_sh, col), _idx(legacy, C[k])
        for name, r in crow.items():
            if name in lrow:
                _copy_cell(lws.cell(lrow[name], li), cws.cell(r, ci))
                _cell_count(cmp_sh, cws.cell(r, ci).value, 1)
        if k in ("growth", "price") and crow:
            code_style(cws, f"{col.letter}{min(crow.values())}:{col.letter}{max(crow.values())}")
    cws.sheet_properties.outlinePr.summaryRight = False
    return moved


def _relocate_headlines(legacy: Sheet, C: dict, where: dict) -> None:
    """A headline recorded on the scratch Summary is read at the cell it moved to. `where` = {summary key: (tab, Sheet,
    Col)}."""
    names = {r: legacy.ws.cell(r, 1).value for r in legacy.value_rows}
    by_letter = {col.letter: k for k, col in C.items()}
    for key, (s, cell) in list(HEADLINE_LOCATIONS.items()):
        if s != LEGACY_SUMMARY:
            continue
        m = re.match(r"([A-Z]+)(\d+)$", cell)
        k, name = by_letter.get(m.group(1)), names.get(int(m.group(2)))
        dest = where.get(k)
        row = None
        if dest is not None:
            tab, sh, col = dest
            row = next((r for r in sh.value_rows if sh.ws.cell(r, 1).value == name), None)
        if dest is None or row is None:
            del HEADLINE_LOCATIONS[key]                    # read on the audit file
        else:
            HEADLINE_LOCATIONS[key] = (tab, f"{col.letter}{row}")


def s13_annualised(ctx, name: str, role: str) -> dict:
    """An S13 revenue line a year (Jake 2026-12-09, A6: the front pages read the S13 lines only). The CP cell's 90-day
    figure x 365 / the days of the 90 its series covers (the audit Data row of the line's own series). Returns
    {"value", "src", "q0", "days", "metric", "why"}; value None where the line holds no number or its covered days are
    not known. Nothing is estimated."""
    src = ctx.A.cell(CP_TAB, S13_HEADS[role], name)
    metric = ctx.bw.s13_metric(name, role)
    out = {"value": None, "src": src, "q0": None, "days": None, "metric": metric, "why": ""}
    if src is None or src.num is None:
        out["why"] = "the line holds no number"
        return out
    days = ctx.A.data_field(f"{name}|{metric}", _Q0_DAYS) if metric else None
    out["q0"] = src.num
    if not isinstance(days, (int, float)) or days <= 0:
        out["why"] = "the days its series covers in the last 90 are not known, so it is not annualised"
        return out
    out["days"], out["value"] = float(days), src.num * 365 / float(days)
    return out


def part_window(ctx, name: str, a: dict) -> dict | None:
    """R45l (Jake 2026-12-11): where an S13 line's series starts after its 90-day window opens, {"first", "opens",
    "clears"} (the day a full window forms); None when it spans the window or its first day is not known."""
    first = ctx.A.data_field(f"{name}|{a['metric']}", "First date held") if a.get("metric") else None
    first = str(first or "")[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", first):
        return None
    opens = (pd.Timestamp(ctx.asof).normalize() - pd.Timedelta(days=89))
    if pd.Timestamp(first) <= opens:
        return None
    return {"first": first, "opens": str(opens.date()), "clears": str((pd.Timestamp(first) + pd.Timedelta(days=89)).date())}


def weekly_points(s: pd.Series, asof, kind: str, n: int = 13) -> list:
    """The last `n` weekly points of a stored daily series, oldest first, for the trend line. A stock: the value on each
    week's last day (the last day held in that week). A flow: each complete week's sum. A week with a day missing (flow)
    or no day held (stock) is None: it is skipped, never filled."""
    s = s[s.index <= pd.Timestamp(asof).normalize()]
    if s.empty:
        return []
    end = s.index.max()
    out = []
    for k in range(n - 1, -1, -1):
        hi = end - pd.Timedelta(days=7 * k)
        lo = hi - pd.Timedelta(days=6)
        w = s[(s.index >= lo) & (s.index <= hi)]
        if kind == "flow":
            out.append(float(w.sum()) if len(w) == 7 else None)
        else:
            out.append(float(w.iloc[-1]) if len(w) else None)
    return out


def fixed_change(ctx, name: str, metric: str, kind: str, days: int) -> tuple:
    """(the fixed `days`-day change of a stored series, how it was formed) or (None, why not). A stock: the last day held
    against the day `days` earlier. A flow: the last `days` days against the `days` before, every day held; a series
    published once a month reads its latest complete month against the month before (the 30-day change only)."""
    s = _series(ctx.groups, name, metric)
    if s.empty:
        return None, "no daily series is held"
    if kind == "stock":
        ex = (getattr(ctx.bw, "BAD_PRINTS", {}) or {}).get((name, metric), ())
        return price_change(s, days, ctx.asof, excluded=ex)
    if ctx.config.series_granularity(name, metric) == "monthly":
        if days != 30:
            return None, "a monthly series has no 90-day windows of daily rows"
        m = s.groupby(s.index.to_period("M")).sum()
        last = ctx.bw._published_last(m.set_axis(m.index.to_timestamp()), ctx.asof)
        cur, prev = m.get(last), m.get(last - 1)
        if cur is None or prev is None or not prev:
            return None, f"no pair of complete published months ({last - 1}, {last})"
        return float(cur) / float(prev) - 1, f"the month {last} against {last - 1} (a monthly series)"
    return revenue_growth(s, days, ctx.asof)


def _all_cols() -> dict:
    d = {
        "project": ("Project", "The project.", FMT_TOK, "", "", 16),
        "token": ("Token", "The token's symbol.", FMT_TOK, "", "", 10.5),
        "cat": ("Category", "How value reaches the token today: Chains, Networks, Pays holders or Burns tokens. Each "
                "has its own page.", TEXT_FMT, "", "", 13),
        "price": ("Price", "The token's price on the last day held.", FMT_PRICE, "Price", "Master, Price — spot ($)", 10),
        "p30": ("Price 30d", "Price on the last day held against the price 30 days earlier.", FMT_PCT, "Price",
                "computed here from the stored daily price", 9),
        "p90": ("Price 90d", "Price on the last day held against the price 90 days earlier.", FMT_PCT, "Price",
                "computed here from the stored daily price", 9),
        "ptrend": ("Price trend", "The last 13 weeks of the price, one block a week.", TEXT_FMT, "Price",
                   "computed here from the stored daily price", 15),
        "fdv": ("FDV", "Fully diluted value: price × the total supply.", FMT_USD, "Size", "Master, FDV ($)", 11),
        "rev": ("Revenue (annualised)", "Revenue a year: fees minus the cost of delivering them, over the last 90 "
                "days, scaled to a year by the days the series covers. The revenue line every project is compared "
                "on.", FMT_USD, "Business", "CP Comparability, REVENUE Q0 ($) — S13 line 2", 12),
        "r30": ("Revenue 30d", "Revenue over the last 30 days against the 30 days before. Every day of both windows "
                "must be held.", FMT_PCT, "Business", "computed here from the stored daily revenue", 9),
        "rtrend": ("Revenue trend", "The last 13 complete weeks of revenue, one block a week.", TEXT_FMT, "Business",
                   "computed here from the stored daily revenue", 15),
        "hrev": ("Holder revenue (annualised)", "The part of revenue that reaches token holders a year: burns, "
                 "buybacks and payments to stakers, over the last 90 days, scaled to a year.", FMT_USD, "Holders",
                 "CP Comparability, HOLDER REVENUE Q0 ($) — S13 line 3", 13),
        "hvy": ("Holder value yield", "What holders receive a year as a share of the market cap.", FMT_PCT, "Holders",
                "CP Comparability, HOLDER VALUE YIELD", 10),
        "dil_mc": ("Dilution % of market cap", "New supply a year, at each day's price, as a share of the market "
                   "cap.", FMT_PCT, "Holders", "CP Comparability, DILUTION, % OF MARKET CAP", 11),
        "nhy": ("Net holder yield", "Holder value yield minus dilution. Above zero the token pays holders more than it "
                "dilutes them.", FMT_PCT, "Holders", "CP Comparability, NET HOLDER YIELD", 10),
        "fdv_rev": ("FDV ÷ revenue", "FDV divided by revenue (annualised). Lower is cheaper.", FMT_X, COMPUTED_HERE,
                    "computed here from this row's FDV and Revenue (annualised)", 10),
        "ff_hrev": ("Free-float market cap ÷ holder revenue", "The free float at today's price, divided by holder "
                    "revenue (annualised). Lower is cheaper.", FMT_X, COMPUTED_HERE,
                    "computed here from CP's free float, Master's price and this row's holder revenue", 14),
        "data": ("Data", "How much of this row rests on sound numbers: Good, OK or Thin. 'lumpy' means a number is "
                 "sound but arrives in a few large payments.", TEXT_FMT, "Quality", "computed here", 12),
        "updated": ("Updated", "The oldest last day held among the series behind this row's headline numbers that "
                    "are behind their own cadence. With none behind: the as-of date, or 'Nov, monthly' where the "
                    "oldest is a current monthly series.",
                    "yyyy-mm-dd", "Quality", "computed here from the audit file's Data tab", 11),
    }
    out = {k: Col(v[0], v[1], v[2], v[3], v[4], 0, v[5], max_len=40) for k, v in d.items()}
    assert tuple(c.header for c in out.values()) == ALL_HEADERS
    for k in ("cat", "ptrend", "rtrend", "data"):
        out[k].is_text = True
    out["fdv"].audit = SUMMARY_SOURCES["fdv"]
    out["hvy"].audit, out["hvy"].family = SUMMARY_SOURCES["hvy"], "buyback"
    out["dil_mc"].audit, out["nhy"].audit = SUMMARY_SOURCES["dil_mc"], SUMMARY_SOURCES["nhy"]
    return out


def _write_all_projects(sh: Sheet, ctx, keys: dict, legacy: Sheet, C: dict) -> dict:
    """B4: one sortable table, an autofilter over the frozen projects, Jake's 19 columns in his order. Projects not yet
    frozen follow below a divider (as the old Leaderboard listed them), outside the filter."""
    import reader_labels                                   # noqa: PLC0415
    import reader_theme as T                               # noqa: PLC0415
    ws, A, data, config = sh.ws, ctx.A, ctx.data, ctx.config
    N = _all_cols()
    sh.cols = list(N.values())
    ws.cell(1, 1, "All projects").font = F_TITLE
    ws.cell(2, 1, f"As of {ctx.asof.date()}. One row per project. Sort or filter on any column. Changes are fixed 30- "
            "and 90-day changes. Hover a header for what it means, a cell for where it comes from.").font = F_SUB
    write_headers(sh)
    lrow = {legacy.ws.cell(r, 1).value: r for r in legacy.value_rows}
    frozen = set(getattr(config, "FROZEN_PROJECTS", {}) or {})
    fdv_of = {p["name"]: (A.cell(*SUMMARY_SOURCES["fdv"], p["name"]) or Src("", "")).num for p in ctx.projects}
    order = sorted(ctx.projects, key=lambda p: (-(fdv_of[p["name"]] or -1), p["name"]))
    main = [p for p in order if p["name"] in frozen] or order
    rest = [p for p in order if p not in main]

    def line(row: int, p: dict) -> None:
        name = p["name"]
        sh.value_rows.append(row)
        put_text(sh, row, N["project"], name, parked_reason(name), bold=True)
        put_text(sh, row, N["token"], p.get("symbol") or "—")
        put_text(sh, row, N["cat"], CATEGORY.get(_primary(p), "—"))
        psrc = A.cell("Master", "Price — spot ($)", name)
        put_src(sh, data, row, N["price"], p, psrc)
        for k, days in (("p30", 30), ("p90", 90)):
            v, how = fixed_change(ctx, name, "price_usd", "stock", days)
            if v is None:
                put_dash(sh, row, N[k], f"No {days}-day price change: {how}. Nothing is estimated.\n\nWorking: "
                         f"computed here from the stored daily price, audit file, Data {name}|price_usd.")
            else:
                put_number(sh, data, row, N[k], name, f"all|{k}", v, None, f"Price change over {days} days, {how}."
                           f"\n\nWorking: computed here from the stored daily price, audit file, Data {name}|price_usd.")
        _trend_cell(sh, row, N["ptrend"], weekly_points(_series(ctx.groups, name, "price_usd"), ctx.asof, "stock"),
                    "price", T)
        # the four columns that stay: the old Summary's own cells, moved whole
        for k in ALL_KEEP:
            _copy_cell(legacy.ws.cell(lrow[name], _idx(legacy, C[k])), ws.cell(row, _idx(sh, N[k])))
            _status_to_note(ws.cell(row, _idx(sh, N[k])))
            _cell_count(sh, ws.cell(row, _idx(sh, N[k])).value, 1)
        ann = {}
        for k, role, label in (("rev", "revenue", "Revenue"), ("hrev", "holder_revenue", "Holder revenue")):
            a = ann[k] = s13_annualised(ctx, name, role)
            src = a["src"]
            unpub = (getattr(ctx.config, "REVENUE_NOT_PUBLISHED", {}) or {}).get(name) if role == "revenue" else None
            part = part_window(ctx, name, a) if a["value"] is not None and role == "holder_revenue" and \
                name in (getattr(ctx.config, "S13_FULL_WINDOW", ()) or ()) else None
            if unpub:
                # R45l (Jake 2026-12-11, item 3): a known gap, not a build fault
                put_code(sh, row, N[k], "not published", unpub)
            elif part:
                # R45l (Jake 2026-12-11, item 1a): never annualised from a part window
                a["value"] = None
                c = put_code(sh, row, N[k], "blocked", f"Waiting on data until {part['clears']}: {label.lower()} is held from "
                         f"{part['first']}, after the 90-day window opens ({part['opens']}), so it is not annualised "
                         f"from a part window.\n\nWorking: {src.where}; Data {name}|{a['metric']}.")
                sh.ws[c].value = f"{BLOCKED_UNTIL}{part['clears']}"
            elif a["value"] is not None:
                rq = data.put(name, f"all|{k}|q0", a["q0"])
                rd = data.put(name, f"all|{k}|days", a["days"])
                data.put(name, f"all|{k}|ann", a["value"])
                put_formula(sh, row, N[k], f"={rq}*365/{rd}", src.fill,
                            f"{label} over the last 90 days {a['q0']:,.0f} × 365 ÷ {int(a['days'])} covered days."
                            + (f"\n\n{plain(src.comment)}" if src.comment else "")
                            + f"\n\nWorking: {src.where}; Data {name}|{a['metric']}.")
            elif src is not None and src.num is not None:
                put_code(sh, row, N[k], "n/a", f"{label} over the last 90 days is {src.num:,.0f}, but {a['why']}."
                         f"\n\nWorking: {src.where}.")
            else:
                put_src(sh, data, row, N[k], p, src)
        rmetric = ann["rev"]["metric"]
        if rmetric:
            v, how = fixed_change(ctx, name, rmetric, "flow", 30)
        else:
            v, how = None, "the revenue line holds no series"
        if v is None:
            put_dash(sh, row, N["r30"], f"No 30-day revenue change: {how}. Nothing is estimated.\n\nWorking: "
                     f"computed here from the stored daily revenue" + (f", audit file, Data {name}|{rmetric}."
                                                                      if rmetric else "."))
        else:
            put_number(sh, data, row, N["r30"], name, "all|r30", v, None, f"Revenue over the last 30 days against the "
                       f"30 before, {how}.\n\nWorking: computed here from the stored daily revenue, audit file, Data "
                       f"{name}|{rmetric}.")
        _trend_cell(sh, row, N["rtrend"], weekly_points(_series(ctx.groups, name, rmetric), ctx.asof, "flow")
                    if rmetric else [], "revenue", T)
        # the two ratios, computed here from the row's own cells: no tint
        fdv = fdv_of[name]
        fL, rL, hL = N["fdv"].letter, N["rev"].letter, N["hrev"].letter
        if (getattr(ctx.config, "REVENUE_NOT_PUBLISHED", {}) or {}).get(name):
            put_code(sh, row, N["fdv_rev"], "not published", (ctx.config.REVENUE_NOT_PUBLISHED[name]
                     + " So there is no FDV ÷ revenue."))
        elif fdv and ann["rev"]["value"]:
            put_formula(sh, row, N["fdv_rev"], f"={fL}{row}/{rL}{row}", None, "FDV ÷ revenue (annualised), both on "
                        "this row.\n\nWorking: computed here from this row's FDV and Revenue (annualised).")
        elif fdv and ann["rev"]["src"] is not None and ann["rev"]["src"].num is None and ann["rev"]["src"].text:
            # R45f (Jake 2026-12-10): a revenue line that reads a code gives the ratio the same code and its reason
            rs = ann["rev"]["src"]
            put_code(sh, row, N["fdv_rev"], code_of(rs.text), "No ratio, because revenue (annualised) holds no "
                     f"number on this row. {plain(rs.text)}\n\nWorking: computed here from this row's FDV and Revenue "
                     f"(annualised), {rs.where}.")
        else:
            put_code(sh, row, N["fdv_rev"], "n/a", "No ratio: " + ("revenue (annualised) holds no number above zero"
                     if fdv else "FDV holds no number") + " on this row.\n\nWorking: computed here from this row's "
                     "FDV and Revenue (annualised).")
        ff = A.cell(*SUMMARY_SOURCES["float"], name)
        if ff is not None and ff.num and psrc is not None and psrc.num and ann["hrev"]["value"]:
            rf, rp = data.put(name, "all|float", ff.num), data.put(name, "all|price", psrc.num)
            put_formula(sh, row, N["ff_hrev"], f"={rf}*{rp}/{hL}{row}", None,
                        f"Free float {ff.num:,.0f} tokens × price {psrc.num:,.4g} ÷ holder revenue (annualised) on "
                        f"this row.\n\nWorking: computed here from {ff.where}, {psrc.where} and this row's holder "
                        "revenue.")
        else:
            miss = ("holder revenue (annualised) holds no number above zero" if (ff is not None and ff.num and psrc
                    is not None and psrc.num) else "the free float or the price holds no number")
            put_code(sh, row, N["ff_hrev"], "n/a", f"No ratio: {miss}.\n\nWorking: computed here from CP's free "
                     "float, Master's price and this row's holder revenue.")
        lab = reader_labels.data_label(ctx, name)
        put_text(sh, row, N["data"], lab["label"] + "".join(f" · {t}" for t in lab["tags"]),
                 reader_labels.label_note(lab))
        ws.cell(row, _idx(sh, N["data"])).alignment = Alignment(horizontal="center")
        uc = ws.cell(row, _idx(sh, N["updated"]))
        if lab["updated"] is not None:
            # R45e item 2 (Jake 2026-12-10): Updated respects each series' cadence (reader_labels.UPDATED_RULE)
            if lab.get("updated_text"):
                uc.value, uc.number_format, uc.font = lab["updated_text"], TEXT_FMT, F_BODY
            else:
                uc.value, uc.number_format, uc.font = lab["updated"], "yyyy-mm-dd", F_BODY
            uc.alignment = Alignment(horizontal="center")
            lead = ("Behind its cadence: " + ", ".join(lab["behind"]) + ". " if lab.get("behind") else
                    "No series behind this row's headline numbers is behind its cadence. ")
            uc.comment = _comment(lead + "The series: " + reader_labels.updated_note(lab) + "\n\nRule: "
                                  + reader_labels.UPDATED_RULE + "\n\nWorking: audit file, Data tab, Latest date; the "
                                  "cadence each read declares in config.")
            sh.texts += 1
        else:
            put_code(sh, row, N["updated"], "n/a", "No series behind this row's headline numbers is held.")
        if parked_reason(name):
            grey_row(sh, row)

    row = 5
    for p in main:
        line(row, p)
        row += 1
    last_main = row - 1
    if rest:
        row += 1
        g = ws.cell(row, 1, PROVISIONAL_LABEL + f" ({len(rest)} projects; open the group at the left to see them)")
        g.font = F_BOLD
        row += 1
        for p in rest:
            line(row, p)
            ws.row_dimensions[row].outlineLevel = 1      # Jake asked for 20 rows: the rest are kept, in a closed group
            ws.row_dimensions[row].hidden = True
            row += 1
        ws.sheet_properties.outlinePr.summaryBelow = False  # the divider above is the group's summary row
    ws.auto_filter.ref = f"A4:{sh.cols[-1].letter}{max(last_main, 5)}"
    ws.freeze_panes = "C5"
    return N


def _trend_cell(sh: Sheet, row: int, col, points: list, label: str, T) -> None:
    """The 13-point weekly trend line as block characters, mint when the period is up and red when down. Fewer than two
    points held: n/a, never a drawn guess."""
    text, colour = T.spark(points)
    held = sum(1 for v in points if v is not None)
    if not text:
        put_dash(sh, row, col, f"No trend line: fewer than two weekly points of {label} are held.")
        return
    put_text(sh, row, col, text, f"The last {held} weekly points of {label}, oldest on the left. Each block is one "
             "week, scaled between the lowest and the highest of the period.\n\nWorking: computed here from the "
             "stored daily series.")
    c = sh.ws.cell(row, _idx(sh, col))
    c.font = Font(name=FONT, size=10, color=colour)


# ---------------------------------------------------------------------------------------------- archetype tabs
def _parked_rank_note(name: str) -> str:
    return (f"{parked_reason(name)}\n\nBehind it: not ranked — a parked project is outside the ranks; its key cell "
            "says what the key reads.")


def _secondary_note(name: str, keys: dict) -> str:
    """P2e-1: the rank cell of a SECONDARY member of an archetype tab — where the project is ranked."""
    arch = keys.get(name, (0,))[0]
    where = ARCHETYPE_NAMES.get(arch, "no archetype")
    there = next((rk for n, rk, _v in _arch_ranking(keys, arch) if n == name), None) if arch else None
    return (f"Primary archetype: {where} — ranked there; shown here for comparison, not ranked.\n\nWorking: its rank "
            f"there (Summary and the {where} tab): " + (f"{there}." if there is not None else "unranked (no measured "
                                                       "key)."))


# ---- R45 B7 (Jake 2026-12-09): the category page's front. config.CATEGORY_PAGES holds Jake's text: the three lines of
# the "What we look for" box and the key columns that show after Project and Token.
LOOK_FOR_LABEL = "What we look for"
ALSO_HAS_DIVIDER = "Also has this mechanism"       # the row between the category's own projects and the others
CATEGORY_HINT = ("Ranked by the first column. Click + above the columns for the rest. Changes follow the period picked "
                 "on Compare (B2).")
# R45b (Jake 2026-12-10): a category page cell that reads "not built yet" while its audit cell is kept unchanged, with
# the reason the hover gives. (project, audit header) -> reason. World Mobile's "Capacity utilisation (latest)" holds
# 600, its own figure of 600+ TB of data processed a day (manual_overrides.csv, 2026-02-01), stored under the
# utilisation series. It is a throughput, not a share of capacity, and the column's percent format shows it as 60000.0%.
# A utilisation needs the network's capacity, which nothing on file gives. Declared as a presentation move of World
# Mobile's frozen reader cell: tests/fixtures/frozen_moves_r45_ppages.json.
READER_NOT_BUILT = {
    ("World Mobile", "Capacity utilisation (latest)"): (
        "Not built yet. The audit cell holds 600, World Mobile's own figure of 600+ TB of data processed a day (Feb "
        "2026). That is a throughput, not a share of the network's capacity, so as a percentage it would read "
        "60000.0%. A real utilisation needs the network's capacity, which nothing on file gives."),
}
KEY_COL_WIDTH = 15.0
KEY_TEXT_WIDTH = 24.0                              # a key column of words (Buyback status: one short status, R45b)
_FORMAT_WORDS = re.compile(r'"([^"]*)"')
LOOK_FOR_HEIGHT = 50                               # row 2: three lines of 10 pt


def category_page(config, arch: int) -> dict:
    return (getattr(config, "CATEGORY_PAGES", None) or {}).get(arch) or {}


def category_key_cols(config, arch: int, cols: list, skip_ids=()) -> list:
    """The page's key columns, in Jake's order (config.CATEGORY_PAGES names each by the header the reader builds it
    under). The rank key, cols[2], is always first: the look and the read-only checks read the key in column C. A
    column the build did not form is left out."""
    by: dict = {}
    for c in cols[3:]:
        if id(c) not in skip_ids:
            by.setdefault(c.header, c)
    out = [cols[2]]
    for _label, built in category_page(config, arch).get("key_columns", ()):
        c = by.get(built)
        if c is not None and all(c is not k for k in out):
            out.append(c)
    return out


def category_header_labels(config=None) -> dict:
    """{(category tab, header as built): the header the page shows}. The page is built under the old headers, so every
    writer and every page that reads it finds its column; the look writes Jake's wording last (reader_look._words)."""
    if config is None:
        import config                                      # noqa: PLC0415
    tabs = {1: A1_TAB, 2: A2_TAB, 3: A3_TAB, 4: A4_TAB}
    return {(tabs[a], built): label for a, page in (getattr(config, "CATEGORY_PAGES", None) or {}).items()
            if a in tabs for label, built in page.get("key_columns", ()) if label != built}


def _look_for_box(ws, config, arch: int, last_col: int) -> None:
    """Row 2 of a category page: the box "What we look for" with the category's three lines as Jake wrote them. The
    label stands in A2:B2 and the lines in one cell across the key columns. It is not a project row: column B of the
    row holds no value of its own."""
    import reader_theme as T                               # noqa: PLC0415
    lines = [str(x) for x in category_page(config, arch).get("look_for") or ()]
    if not lines:
        return
    last_col = max(last_col, 4)
    for c in range(1, last_col + 1):
        ws.cell(2, c).fill = T.FILL_CARD
    label, body = ws.cell(2, 1, LOOK_FOR_LABEL), ws.cell(2, 3, "\n".join(lines))
    label.font, label.border = T.font(T.SIZE_LABEL, bold=True, color=T.MUTED), T.BORDER_CARD
    label.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    body.font, body.border = T.font(T.SIZE_BODY), T.BORDER_CARD
    body.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=2)
    ws.merge_cells(start_row=2, start_column=3, end_row=2, end_column=last_col)
    for c in range(1, last_col + 1):                       # a merged cell keeps its own fill in some viewers
        ws.cell(2, c).fill = T.FILL_CARD
    ws.row_dimensions[2].height = LOOK_FOR_HEIGHT


@dataclass
class TabSpec:
    tab: str                                # reader tab (= the audit tab of the same name)
    arch: int
    title: str
    key: tuple                              # ("audit", header prefix) | ("a1",)
    key_header: str
    rank_header: str
    a_extra: tuple = ()                     # (kind, ...) columns beside the key
    valuation: tuple = ()                   # (sheet or None, header prefix, short, family)
    traj: tuple = ()                        # (trajectory id, label stem, fmt, definition) — a series after the key's
    key_traj: tuple = ()                    # the KEY's own quarters (P2e-2): (trajectory id | "@a1key", stem, fmt, def)
    drivers: tuple = ()                     # (sheet or None, header prefix, short, family) | ("@growth", metric, short, kind)
    blocks_note: str = ""


def tab_specs(bw) -> list:
    """The four archetype tabs, built alike (P2a B): (a) key and rank, (b) valuation, (c) the last four quarters with
    arrows, (d) drivers, (e) everything else collapsed."""
    M = "Master"
    return [
        TabSpec(A1_TAB, 1, "A1 Infrastructure — ranked by settlement volume per token, 1-year change", ("a1",),
                "Settlement per token, 1-yr change", "Rank in A1",
                a_extra=(("six",), ("interim", "FEES ÷ ISSUANCE (x)")),
                valuation=((None, "Price — spot ($)", "Price", ""), (None, "Market cap ($)", "Market cap", ""),
                           (M, "FDV ($)", "FDV", ""),
                           (None, "NRR ON SETTLEMENT VOLUME — market cap", "NRR on settlement", ""),
                           (None, "NRR HEADROOM (settlement)", "NRR headroom (settlement)", ""),
                           (None, "NRR ON TRADING THROUGHPUT", "NRR on trading throughput", ""),
                           (M, "Fees ÷ FDV (annualised)", "Fees ÷ FDV, a year", "")),
                key_traj=("@a1key", "Settlement/token 1-yr chg", FMT_PCT,
                          "SETTLEMENT PER TOKEN, 1-YEAR CHANGE — the rank key: (trailing-365-day settlement volume ÷ "
                          "circulating supply) at the quarter's end ÷ the same a year earlier − 1"),
                traj=("a1_fees_issuance", "Fees ÷ issuance", FMT_X,
                      "FEES ÷ ISSUANCE (x) — fees ÷ gross issuance $ (each day's issuance × that day's price), not the rank key"),
                drivers=((None, "Settlement volume, trailing 365d", "Settlement volume, 365 days", ""),
                         (None, "Fees Q0 ($)", "Fees, last 90 days", ""),
                         ("@growth", "@fees", "Fees growth, selected period", "flow"),
                         (None, "Fee per transaction ($)", "Fee per transaction", ""),
                         (None, "TVL — chain ($)", "Chain TVL", ""),
                         ("@growth", "tvl_usd", "TVL change, selected period", "stock"),
                         (None, "Stablecoin supply on chain ($)", "Stablecoins on chain", ""),
                         ("@growth", "stablecoin_supply_usd", "Stablecoins, selected period", "stock"),
                         (None, "Gross issuance Q0 (tokens)", "Gross issuance, 90 days (tokens)", ""),
                         (None, "Gross burn Q0 (tokens)", "Gross burn, 90 days (tokens)", ""),
                         (None, "NET ISSUANCE AFTER BURN, annualised %", "Net issuance after burn, % a year", ""),
                         (None, "Issuer releases Q0 (tokens)", "Issuer releases, 90 days (tokens)", ""),
                         (None, "TOTAL YIELD — stakers", "Total yield, stakers", "staking"),
                         (None, "Total yield — non-stakers", "Total yield, non-stakers", ""),
                         (None, "VALIDATOR STAKING YIELD (annual)", "Validator yield", "staking"),
                         (None, "Spread over the 3-month T-bill: Total yield — stakers", "Stakers' yield minus T-bill",
                          ""))),
        TabSpec(A2_TAB, 2, "A2 Coordination — ranked by customer revenue ÷ emissions (network economics, not holder "
                "value)", ("audit", "Customer revenue ÷ emissions value (x)"), ARCHETYPE_KEYS[2][0], "Rank in A2",
                valuation=((None, "Market cap ($)", "Market cap", ""), (M, "FDV ($)", "FDV", ""),
                           (None, "Free float market cap ($, spot)", "Free float market cap", ""),
                           (None, "FREE FLOAT ÷ ARR (x)", "Free float ÷ ARR (x)", "")),
                key_traj=("a2_rev_vs_emissions_value", "Revenue ÷ emissions (x)", FMT_X,
                          "CUSTOMER REVENUE ÷ EMISSIONS VALUE (x) — the rank key: customer revenue $ ÷ emissions $ (tokens "
                          "emitted each day × that day's price), each per covered day"),
                traj=("a2_rev_per_token", "$ per token emitted", FMT_USD,
                      "CUSTOMER REVENUE PER TOKEN EMITTED ($/token) — customer revenue $ ÷ tokens emitted, not the rank "
                      "key"),
                drivers=((None, "Customer revenue Q0 ($)", "Customer revenue, 90 days", ""),
                         ("@growth", "customer_revenue_usd", "Customer revenue growth, period", "flow"),
                         (None, "Emissions to suppliers Q0 (tokens)", "Emissions, 90 days (tokens)", ""),
                         (None, "Emissions Q0 ($", "Emissions, 90 days ($)", ""),   # PR1B.3: each day's price
                         ("@growth", "emissions_tokens", "Emissions growth, selected period", "flow"),
                         (None, "Supply units (nodes / hotspots / GPUs), latest", "Supply units", ""),
                         ("@growth", "supply_units", "Supply units, selected period", "stock"),
                         (None, "Capacity utilisation (latest)", "Utilisation", ""),
                         (None, "Revenue per supply unit Q0 ($)", "Revenue per supply unit, 90 days", ""),
                         (None, "SUPPLY TRAJECTORY", "Supply trajectory, % a year", ""),
                         (None, "Unlock dilution, annualised % of free float", "Unlocks, % of free float a year", ""),
                         (None, "TOTAL DILUTION = emissions + unlocks", "Total dilution, % of float a year", ""),
                         (None, "PUBLISHED UNLOCK SCHEDULE", "Published unlocks, next 12 months", ""))),
        TabSpec(A3_TAB, 3, "A3 Revenue to holders — ranked by revenue sent to holders ÷ value of new supply", ("audit",
                bw.A3_KEY_HEAD), ARCHETYPE_KEYS[3][0], "Rank in A3",
                a_extra=(("dilution", bw.RETIRE_VS_DILUTION_HEAD, bw.RETIRE_VS_DILUTION_NOW_HEAD),),
                valuation=((None, "Price — spot ($)", "Price", ""), (None, "Market cap ($)", "Market cap", ""),
                           (None, "FDV ($)", "FDV", ""), (None, "Circulating supply", "Circulating supply", ""),
                           (CP_TAB, "HOLDER VALUE YIELD", "Holder value yield", "buyback"),
                           # R45 B7: a key column Jake names for this page. The page had no such column. It shows the
                           # audit cell that Compare and All projects show, written the same way. No new value.
                           (CP_TAB, "NET HOLDER YIELD", "Net holder yield", ""),
                           (None, "BUYING PRESSURE ON FLOAT", BUYING_PRESSURE_SHORT, "buyback")),
                key_traj=(bw.A3_KEY_TRAJECTORY_ID, "To holders ÷ new supply", FMT_X,
                          "REVENUE TO HOLDERS ÷ NEW SUPPLY (x) — the rank key (R20): revenue sent to holders ($) ÷ the "
                          "$ value of new supply (outflows a–f at each day's price), each per covered day, over the "
                          "quarter; a quarter whose new supply is a measured 0 with revenue to holders above 0 reads "
                          "'no new supply'"),
                traj=("a3_retire_vs_dilution", "Retired ÷ (emis + unlocks)", FMT_X,
                      "RETIREMENT ÷ DILUTION (x) — retired buyback ÷ (emissions + unlocks), each per covered day, not "
                      "the rank key"),
                drivers=((None, "BURNED ÷ (EMISSIONS + UNLOCKS)", "Burned ÷ (emissions + unlocks)", "buyback"),
                         (None, "Base for the implied buyback ($)", "Revenue base, last 90 days", ""),
                         ("@growth", "@revenue", "Revenue growth, selected period", "flow"),
                         (None, "Actual buyback Q0 ($)", "Actual buyback, last 90 days", "buyback"),
                         (None, "Actual buyback Q0 RETIRED (tokens)", "Retired: burned + held (tokens)", "buyback"),
                         (None, "Emissions Q0 (tokens)", "Emissions, last 90 days (tokens)", ""),
                         (None, "UNLOCK DILUTION Q0 (tokens)", "Unlocks, last 90 days (tokens)", ""),
                         (CP_TAB, "Payout ratio — the project's own net basis", "Payout ratio", "buyback"),
                         (None, "CIRCULATING RETIREMENT RATE (tokens)", "Retirement rate, % of circulating",
                          "buyback"),
                         (None, "PROTOCOL STAKING YIELD (tokens)", "Staking yield (tokens)", "staking"))),
        TabSpec(A4_TAB, 4, "A4 Permanent burn — ranked by burn ÷ issuance (burn ÷ release where pre-minted)",
                ("audit", "BURN ÷ ISSUANCE (x)"), "Burn ÷ issuance (x)", "Rank in A4",
                valuation=((None, "Market cap ($)", "Market cap", ""), (M, "FDV ($)", "FDV", ""),
                           (None, "PERMANENT BURN YIELD", "Permanent burn yield", ""),
                           (M, "Fees ÷ FDV (annualised)", "Fees ÷ FDV, a year", "")),
                key_traj=("a4_crossover", "Burn ÷ issuance (x)", FMT_X,
                          "BURN ÷ ISSUANCE (x) — the rank key: burn ÷ issuance (burn ÷ pool release where the supply is "
                          "pre-minted; Uniswap: burn ÷ releases into circulating, P3-2c), each per covered day"),
                traj=("a4_net_change", "Issuance − burn (tokens)", FMT_TOK,
                      "ISSUANCE − BURN (tokens) over the quarter: self-reported where published, else issuance (pool "
                      "release where pre-minted) − burn; not the net supply change (PR1.S8: that is the change in "
                      "circulating supply, on Summary) and not the rank key"),
                drivers=((None, "GROSS BURN Q0 (tokens)", "Gross burn, 90 days (tokens)", ""),
                         ("@growth", "@burn", "Burn growth, selected period", "flow"),
                         ("@issuance", "", "Issuance or release, 90 days", ""),
                         ("@growth", "@issuance", "Issuance growth, selected period", "flow"),
                         (None, "Fees Q0 ($)", "Fees, last 90 days", ""),
                         (None, "Burn as share of fees (measured)", "Burn share of fees", ""),
                         (None, "Fees required for crossover", "Fees needed for crossover", ""),
                         (None, "Governance lever", "Governance lever", ""),
                         (None, "Treasury governance could redeploy (tokens)", "Treasury governance can redeploy",
                          ""))),
    ]


# P3-6 (Jake 2026-11-02, "scale before adding"): the archetype-tab columns that measure ONE project's own mechanism —
# at most one project holds a number in each — move to the Project notes tab, one block per project. Keys, ranks, the (c)
# Trajectory block and generic columns (price, market cap, FDV, circulating, revenue/fees/TVL, emissions, unlocks,
# generic yields) stay, even where sparse. docs/p3_6_project_notes_columns.md lists the same rows with the columns kept.
# (reader tab, reader header, owning project, why it belongs to that project)
PROJECT_NOTE_COLUMNS = (
    (A1_TAB, "Consensus part of yield", "Ethereum", "Ethereum's validator yield split: the beacon chain (consensus "
     "layer) part"),
    (A1_TAB, "Execution part of yield", "Ethereum", "Ethereum's validator yield split: the execution layer (priority "
     "fees and MEV) part"),
    (A1_TAB, "Issuance ÷ protocol maximum", "Ethereum", "Ethereum's own issuance curve (166.32·√staked, "
     "consensus-specs)"),
    (A1_TAB, "Sky Savings Rate", "Sky", "Sky's own savings rate (sUSDS ssr()); one macro series, shown once under Sky"),
    (A1_TAB, "NRR on settlement, full year", "Plume", "Plume's incentive season (Points Season 2) left in the NRR; "
     "formed for Plume only"),
    (A2_TAB, "Reserve inflow ÷ aggregator", "Chainlink", "The LINK Reserve's inflow against Chainlink's fee "
     "aggregator"),
    (A2_TAB, "Of which checker-node rewards", "Aethir", "Aethir's reward split: checker-node rewards"),
    (A2_TAB, "Of which cloud host rewards", "Aethir", "Aethir's reward split: cloud host rewards"),
    (A2_TAB, "Of which edge rewards", "Aethir", "Aethir's reward split: edge rewards"),
    (A2_TAB, "Emissions earned, % a year", "Aethir", "Aethir's rewards earned and still vesting (a metric formed for "
     "Aethir only); released emissions stay"),
    (A2_TAB, "Of which aggregator payments", "Chainlink", "Chainlink's revenue split: fee aggregator payments, Direct "
     "Requests included"),
    (A2_TAB, "Of which Direct Requests", "Chainlink", "Chainlink's revenue split: Direct Requests, a part of the "
     "aggregator figure (not added again)"),
    (A2_TAB, "Of which CCIP fees", "Chainlink", "Chainlink's revenue split: CCIP fees"),
    (A2_TAB, "Of which VRF payments", "Chainlink", "Chainlink's revenue split: VRF payments"),
    (A2_TAB, "Of which Automation premium", "Chainlink", "Chainlink's revenue split: Automation premium"),
    (A2_TAB, "Publisher Conviction ($)", "OriginTrail", "OriginTrail's Publisher Conviction (pre-purchased demand)"),
    (A3_TAB, "Implied purchases, both legs ($)", "Sky", "Sky's two-leg buyback split (buy and burn)"),
    (A3_TAB, "Implied burn ($)", "Sky", "Sky's two-leg buyback split: the burn leg"),
    (A3_TAB, "Implied burn (tokens)", "Sky", "Sky's two-leg buyback split: the burn leg in tokens"),
    (A3_TAB, "Implied minus actual burn (tokens)", "Sky", "Sky's burn leg against the chain"),
    (A3_TAB, "Of which bought on-chain, 90 days", "Ether.fi", "Ether.fi's top-up Safe: the share bought on DEXs"),
    (A3_TAB, "Of which bought on-chain, all time", "Ether.fi", "Ether.fi's top-up Safe: the share bought on DEXs, "
     "all time"),
    (A3_TAB, "Voter APR on voting power", "Aerodrome", "Aerodrome's veAERO voter APR"),
    (A3_TAB, "Share paid to virtual balances", "Pendle", "Pendle's legacy vePENDLE boosts (virtual sPENDLE)"),
    (A3_TAB, "Sky Savings Rate", "Sky", "Sky's own savings rate (sUSDS ssr())"),
    (A3_TAB, "Still in old vePENDLE (tokens)", "Pendle", "Pendle's vePENDLE to sPENDLE migration"),
    (A3_TAB, "sPENDLE + old vePENDLE (tokens)", "Pendle", "Pendle's vePENDLE to sPENDLE migration"),
    (A3_TAB, "Umbrella staked (Aave, $)", "Aave", "Aave's Umbrella risk cover (not AAVE supply)"),
)
NOTE_OWNER = {(t, h): o for t, h, o, _w in PROJECT_NOTE_COLUMNS}


def _note_cols(tab: str, cols: list, how: list) -> list:
    """P3-6: the columns of archetype tab `tab` that move to Project notes (PROJECT_NOTE_COLUMNS), in tab order, each
    with its owner — a quarter-change column right of a moved column moves with it."""
    out = []
    for i, (col, h) in enumerate(zip(cols, how)):
        owner = NOTE_OWNER.get((tab, col.header))
        if owner is None and i and h and h[0] == "trend" and col.block.startswith("(e)") and out \
                and out[-1][0] is cols[i - 1]:
            owner = out[-1][1]
        if owner is not None:
            out.append((col, owner))
    return out


A3_TRAJECTORY_ID = "a3_revenue_vs_new_supply"          # the A3 key's own trajectory row (P2e-2, P4-Q5a)
# block (c)'s quarter labels (P2e-2: short, so a series' exact name fits a 35-character header beside them)
TRAJ_LABELS = ("latest", "−1 qtr", "−2 qtrs", "−3 qtrs")
KEY_CHANGE_HEADER = "Key: change vs previous quarter"


def _traj_header(stem: str, label: str, short_label: str = "") -> str:
    """'<series>, <label>' — never cut: a header that would pass MAX_HEADER takes the short label, else fails."""
    h = f"{stem}, {label}"
    if len(h) > MAX_HEADER and short_label:
        h = f"{stem}, {short_label}"
    assert len(h) <= MAX_HEADER, h
    return h
# the short header of every (e) column (≤35 characters); a column not listed gets an automatic short header
E_SHORT = {
    "FDV RETIREMENT RATE (tokens)": "Retirement rate, % of FDV supply",
    "Circulating retirement rate ($)": "Retirement rate ($), % of mkt cap",
    "FDV retirement rate ($)": "Retirement rate ($), % of FDV",
    "Materiality": "Materiality",
    "Buyback status": "Buyback status",
    "Programmed?": "Programmed (contract-enforced)?",      # R44 B10-header (Jake 2026-12-08): the answer is yes / no
    "Buyback destination": "Buyback destination",
    "Destination split (share burned)": "Share of buyback burned",
    "Share applied to this window": "Revenue share applied, 90 days",
    "Status of that window's split": "Status of that share",
    "Current documented share": "Current documented share",
    "Per-product split": "Per-product split",
    "Fees Q0 ($)": "Fees, last 90 days",
    "Implied buyback Q0 ($)": "Implied buyback, last 90 days",
    "Price — 90d average ($)": "Price, 90-day average",
    "Implied buyback Q0 (tokens)": "Implied buyback, 90 days (tokens)",
    "Supply figure complete?": "Supply figure complete?",
    "BUYBACK AS % OF SUPPLY (annualised, implied)": "Implied buyback, % of supply a year",
    "Actual buyback Q0 (tokens)": "Actual buyback, 90 days (tokens)",
    "Actual buyback Q0 BURNED (tokens)": "Bought back and burned (tokens)",
    "Actual buyback Q0 HELD (tokens)": "Bought back and held (tokens)",
    "Actual buyback Q0 DISTRIBUTED": "Bought back, paid to stakers",
    "Actual buyback as % of supply (annualised)": "Retired, % of supply a year",
    "Implied − actual ($)": "Implied minus actual buyback ($)",
    "Net absorption Q0 (tokens)": "Net absorption, 90 days (tokens)",
    "Net absorption, implied basis (tokens)": "Net absorption, implied (tokens)",
    "Unlock dilution, annualised % of free float": "Unlocks, % of free float a year",
    "TOTAL DILUTION = emissions + unlocks": "Total dilution, % of float a year",
    "Net absorption incl. unlocks Q0 (tokens)": "Net absorption incl. unlocks",
    "RETIREMENT ÷ DILUTION (x)": "Retired ÷ (emissions + unlocks)",
    "Emissions — the rate IN FORCE": "Emissions in force, a year (tokens)",
    "RETIREMENT ÷ DILUTION at the emission rate IN FORCE": "Retired ÷ dilution, rate in force",
    "Implied SKY purchased, both legs ($)": "Implied purchases, both legs ($)",
    "Implied BURN ($)": "Implied burn ($)",
    "Implied burn (tokens)": "Implied burn (tokens)",
    "Implied burn − ACTUAL burn (tokens)": "Implied minus actual burn (tokens)",
    "Coverage ratio = actual buyback ÷ revenue": "Buyback ÷ revenue (x)",
    "Fees ÷ FDV (annualised)": "Fees ÷ FDV, a year",
    "Tokens locked (ve)": "Tokens locked or staked",
    "Lock rate = locked inside circulating": "Lock rate, % of circulating",
    "Tokens locked — cross-check (protocol dashboard)": "Tokens locked, protocol dashboard",
    "Lock: contract vs dashboard divergence": "Locked: chain vs dashboard gap",
    "Average lock duration (days)": "Average lock duration (days)",
    "3-MONTH T-BILL": "3-month T-bill",
    "Spread over the 3-month T-bill: Total yield — non-stakers": "Non-stakers' yield minus T-bill",
    "Spread over the 3-month T-bill": "Staking yield minus T-bill",
    "Sky Savings Rate": "Sky Savings Rate",
    "  of which BOUGHT on-chain (DEX fills; Q0": "Of which bought on-chain, 90 days",
    "  of which BOUGHT on-chain — FULL HISTORY": "Of which bought on-chain, all time",
    "PROTOCOL STAKING YIELD ($)": "Staking yield ($)",
    "VOTER APR ON VOTING POWER": "Voter APR on voting power",
    "Staking APR as the protocol publishes it": "Staking APR, as published",
    "Share of staker distributions to VIRTUAL": "Share paid to virtual balances",
    "PENDLE still in the OLD vePENDLE": "Still in old vePENDLE (tokens)",
    "sPENDLE + old vePENDLE (tokens)": "sPENDLE + old vePENDLE (tokens)",
    "Destination effect on float": "Effect on float",
    "Buyback to LOCKED supply": "Buyback to locked supply",
    "Buyback to YIELD PAYOUT": "Buyback paid out as yield",
    "Reserve balance — cross-check": "Reserve balance, dashboard",
    "Contract vs dashboard divergence": "Reserve: chain vs dashboard gap",
    "Umbrella staked $ (Aave only)": "Umbrella staked (Aave, $)",
    "Buyback % supply at Q1": "Implied buyback %, 3 months ago",
    "Buyback % supply at Q2": "Implied buyback %, 6 months ago",
    "Buyback % supply at Q3": "Implied buyback %, 9 months ago",
    "Circulating supply (used, tokens)": "Circulating supply",
    "VALIDATOR STAKING YIELD": "Validator yield",
    "Validator yield — caveat": "Validator yield caveat",
    "Validator yield GROSS of commission": "Validator yield, gross",
    "Consensus part": "Consensus part of yield",
    "Execution part": "Execution part of yield",
    "Issuance ÷ protocol maximum": "Issuance ÷ protocol maximum",
    "Settlement volume: last date of the NRR inputs": "Settlement inputs: last date",
    "NRR ON SETTLEMENT VOLUME — FULL YEAR": "NRR on settlement, full year",
    "Trading throughput, trailing 365d": "Trading throughput, 365 days",
    "NRR HEADROOM (trading throughput)": "NRR headroom (throughput)",
    "Which NRR is meaningful here": "Which NRR is meaningful",
    "Transactions Q0": "Transactions, last 90 days",
    "Fee per transaction — what it divides": "Fee per transaction: basis",
    "Active addresses (latest, low weight)": "Active addresses",
    "RWA on chain": "RWA on chain",
    "Issuance as % of supply (annualised)": "Issuance, % of supply a year",
    "Staked tokens (locked_tokens)": "Staked tokens",
    "Staking rate = staked inside circulating": "Staking rate",
    "NET ISSUANCE AFTER BURN Q0 (tokens)": "Net issuance after burn (tokens)",
    "Gross issuance Q0 ($": "Gross issuance, 90 days ($)",      # PR1B.3: each day's issuance × that day's price
    "FEES ÷ ISSUANCE (x) — key ratio": "Fees ÷ issuance (x)",
    "FREE FLOAT (tokens)": "Free float (tokens)",      # R20: the one series, on A1, A2 and A3
    "Materiality ": "Materiality",
    "Customer revenue Q0 ($)": "Customer revenue, 90 days",
    "  of which payments collected at the fee aggregator": "Of which aggregator payments",
    "  of which Direct Requests": "Of which Direct Requests",
    "  of which CCIP 1.2/1.5 fees": "Of which CCIP fees",
    "  of which VRF v2.5 payments": "Of which VRF payments",
    "  of which Automation v2.3 premium": "Of which Automation premium",
    "  Customer revenue — not measured": "Customer revenue not measured",
    "  Reserve inflow ÷ payments collected": "Reserve inflow ÷ aggregator",
    "  Emissions basis — what feeds": "Emissions basis",
    "  of which checker-node rewards": "Of which checker-node rewards",
    "  of which cloud host": "Of which cloud host rewards",
    "  of which edge rewards": "Of which edge rewards",
    "  Emissions RELEASED, % of circulating": "Emissions released, % a year",
    "  Emissions EARNED (incl. vesting)": "Emissions earned, % a year",
    "CUSTOMER REVENUE PER TOKEN EMITTED": "Revenue per token emitted ($)",
    "Supplier earnings from emissions": "Supplier earnings: emissions ($)",
    "Supplier earnings from customers": "Supplier earnings: customers ($)",
    "Customer share of supplier earnings": "Customer share of earnings",
    "Publisher Conviction": "Publisher Conviction ($)",
    "Staked tokens (float metric, not demand)": "Staked tokens",
    "Issuance basis for the crossover": "Issuance basis",
    "Release ÷ burn (x)": "Burn ÷ release (x), inverse shown",
    "Q0 WINDOW CAVEAT": "90-day window caveat",
    # PR1.S8 (Jake 2026-11-05): A4's figures are issuance − burn on its basis, NOT the net supply change (which is the
    # circulating change, Summary's) — named for what they are; the number carries " burn only" / " issuance − burn"
    "ISSUANCE − BURN Q0 (tokens)": "Issuance − burn, 90 days",
    "ISSUANCE − BURN, annualised % of circulating": "Issuance − burn, % a year",
    "Burn execution": "Burn execution",
    "Burn status": "Burn status",
    "Documented share burned (config)": "Share burned, of revenue or fees",
    "Gross burn Q0 ($": "Gross burn, 90 days ($)",      # PR1B.3: each day's burn × that day's price
    "GROSS ISSUANCE Q0 (tokens)": "Gross issuance, 90 days (tokens)",
    "Pool release Q0 (tokens)": "Pool release, 90 days (tokens)",
    "Net mint Q0 (SELF-REPORTED by the protocol)": "Net mint, self-reported",
    "Self-reported figure preferred?": "Self-reported figure preferred?",
    "Derived issuance − burn": "Derived issuance − burn",
    "Self-reported − derived": "Self-reported minus derived",
    "Issuance − burn ($": "Issuance − burn ($)",      # PR1B.3: each day at that day's price
    "Cumulative burn ÷ max supply": "Cumulative burn ÷ max supply",
    "Burn split Q0 (tokens)": "Burn split (tokens)",
    "Burn split — by source": "Burn split by source",
    "One-off burn Q0..Y1": "One-off burns, 12 months (tokens)",
    "One-off burn events": "One-off burn events",
    "Treasury governance could redeploy ($, spot)": "Treasury can redeploy ($)",
    "Implied burn Q0 (tokens)": "Implied burn, 90 days (tokens)",
    "Actual − implied burn (tokens)": "Actual minus implied burn (tokens)",
    "Cross-check: Δ implied circulating supply": "Implied circulating change check",
}
# audit columns the reader shows elsewhere or by another route (P2a B): fixed-window changes (the selector drives
# every growth column) and the quarter columns (block (c) shows the four quarters)
_FIXED_WINDOW = re.compile(r"Δ(30d|3m|6m|9m)$")
_QUARTER_COL = re.compile(r"^(Fees ÷ issuance at|Rev ÷ emission at|Net supply change|Issuance − burn) Q[123]\b")


def short_header(audit_header: str) -> str:
    for k, v in E_SHORT.items():
        if audit_header.startswith(k):
            return v
    h = plain(re.split(r" = | — |\(", audit_header)[0]).strip().rstrip(",")
    h = h[:1].upper() + h[1:].lower() if h.isupper() else h
    return h[:MAX_HEADER].rstrip()


def _trajectory(A: Audit) -> dict:
    """{key "tab|project|id": {"vals": [Q0, Q-1, Q-2, Q-3], "raw" (each quarter as it reads, text included), "why" (the
    row's "Why n/a"), "row", "break", "modelled", "trend", "t12m", "t12m_prev"}}"""
    import sanity                                          # noqa: PLC0415
    if "Trajectory" not in A.wb.sheetnames:
        return {}
    ws = A.wb["Trajectory"]
    hdr = {ws.cell(4, c).value: c for c in range(1, ws.max_column + 1)}
    qc = [hdr.get(q) for q in ("Q0", "Q-1", "Q-2", "Q-3")]

    def raw(r, c):
        if c is None:
            return None
        try:
            return A.X.value("Trajectory", r, c)
        except Exception as e:  # noqa: BLE001 — an unevaluable quarter is no number, said in its reason
            return f"#ERROR {type(e).__name__}"

    def num(v):
        try:
            n = sanity.stated_number(v)
        except Exception:  # noqa: BLE001
            n = None
        return None if n is None else float(n)

    def text(r, h):
        return str(ws.cell(r, hdr[h]).value or "") if hdr.get(h) else ""

    out = {}
    for r in range(5, ws.max_row + 1):
        k = ws.cell(r, 2).value
        if isinstance(k, str) and k.count("|") == 2 and None not in qc:
            qs = [raw(r, c) for c in qc]
            out[k] = {"vals": [num(v) for v in qs], "row": r,
                      # P2e-2: what a quarter the key cannot form reads (its own text), and the row's "Why n/a"
                      "raw": ["" if v is None else str(v) for v in qs], "why": text(r, "Why n/a"),
                      "break": text(r, "Series break (basis change)"),
                      "modelled": text(r, "MODELLED quarters (excluded from any scoring)"),
                      "trend": text(r, "Trend"),
                      "t12m": num(raw(r, hdr.get("T12M"))),
                      "t12m_prev": num(raw(r, hdr.get("T12M a quarter earlier (Q-1..Q-4)"))),
                      # PR1.U10: each quarter cell's own comment, for its "of which one-off" note (U3)
                      "notes": [(ws.cell(r, c).comment.text if ws.cell(r, c).comment is not None else "") for c in qc]}
    return out


PP_FORMAT = '+0.0" pp";-0.0" pp";0.0" pp"'      # PR1B.10c: a change in percentage points (the value is x100)


def period_lumpy_formula(ctx, name: str, metric: str, body: str) -> tuple[str, str]:
    """PR1B.10a (config.LUMPY_SHARE): a selected-period growth of a flow whose window — at a FIXED period (PERIODS) — is
    carried by a few days reads "lumpy" at that period: (the formula wrapped in IF(<days>=N,"lumpy",…) for each such N,
    the note naming each period, its share, days and the % it would read). ('' note: the formula unchanged.)"""
    bw = getattr(ctx, "bw", None)
    s = _series(ctx.groups, name, metric)
    s = s[s.index < pd.Timestamp(ctx.asof).normalize()]
    if bw is None or s.empty or not hasattr(bw, "_lumpy_window"):
        return body, ""
    end = s.index.max()
    hits = []
    for lab, n in PERIODS:
        if not n or n < 2:
            continue
        w1 = (end - pd.Timedelta(days=n), end)
        w0 = (end - pd.Timedelta(days=2 * n), end - pd.Timedelta(days=n))
        got = [g for g in (bw._lumpy_window(s, *w1), bw._lumpy_window(s, *w0)) if g]
        if not got:
            continue
        sh_, k, days, _tot, _n = max(got, key=lambda g: g[0])
        a, b = float(s[(s.index > w1[0]) & (s.index <= w1[1])].sum()), float(s[(s.index > w0[0]) & (s.index <= w0[1])].sum())
        would = f"{a / b - 1:+.1%}" if b else "n/a (the earlier window is 0)"
        hits.append((n, f"{lab}: lumpy ({sh_:.1%} of the window on {k} day{'s' if k > 1 else ''}: {days}) — the growth "
                        f"would read {would}"))
    if not hits:
        return body, ""
    at = ",".join(f"{DAYS_REF}={n}" for n, _t in hits)        # a number only: an n/a the formula reads stands
    body = f'IF(AND(OR({at}),ISNUMBER({body})),"lumpy",{body})'
    spec = ctx.config.LUMPY_SHARE
    return body, (f"LUMPY (PR1B.10a, config.LUMPY_SHARE: {float(spec['share']):.0%} or more of a window on "
                  f"{int(spec['days'])} days or fewer, declared {spec['declared']}) — at these periods the cell reads "
                  f"'lumpy', not a %: " + "; ".join(t for _n, t in hits) + ".")


def _one_off_para(text: str, mark: str = "ONE-OFF IN THIS RATE") -> str:
    """PR1B.1: the "ONE-OFF IN THIS RATE" paragraph of an audit comment ('' when none) — for a reader cell computed from
    an audit cell that carries it (Summary's dilution in tokens a year, a key's quarter change). R42b: `mark` names
    another one-off paragraph (config.ONE_OFF_CELL_NOTE_MARK: the declared sentence)."""
    return next((plain(x) for x in str(text or "").split("\n\n") if mark in x), "")


def period_one_off_note(ctx, name: str, metric: str, days: int | None = None) -> str:
    """PR1B.1 (Jake 2026-11-09: issuance growth of the release said nothing of the 2020 claims): a selected-period growth
    whose series holds a declared one-off says, at the default period (DEFAULT_PERIOD), how much of each window it is and
    what the growth reads without it — computed exactly as the cell's formula (SeriesSheet.flow_growth: the N days to
    the last complete day held against the N days before, every day held). Other periods read it where their windows
    hold its days, said with its dates. '' where the series holds no one-off."""
    bw = getattr(ctx, "bw", None)
    try:
        parts = (bw._one_off_parts(ctx.groups, name) if bw is not None else {}).get(metric) or {}
    except Exception:  # noqa: BLE001 — no parts readable: no note (the cell's own formula stands)
        parts = {}
    if not parts:
        return ""
    n = int(days or dict(PERIODS)[DEFAULT_PERIOD])
    s = _series(ctx.groups, name, metric)
    s = s[s.index < pd.Timestamp(ctx.asof).normalize()]
    days_ = sorted(pd.Timestamp(d) for d in parts)
    what = "; ".join(dict.fromkeys(w for _v, w in parts.values()))
    span = f"{days_[0].date()}..{days_[-1].date()}"
    tot_part = sum(v for v, _w in parts.values())
    head = (f"ONE-OFF IN THIS RATE (P5-1C.B1; PR1B.1) — the series holds a declared one-off: {tot_part:,.0f} on "
            f"{span} ({what}); a period reads it where its windows hold those days.")
    if s.empty:
        return head
    end = s.index.max()
    w1 = pd.date_range(end - pd.Timedelta(days=n - 1), end)
    w0 = pd.date_range(w1[0] - pd.Timedelta(days=n), w1[0] - pd.Timedelta(days=1))
    p1 = sum(v for d, (v, _w) in parts.items() if pd.Timestamp(d) in w1)
    p0 = sum(v for d, (v, _w) in parts.items() if pd.Timestamp(d) in w0)
    if not p1 and not p0:
        return head + f" At the default {DEFAULT_PERIOD} period neither window holds it."
    a, b = float(s.reindex(w1).sum()), float(s.reindex(w0).sum())
    bits = []
    if p1 and a:
        bits.append(f"of which one-off: {p1 / a:.1%} of the latest {n} days ({p1:,.0f} of {a:,.0f})")
    if p0 and b:
        bits.append(f"{p0 / b:.1%} of the {n} days before ({p0:,.0f} of {b:,.0f})")
    out = head + f" At the default {DEFAULT_PERIOD} period: " + "; ".join(bits) + "."
    if s.reindex(w0.append(w1)).notna().all() and b and (b - p0):
        out += (f" Without the one-off the growth reads {(a - p1) / (b - p0) - 1:+.1%} (with it: {a / b - 1:+.1%}, "
                "the one-off kept — values unchanged).")
    return out


def _one_off_of(t: dict | None, i: int) -> str:
    """PR1.U10: the Trajectory quarter cell's "ONE-OFF IN THIS RATE" paragraph (P5-1C.B1 / PR1.U3), '' when none."""
    notes = (t or {}).get("notes") or []
    txt = notes[i] if i < len(notes) else ""
    return next((plain(x) for x in str(txt or "").split("\n\n") if "ONE-OFF IN THIS RATE" in x), "")


def _quarter_change(t: dict | None, asof: pd.Timestamp) -> tuple[str, object, str]:
    """(kind, value, reason) for the change of the latest quarter on the one before — inheriting the state of what it
    compares (P2a A6): a series break inside the two quarters → blocked; a rolling-T12M series → the T12M change; a
    MODELLED quarter → the change, said MODELLED."""
    if not t:
        return "n/a", None, "No row on the Trajectory tab."
    vals, row = t["vals"], t["row"]
    # a series built here, not on the Trajectory tab (A1's key, P2e-2), says its own working and the span its two
    # compared values read (a 1-year change reads a year before each quarter's end)
    where = t.get("where") or f"Working: audit file, Trajectory row {row}."
    if t.get("where") and (vals[0] is None or vals[1] is None):
        return "n/a", None, f"No change: a quarter has no value (its cell says why).\n\n{where}"
    dates =[pd.Timestamp(d) for d in re.findall(r"\b(20\d\d-\d\d-\d\d)\b", t["break"])]
    inside = [d for d in dates if asof - pd.Timedelta(days=int(t.get("span_days") or 180)) < d <= asof]
    if inside:
        return "blocked", None, (f"Blocked: the two quarters compared straddle a series break (a change of measuring "
                                 f"point) on {', '.join(str(d.date()) for d in inside)} — a change across it is not a "
                                 f"change of the business. {plain(t['break'])}\n\n{where}")
    # PR1.S5: the quarter before is a launch or partial quarter — a change from it is no percentage (its label instead)
    why_t = t.get("why")                                   # A1's key carries a reason per quarter (a list): no label
    blk = re.search(r"QoQ: n/a — ([^;]+)", why_t) if isinstance(why_t, str) else None
    if blk:
        return "n/a", None, (f"No change: the quarter before is not a full quarter on this basis — {blk.group(1)}."
                             f"\n\n{where}")
    # PR1B.10a (config.LUMPY_SHARE): the Trajectory tab read the window as lumpy — the code, the % in the comment
    lum = re.search(r"QoQ: (lumpy \([^)]*\)) — would read ([^;]+); (LUMPY[^;]*(?:;[^;]*)?)", why_t) \
        if isinstance(why_t, str) else None
    if lum:
        return "lumpy", None, (f"{lum.group(1)}: the latest quarter against the one before would read "
                               f"{lum.group(2).strip()}. {lum.group(3).strip()}\n\n{where}")
    # PR1.S3 (Jake 2026-11-05): THE SAME BASIS AS THE QUARTERS SHOWN, for a lumpy series too — the latest quarter against
    # the one before. It read the rolling 12-month change silently (Morpho +5.5% where its latest / −1 qtr gave −30.2%;
    # Uniswap A4 +21% where they gave −57%); the trailing-12-month reading stays on the Trend column, said there.
    lumpy = ("\n\nA lumpy series: one quarter against the next swings with the timing of its events — the Trend "
             "column reads its direction on a trailing-12-month basis." if "rolling T12M" in t["trend"] else "")
    q0, q1 = vals[0], vals[1]
    if q0 is None or q1 is None or q1 == 0:
        return "n/a", None, ("No change: " + ("the quarter before is 0" if q1 == 0 else
                                             "a quarter has no value (its cell says why)") + f".\n\n{where}")
    mod = [q for q in ("Q0", "Q-1") if re.search(rf"(?<![\w-]){re.escape(q)}(?![\d])", t["modelled"])]
    note = (f" MODELLED: {', '.join(mod)} is modelled, not measured — the change is shown, not scored." if mod else "")
    # PR1B.10c (config.QOQ_IN_PP): a yield or ratio that can be negative changes in percentage points
    if isinstance(why_t, str) and "QoQ in pp:" in why_t:
        return ("modelled" if mod else "pp"), (q0 - q1) * 100, (
            f"Latest quarter {q0:.2%} against {q1:.2%}: {(q0 - q1) * 100:+.2f} percentage points (a yield or ratio "
            f"that can be negative changes in pp, not %, config.QOQ_IN_PP).{note}{lumpy}\n\n{where}")
    return ("modelled" if mod else "ok"), (q0 - q1) / abs(q1), (f"Latest quarter {q0:,.6g} against {q1:,.6g}.{note}"
                                                                 f"{lumpy}\n\n{where}")


FILL_MODELLED = PatternFill("solid", fgColor="FFE699")


def _zero_supply_key(keys: dict, name: str, arch: int, config) -> tuple | None:
    """R24 (config.ZERO_NEW_SUPPLY): the (arch, value, src, label) _archetype_keys forms on net holder yield for a
    project with a declared zero new supply on its primary A2 / A3 tab, else None."""
    k = keys.get(name)
    if not k or k[0] != arch or arch not in (2, 3) or not config.zero_new_supply(name) or k[2] is None:
        return None
    return k


def _put_key_quarter(sh: Sheet, data: Data, row: int, col: Col, name: str, tab: str, tid: str, i: int,
                     t: dict | None, key_cell, pdays: int) -> str:
    """One quarter of THE KEY ITSELF (P2e-2, block (c)): its number from the key's own trajectory (the latest quarter IS
    the key cell — the same formula, unshifted); a quarter the key cannot form reads the key's own code and reason —
    the key cell's own where the quarter reads as the key cell does, never a substitute series, never 0 for unknown."""
    q = ("Q0", "Q-1", "Q-2", "Q-3")[i]
    span = "the latest quarter" if i == 0 else f"the quarter ending {i * pdays} days before the latest"
    if t is None:
        return put_code(sh, row, col, "n/a", f"No trajectory row for the key ({tid}) — the key's quarters are not "
                                             "formed for this project.")
    v = t["vals"][i]
    a1 = tid == "@a1key"
    if v is not None:
        mod = bool(re.search(rf"(?<![\w-]){re.escape(q)}(?![\d])", t["modelled"]))
        why = (f"{ARCHETYPE_KEYS[1][1]}\n\n{t['why'][i]}." if a1 else "")
        return put_number(sh, data, row, col, name, f"keytraj|{tab}|{tid}|{i}", v, FILL_MODELLED if mod else None,
                          "\n\n".join(x for x in (("MODELLED, not measured." if mod else ""), why, _one_off_of(t, i),
                                                  t["where"] if a1 else f"Working: audit file, Trajectory row "
                                                  f"{t['row']}, {q}.") if x))
    kv = key_cell.value
    said = (t["why"][i] if a1 else plain(t["raw"][i])) or ""
    said = "" if said.startswith("#") else said                # an Excel error (NA() past the history) says nothing
    # the quarter reads as the key cell reads — the latest quarter; or an earlier one the Trajectory tab declares n/a in
    # every quarter by the cell's own declaration (or, for A1, with the very same reason): the key's own code and reason
    same = i == 0 or (a1 and said == t["why"][0]) or (
        not a1 and t["raw"][i] == t["raw"][0] and str(t.get("why") or "").startswith("n/a in every quarter"))
    if same and isinstance(kv, str) and kv in CODES:
        reason = key_cell.comment.text if key_cell.comment is not None else ""
        return put_code(sh, row, col, kv, (f"As the key cell reads, for {span}: " if i else "The key cell itself: ")
                        + reason)
    if a1:
        return put_code(sh, row, col, "n/a", f"No measured key for {span}: {said}.\n\n{t['where']}")
    head = (said if said not in ("", "n/a") else
            "n/a (no figure: an input is not held, or is 0, in that quarter's window)" if said else
            "no value (a window it reads has no counterpart this far back)")
    why = plain(t.get("why") or "")
    until, forms = _key_quarter_until(said, why, i, pdays)
    coord = put_code(sh, row, col, code_of(said) if said else "n/a",
                     f"The key cannot be formed for {span} — its own formula, shifted, reads: {head}."
                     + (f"\n\nThe Trajectory row says: {why}." if why else "")
                     + until
                     + f"\n\nWorking: audit file, Trajectory row {t['row']}, {q}.")
    if forms is not None and sh.ws[coord].value == "blocked":
        # R44 lane PL (Jake 2026-12-08, condition 3): the cell itself carries the date. R44 lane PL2 (Jake 2026-12-08,
        # item 2): on every project, not Plume's alone (config.KEY_QUARTER_BLOCKED_DATED is gone)
        sh.ws[coord].value = f"{BLOCKED_UNTIL}{forms.date()}"
    return coord


# R44 lane PL: the code "blocked" with the day it clears — the code is "blocked"
BLOCKED_UNTIL = "blocked until "
_YOUNGEST_INPUT = re.compile(r"HISTORY [A-Z-]+(?: \([^)]*\))?: (\w+) from (\d{4}-\d{2}-\d{2})")


def _key_quarter_until(said: str, why: str, i: int, pdays: int) -> tuple:
    """R44 lane PL (Jake 2026-12-08: Plume's −1/−2/−3 qtr key cells read 'blocked' with no date): a past quarter blocked
    by unequal coverage because its youngest input starts inside the window says until when — the as-of from which the
    whole window lies on that input's held days (window start = as-of − (i + 1) × period + 1). The day is computed from
    the Trajectory row's own 'HISTORY …: <series> from <first day>' (build_workbook._history_class); nothing is said
    where that day is already passed (a hole inside the window blocks, not the series' start). Returns (the comment's
    line, the day) — ("", None) where nothing is said."""
    if i == 0 or code_of(said) != "blocked" or "unequal coverage" not in str(said):
        return "", None
    m = _YOUNGEST_INPUT.search(why or "")
    asof = _BUILD_ASOF.get("day")
    if not m or asof is None:
        return "", None
    first = pd.Timestamp(m.group(2))
    forms = first + pd.Timedelta(days=(i + 1) * pdays - 1)
    if forms <= pd.Timestamp(asof).normalize():
        return "", None
    return (f"\n\nUntil when: {m.group(1)} is held from {first.date()}, after this quarter's window opens. The window "
            f"({pdays} days, ending {i * pdays} days before the latest) lies wholly on its held days from the as-of "
            f"{forms.date()}: the quarter forms then, if the series is still read to that day."), forms


def _write_arch_tab(sh: Sheet, ctx: Ctx, spec: TabSpec) -> None:
    A, data, config = ctx.A, ctx.data, ctx.config
    ws, tab, rtab = sh.ws, AUDIT_TAB[spec.tab], spec.tab       # R45: the audit sheet, the reader tab
    pmap = {p["name"]: p for p in ctx.projects}
    names = [n for n in A.rows(tab) if n in pmap] if tab in A.wb.sheetnames else []
    if not names:
        ws.cell(1, 1, f"{spec.title} — no project in scope").font = F_TITLE
        return
    audit_cols = A.cols(tab)
    used: set = set()
    cols: list = [Col("Project", "The project.", FMT_TOK, "", "", 0, 16), Col("Token", "The token's symbol.", FMT_TOK,
                                                                                  "", "", 0, 8)]
    how: list = [None, None]

    def add(col: Col, h):
        cols.append(col)
        how.append(h)

    def audit_col(prefix: str):
        c = A.col(tab, prefix)
        if c is not None:
            used.add(c)
        return c

    # (a) key and rank
    if spec.key[0] == "a1":
        add(Col(spec.key_header, ARCHETYPE_KEYS[1][1], FMT_PCT, "(a) Rank key", "computed from the stored "
                "trailing-365-day settlement volume and circulating supply", 0, 13), ("a1key",))
    else:
        kc = audit_col(spec.key[1])
        kh = A.header(tab, kc) if kc else spec.key[1]
        add(Col(spec.key_header, ARCHETYPE_KEYS[spec.arch][1], FMT_X, "(a) Rank key", f"{tab}, {kh}", 0, 17,
                audit=(tab, kh), family="buyback" if spec.arch == 3 else ""), ("audit", kc))
    add(Col(spec.rank_header, "Position by the rank key, higher first, among the projects whose PRIMARY archetype this "
            "is — the same rank as Summary. No measured key reads 'unranked' and sorts last; a project whose primary "
            "archetype is another reads 'secondary' (its key shown for comparison, ranked under its primary) and sorts "
            "below; a parked project reads 'parked' and is outside the ranks.", FMT_RANK, "(a) Rank key",
            "computed (the ranking Summary shows)", 0, 12), ("rank",))
    for extra in spec.a_extra:
        if extra[0] == "dilution":
            dc, dn = audit_col(extra[1]), audit_col(extra[2])
            add(Col("Retired ÷ (emissions + unlocks)", "Retired buyback (burned + HELD) against emissions AND unlocks "
                    "(at the rate in force where one is declared) — a supply figure beside the key; burned buyback "
                    "only (P4-Q5a). Not the rank key (R20: revenue sent to holders ÷ value of new supply).", FMT_X,
                    "(a) Rank key", f"{tab}, RETIREMENT ÷ DILUTION (at the rate in force where declared)", 0, 13,
                    audit=(tab, extra[1]), family="buyback"), ("dilution", dc, dn))
        elif extra[0] == "six":
            add(Col("6 months on 6 (interim)", "INTERIM — 6 months on 6 months, not the 1-year rule, NOT RANKED: "
                    "settlement volume per circulating token over the last 182 days against the 182 days before, as a "
                    "change (the ratio of the two annualised levels; not compounded to a year). Near and Ethereum "
                    "only, only while the chain's 1-year key cannot form and only when both halves hold every day; "
                    "dropped per chain on the day its 1-year rule forms.", FMT_PCT, "(a) Rank key",
                    "computed from the stored daily settlement volume and circulating supply", 0, 13), ("six",))
        elif extra[0] == "interim":
            ic = audit_col(extra[1])
            ih = A.header(tab, ic) if ic else extra[1]
            add(Col("Fees ÷ issuance, Q0 (interim)", "INTERIM, not the rank key: fees ÷ gross issuance over the last 90 "
                    "days, shown beside the rank key while settlement per token, 1-year change forms for one project at "
                    "most. The rank key changes only on Jake's go-ahead.", FMT_X, "(a) Rank key", f"{tab}, {ih}", 0, 13,
                    audit=(tab, ih)), ("interim", ic))
    if spec.arch == 4:
        audit_col("Release ÷ burn (x)")              # its reciprocal IS the key for a pre-minted supply (header comment)
    # (b) valuation
    for sheet, prefix, short, fam in spec.valuation:
        h = _src_header(A, sheet or tab, prefix)
        if sheet is None:
            c = audit_col(prefix)
            if c is None:
                continue
            fmt = FMT_PRICE if prefix.startswith("Price") else reader_format(A.wb[tab].cell(5, c).number_format)
            add(Col(short, h, fmt, "(b) Valuation", f"{tab}, {h}", 0, 12, audit=(tab, h), family=fam), ("audit", c))
        else:
            c = A.col(sheet, prefix)
            if c is None:
                continue
            fmt = reader_format(A.wb[sheet].cell(5, c).number_format)
            add(Col(short, h, fmt, "(b) Valuation", f"{sheet}, {h}", 0, 12, audit=(sheet, h), family=fam),
                ("other", (sheet, prefix)))
    # (c) the last four quarters and the change — THE KEY ITSELF FIRST (P2e-2: the same formula and basis as the key
    # cell, its latest quarter IS the key cell), then the tab's other series, each header saying what it is
    pdays = int(config.TRAJECTORY["period_days"])
    for is_key, (tid, stem, tfmt, tdef) in ((True, spec.key_traj), (False, spec.traj)):
        a1 = tid == "@a1key"
        for i, lab in enumerate(TRAJ_LABELS):
            when = (f"measured at the settlement series' last date{f' minus {i * pdays} days' if i else ''} (the key's "
                    "own function, its end moved back)" if a1 else
                    f"for the {pdays} days ending {i * pdays} days before the as-of date (Trajectory tab, the same "
                    "formula on each shifted quarter)")
            add(Col(_traj_header(stem, lab), f"{tdef}, {when}." + (" A quarter the key cannot form reads the key's own "
                                                                  "code and reason." if is_key else ""),
                    tfmt, "(c) Trajectory", "computed from the stored trailing-365-day settlement volume and "
                    "circulating supply" if a1 else f"Trajectory tab, {tid}", 0, 11),
                ("keytraj" if is_key else "traj", tid, i))
        kt = None if a1 or not is_key or how[2][1] is None else A.header(tab, how[2][1] + 1)
        add(Col(KEY_CHANGE_HEADER if is_key else _traj_header(stem, "qtr change", "change"),
                ("The rank key's " if is_key else f"{stem}: its ") + "quarter-on-quarter change: (latest quarter − the "
                "quarter before) ÷ |the quarter before|; ▲ up from +1%, ► within ±1%, ▼ down. A change across a series "
                "break reads 'blocked'; a change from a launch or partial quarter reads n/a with its label; a lumpy "
                "series is compared on the same quarters (its Trend reads the trailing 12 months); a MODELLED quarter "
                "is said so.", FMT_PCT, "(c) Trajectory", "computed from the key's quarters" if a1 else
                f"computed from the Trajectory tab, {tid}", 0, 11,
                audit=(tab, kt) if kt and kt.startswith(f"Trend — {tid} ") else None), ("trend", tid))
    # (d) drivers
    for d in spec.drivers:
        if d[0] == "@growth":
            add(Col(d[2][:MAX_HEADER], f"{d[2]}: the change of the stored daily series over the period chosen in "
                    "Summary!B2 (custom: the days in Summary!D2). Flows: the period's sum against the same number of "
                    "days before; stocks: the last value against the value that many days earlier.", FMT_PCT,
                    "(d) Drivers", "computed from the stored daily series", 0, 12), ("growth", d[1], d[3]))
            continue
        if d[0] == "@issuance":
            ci, cr = audit_col("GROSS ISSUANCE Q0 (tokens)"), audit_col("Pool release Q0 (tokens)")
            cu = A.col(tab, "UNLOCK DILUTION Q0 (tokens)")     # read, not consumed: its own column stays
            add(Col(d[2], "GROSS ISSUANCE over the last 90 days, or — for a pre-minted supply — the POOL RELEASE "
                    "(released from pre-minted pools, not minted), or the RELEASES INTO CIRCULATING where the key "
                    "divides by them (Uniswap): always on the basis the key uses.", FMT_TOK, "(d) Drivers",
                    f"{tab}, GROSS ISSUANCE Q0, Pool release Q0 or UNLOCK DILUTION Q0", 0, 13,
                    audit=(tab, A.header(tab, ci)) if ci else None), ("issuance", ci, cr, cu))
            continue
        sheet, prefix, short, fam = d
        if sheet is None:
            c = audit_col(prefix)
            if c is None:
                continue
            h = A.header(tab, c)
            add(Col(short, h, reader_format(A.wb[tab].cell(5, c).number_format), "(d) Drivers", f"{tab}, {h}", 0, 13,
                    audit=(tab, h), family=fam), ("audit", c))
        else:
            c = A.col(sheet, prefix)
            if c is None:
                continue
            h = A.header(sheet, c)
            add(Col(short, h, reader_format(A.wb[sheet].cell(5, c).number_format), "(d) Drivers", f"{sheet}, {h}", 0,
                    13, audit=(sheet, h), family=fam), ("other", (sheet, prefix)))
    # (e) everything else: audit order, collapsed, in four groups by axis
    note_c, flag_c = A.col(tab, "Notes"), A.col(tab, "Data flags")
    used |= {1, 2, note_c, flag_c}
    traj_of = {}
    for h, c in audit_cols.items():
        if h.startswith("Trend — "):
            m = re.match(r"Trend — (\S+)", h)
            traj_of[c] = m.group(1) if m else ""
    axis_label = {"CAPTURE": "(e) More: capture", "ALIGNMENT": "(e) More: supply and dilution",
                  "BUSINESS": "(e) More: business", "CONTEXT": "(e) More: context"}
    buckets: dict = {k: [] for k in axis_label}
    for h, c in sorted(audit_cols.items(), key=lambda kv: kv[1]):
        if (c in used or h.startswith("Detail — ") or c in traj_of or _FIXED_WINDOW.search(h)
                or _QUARTER_COL.search(h)):
            continue
        axis = str(A.wb[tab].cell(3, c).value or "CONTEXT")
        axis = axis if axis in axis_label else "CONTEXT"
        lab = axis_label[axis]
        fmt = reader_format(A.wb[tab].cell(5, c).number_format)
        is_text = A.wb[tab].cell(5, c).number_format == "@" or "status" in h.lower() or h.endswith("?") \
            or h.startswith(("Which ", "Issuance basis", "Fee per transaction — what", "Settlement volume: last date",
                             "  Emissions basis", "  Customer revenue — not measured", "Burn split — by source",
                             "One-off burn events", "Burn execution", "Q0 WINDOW CAVEAT", "Validator yield — caveat"))
        buckets[axis].append((Col(short_header(h), h, TEXT_FMT if is_text else fmt, lab, f"{tab}, {h}", 1, 13,
                                  audit=(tab, h), is_text=is_text), ("text" if is_text else "audit", c)))
        nxt = c + 1
        if nxt in traj_of:
            tid2 = traj_of[nxt]
            buckets[axis].append((Col(TREND_SHORT.get(tid2, "Quarter change")[:MAX_HEADER], f"The quarter-on-quarter "
                                      f"change of the column to the left: (latest quarter − the quarter before) ÷ "
                                      f"|the quarter before| (Trajectory, {tid2}); ▲ up from +1%, ► within ±1%, ▼ "
                                      "down. A change across a series break reads 'blocked'.", FMT_PCT, lab,
                                      f"Trajectory tab, {tid2}", 1, 11, audit=(tab, A.header(tab, nxt))),
                                  ("trend", tid2)))
    for axis in axis_label:
        for col, h in buckets[axis]:
            add(col, h)
    # P3-6: a column that belongs to one project's mechanism is written exactly as before (the same writers, in the same
    # order, so `_data` and every formula are unchanged) but placed at the right of the tab, then lifted out to the
    # Project notes tab (_lift_notes) — the columns that stay keep their letters
    moved = _note_cols(rtab, cols, how)
    moved_ids = {id(c) for c, _o in moved}
    # R45 B7 (Jake 2026-12-09): after Project and Token the category's KEY COLUMNS show, in the order of
    # config.CATEGORY_PAGES. Every other column sits in a closed column group: blocks (a) to (d) at outline level 1,
    # the (e) blocks at level 2 inside it. Only places change. `cols` and `how` keep the build order, so every writer
    # below finds its column as before; a cell is placed through sh.cols.
    keycols = category_key_cols(config, spec.arch, cols, moved_ids)
    key_ids = {id(c) for c in keycols}
    for c in cols[2:]:
        c.group = 0 if id(c) in key_ids else 2 if c.block.startswith("(e)") else 1
    for c in keycols:
        c.width = max(c.width, KEY_TEXT_WIDTH if c.is_text else KEY_COL_WIDTH)
    sh.cols = (cols[:2] + keycols + [c for c in cols[2:] if id(c) not in moved_ids and id(c) not in key_ids]
               + [c for c, _o in moved])
    ws.cell(1, 1, rtab).font = F_TITLE
    _look_for_box(ws, config, spec.arch, 2 + len(keycols))
    ws.cell(3, 1, CATEGORY_HINT).font = F_SUB
    write_headers(sh)
    for i, c in enumerate(sh.cols[2:], start=3):           # a header of numbers stands over them, on the right
        if not c.is_text:
            ws.cell(4, i).alignment = Alignment(wrap_text=True, vertical="top", horizontal="right")
    traj = _trajectory(A)
    a1traj = ({n: settlement_key_trajectory(ctx.groups, n, ctx.asof, pdays) for n in names}
              if spec.key_traj and spec.key_traj[0] == "@a1key" else {})

    def tget(name, tid):
        return a1traj.get(name) if tid == "@a1key" else traj.get(f"{tab[:2]}|{name}|{tid}")
    keyvals = {}
    for n in names:
        if parked_reason(n):
            continue
        if spec.key[0] == "a1":
            keyvals[n] = settlement_key(ctx.groups, n)[0]
        else:
            kc = how[2][1]
            r = A.row(tab, n)
            keyvals[n] = key_number(A.at(tab, r, kc)) if (r and kc) else None
    # P2e-1: rank ONLY the projects whose primary archetype this is, by the ranking Summary shows; a secondary member
    # keeps its key (code "secondary" in the rank column) and sorts below the primaries; parked last
    keys = ctx.keys if ctx.keys is not None else _archetype_keys(A, ctx.groups, ctx.projects, config, ctx.bw)
    primary = [x for x in _arch_ranking(keys, spec.arch) if x[0] in keyvals]
    secondary = [(n, None, v) for n, _rk, v in _rank_rows({n: v for n, v in keyvals.items()
                                                           if keys.get(n, (None,))[0] != spec.arch})]
    # R45 B7: the category's own projects first (a parked one last among them), then the divider row, then the
    # projects that also have this mechanism and are ranked under another category
    parked_all = sorted(n for n in names if parked_reason(n))
    parked_main = [n for n in parked_all if _primary(pmap[n]) == spec.arch]
    main = primary + [(n, None, None) for n in parked_main]
    also = secondary + [(n, None, None) for n in parked_all if n not in parked_main]
    # R45b (Jake 2026-12-10, decision 5): the projects not yet frozen go into a closed row group below the rest, under
    # their own divider, as on All projects. Only the order of rows changes: every value, rank included, is as built.
    frozen = set(getattr(config, "FROZEN_PROJECTS", {}) or {})
    prov = [x for x in main + also if x[0] not in frozen] if frozen else []
    main = [x for x in main if x not in prov]
    also = [x for x in also if x not in prov]
    order = main + also + prov
    row_of, at = {}, 5
    for x in main:
        row_of[x[0]], at = at, at + 1
    divider = at if also else None
    if divider:
        ws.cell(divider, 1, ALSO_HAS_DIVIDER).font = F_BOLD
        at += 1
    for x in also:
        row_of[x[0]], at = at, at + 1
    if prov:
        ws.cell(at, 1, PROVISIONAL_LABEL + f" ({len(prov)} projects; open the group at the left to see them)"
                ).font = F_BOLD
        at += 1
        for x in prov:
            row_of[x[0]], at = at, at + 1
            ws.row_dimensions[row_of[x[0]]].outlineLevel = 1
            ws.row_dimensions[row_of[x[0]]].hidden = True
        ws.sheet_properties.outlinePr.summaryBelow = False  # the divider above is the group's summary row
    is_secondary = {n for n, _rk, _v in secondary}
    trend_cols, period_cols = [], []
    status_rows: list = []                                              # R20: (row, project) — the status labels
    held = sum(1 for v in keyvals.values() if v is not None)            # projects on this tab holding the rank key
    ranked = sum(1 for _n, rk, _v in primary if rk is not None)
    for i, (name, rank, kv) in enumerate(order):
        row = row_of[name]
        p = pmap[name]
        parked = bool(parked_reason(name))
        sh.value_rows.append(row)
        r_a = A.row(tab, name)
        notes = [audit_notes(A.at(tab, r_a, c).text) for c in (note_c, flag_c) if c]
        if parked:
            notes.insert(0, parked_reason(name))
        put_text(sh, row, cols[0], name, "\n\n".join(n for n in notes if n), bold=True)
        put_text(sh, row, cols[1], p.get("symbol") or "—")
        status_rows.append((row, name))
        for j, (col, h) in enumerate(zip(cols, how)):
            if h is None:
                continue
            kind = h[0]
            zkey = _zero_supply_key(keys, name, spec.arch, ctx.config)
            if j == 2 and kind == "audit" and zkey is not None:
                # R24 gate fix: a declared zero new supply — the rank key cell reads what the rank is formed on (net
                # holder yield, labelled, as on Summary), never the empty ratio column's "by design"
                ctx.record(zkey[2], rtab, put_src(sh, data, row, col, p, zkey[2], extra=zkey[3] + "."), name)
                continue
            if kind == "keytraj" and zkey is not None:
                if h[2] == 0:
                    put_src(sh, data, row, col, p, zkey[2], extra=f"The key cell itself: {zkey[3]}.")
                else:
                    put_code(sh, row, col, "by design", f"{zkey[3]}: the ratio's quarters are not formed (its "
                             "earlier quarters are net holder yield's, on the Trajectory tab's CP rows).")
                continue
            if kind == "audit" and h[1] and (name, A.header(tab, h[1])) in READER_NOT_BUILT:
                # R45b: the audit cell is kept as it is; the reader shows "not built yet" with the reason
                src = A.at(tab, r_a, h[1])
                put_code(sh, row, col, "not wired", READER_NOT_BUILT[(name, src.header)] + f"\n\nWorking: {src.where}.")
                continue
            if kind == "audit":
                src = A.at(tab, r_a, h[1]) if h[1] else None
                extra = _premint_note(p, src) if src is not None and "ISSUANCE − BURN" in src.header.upper() else ""
                cell = put_src(sh, data, row, col, p, src, extra=extra)
                ctx.record(src, rtab, cell, name)
            elif kind == "six":
                iv, ihow = interim_key(ctx.groups, name)
                if iv is not None:
                    put_number(sh, data, row, col, name, "a1six", iv, None,
                               f"INTERIM — {config.A1_INTERIM_KEY['label']}. Settlement volume per circulating "
                               f"token, {ihow}. Shown only while the 1-year key cannot form.\n\nWorking: computed "
                               f"here from the stored daily settlement series and {name}|circulating_supply_used.")
                elif name in config.A1_INTERIM_KEY["projects"] and not ihow.startswith("dropped"):
                    put_code(sh, row, col, "n/a", f"The interim 6-on-6 figure is not formed: {ihow}. It is never "
                                                  "filled or estimated.")
                else:
                    put_code(sh, row, col, "by design", f"Interim column — {ihow}.")
            elif kind == "interim":
                src = A.at(tab, r_a, h[1]) if h[1] else None
                cell = put_src(sh, data, row, col, p, src, extra=(
                    f"INTERIM — not the rank key and not ranked. {held} of {len(names)} projects on this tab hold the "
                    f"rank key ({spec.key_header.lower()}) on this build; this column is shown until more do. The rank "
                    "key changes only on Jake's go-ahead."))
                ctx.record(src, rtab, cell, name)
            elif kind == "a1key":
                v, why = settlement_key(ctx.groups, name)
                if v is not None:
                    put_number(sh, data, row, col, name, "a1key", v, None, f"{ARCHETYPE_KEYS[1][1]}\n\n{why}.\n\n"
                               f"Working: audit file, Data rows {name}|settlement_volume_365d_usd and "
                               f"{name}|circulating_supply_used.")
                else:
                    put_code(sh, row, col, "n/a", f"No measured key: {why}.")
            elif kind == "inverse":
                src = A.at(tab, r_a, h[1])
                if src.num is not None and src.num != 0:
                    put_number(sh, data, row, col, name, f"inv|{tab}|{src.coord}", 1.0 / src.num, src.fill,
                               f"1 ÷ release ÷ burn {src.num:,.6g} — the reciprocal, so higher is better.\n\nWorking: "
                               f"{src.where}.")
                else:
                    put_src(sh, data, row, col, p, src, "No burn ÷ release: " + ("the release ÷ burn is 0"
                                                                                 if src.num == 0 else "not formed"))
            elif kind == "text":
                src = A.at(tab, r_a, h[1])
                put_text(sh, row, col, plain(src.text)[:120] if src.text else "—",
                         _code_reason(src) if src.text and len(plain(src.text)) > 120
                         else _with_lead(f"Working: {src.where}.", col, name))
            elif kind == "rank":
                if parked:
                    put_code(sh, row, col, "parked", _parked_rank_note(name))
                elif name in is_secondary:
                    put_code(sh, row, col, "secondary", _secondary_note(name, keys))
                elif rank is not None:
                    put_number(sh, data, row, col, name, f"rank|{tab}", rank, None,
                               f"{rank} of {ranked} ranked in {ARCHETYPE_NAMES[spec.arch]} by "
                               f"{spec.key_header.lower()} — the projects whose primary archetype this is; the same "
                               f"rank as Summary.{_tie_note(name, primary)}\n\nWorking: computed from the archetype "
                               "key (the ranking Summary shows).")
                elif FLOWS_BLOCK in str((keys.get(name) or (0, 0, 0, ""))[3]):
                    put_code(sh, row, col, "unranked", f"Unranked, sorted last — {keys[name][3]}")
                else:
                    put_code(sh, row, col, "unranked", f"Unranked, sorted last: no measured {spec.key_header.lower()} "
                             "— the key cell's comment says why.")
            elif kind == "dilution":
                use = h[2] if (name in config.CURRENT_EMISSION_RATE and h[2]) else h[1]
                src = A.at(tab, r_a, use) if use else None
                ctx.record(src, rtab, put_src(sh, data, row, col, p, src), name)
            elif kind == "other":
                src = A.cell(h[1][0], h[1][1], name)
                cell = put_src(sh, data, row, col, p, src,
                               extra=_payout_note(p, src, A.cell(CP_TAB, "Payout ratio — gross", name))
                               if col.header == "Payout ratio" else "")
                ctx.record(src, rtab, cell, name)
            elif kind == "issuance":
                # PR1.S9 (Jake 2026-11-05, U2: Uniswap read 0 here while its key divides by a 17.30M release): the
                # series the key divides by (config.crossover_issuance_metric)
                basis = config.crossover_issuance_metric(name)
                c_use = {"pool_release_tokens": h[2], "unlock_release_tokens": h[3]}.get(basis) or h[1]
                src = A.at(tab, r_a, c_use) if c_use else None
                opt_c = (getattr(config, "OPTION_C_ISSUANCE", {}).get(name) or {}).get("metric")
                if opt_c and basis == opt_c:
                    # R7D.A1 (the s9 contradiction: Hyperliquid read "0 — fixed supply" here beside a key dividing by
                    # option C's issuance): the key's own denominator — option C's issuance over the window, read from
                    # the Data tab's row (no audit column holds it)
                    dr = A.data_row(f"{name}|{opt_c}")
                    dc = next((c for hh, c in A._cols["Data"].items() if str(hh or "").startswith("Q0 (")), None)
                    src = A.at("Data", dr, dc) if dr and dc else None
                    c_use = None
                put_src(sh, data, row, col, p, src, extra=(
                    "Option C (P5-1.5): the issuance the key divides by is shown — the issuer's releases + the staking "
                    "reward (issuance_option_c_tokens), not minted supply." if (opt_c and basis == opt_c) else
                    "A pre-minted supply: the pool release is shown (released from pre-minted pools, not minted)."
                    if c_use == h[2] else
                    "A pre-minted supply that mints nothing: the releases into circulating the key divides by are shown "
                    "(unlock_release_tokens, not minted)." if c_use == h[3] and c_use != h[1] else ""))
            elif kind == "growth":
                metric = {"@fees": config.fees_headline_metric(name), "@revenue": _revenue_metric(config, name),
                          "@burn": config.a4_burn_metric(name), "@issuance": config.crossover_issuance_metric(name)
                          }.get(h[1], h[1])
                _period_formula_cell(sh, ctx, row, col, name, metric, h[2], col.header.split(",")[0].lower(),
                                     extra=period_one_off_note(ctx, name, metric) if h[2] == "flow" else "")
                period_cols.append(_idx(sh, col))
            elif kind == "keytraj":
                _put_key_quarter(sh, data, row, col, name, tab, h[1], h[2], tget(name, h[1]),
                                 sh.ws.cell(row, _idx(sh, cols[2])), pdays)
            elif kind == "traj":
                t = traj.get(f"{tab[:2]}|{name}|{h[1]}")
                v = t["vals"][h[2]] if t else None
                if v is not None:
                    q = ("Q0", "Q-1", "Q-2", "Q-3")[h[2]]
                    mod = bool(t and re.search(rf"(?<![\w-]){re.escape(q)}(?![\d])", t["modelled"]))
                    oo = _one_off_of(t, h[2])
                    put_number(sh, data, row, col, name, f"traj|{tab}|{h[1]}|{h[2]}", v,
                               FILL_MODELLED if mod else None,
                               ("MODELLED, not measured.\n\n" if mod else "") + (f"{oo}\n\n" if oo else "")
                               + f"Working: audit file, Trajectory row {t['row']}.")
                else:
                    said = plain(t["raw"][h[2]]) if t else ""
                    said = "" if said.startswith("#") else said
                    put_code(sh, row, col, code_of(said) if said else "n/a",
                             "No value for this quarter on the Trajectory tab"
                             + (f" (row {t['row']}): " + (said or plain(t["break"] or "a quarter not held")) if t else
                                " (no row).") + ".")
            elif kind == "trend":
                t = tget(name, h[1])
                k2, v, why = _quarter_change(t, ctx.asof)
                # PR1B.1: a change that reads a quarter holding a one-off says so (each quarter's own note)
                oo = [f"{q}: " + x.split(" — ", 1)[-1].replace("this cell reads", "that quarter reads")
                      for q, x in (("Q0", _one_off_of(t, 0)), ("Q-1", _one_off_of(t, 1))) if x]
                if oo:
                    why = "\n\n".join((why, "The change reads quarters that hold a one-off: " + " | ".join(oo)))
                if k2 in ("ok", "modelled", "t12m", "pp"):
                    put_number(sh, data, row, col, name, f"qchg|{tab}|{h[1]}", v,
                               FILL_MODELLED if k2 == "modelled" else None, why)
                    if k2 == "pp" or "QoQ in pp:" in str((t or {}).get("why") or ""):
                        sh.ws.cell(row, _idx(sh, col)).number_format = PP_FORMAT     # PR1B.10c
                    trend_cols.append(_idx(sh, col))
                else:
                    put_code(sh, row, col, k2, why)
        if parked:                          # P2e-5: one code on a parked row — the rank block reads "parked"
            for col, h in zip(cols, how):   # and so do the key's own quarters (P2e-2) and their change
                if col.block == "(a) Rank key" or (h or ("",))[0] == "keytraj" or col.header == KEY_CHANGE_HEADER:
                    park_cell(sh, f"{col.letter}{row}", name)
            grey_row(sh, row)
    for srow, sname in status_rows:          # R20 (config.ARCHETYPE_STATUS): "0.0x — paused" beside the key and rank
        if not parked_reason(sname):
            status_label_cells(sh, srow, cols[2], cols[3], sname, spec.arch)
    kept = len(sh.cols) - len(moved)
    if moved:
        _lift_notes(sh, ctx, rtab, moved, kept, set(trend_cols), set(period_cols))
    last = max(row_of.values(), default=4)
    for c in keycols:                                      # a number that carries words (" issuance − burn") gets room
        i = _idx(sh, c)
        words = max((len(w) for r in sh.value_rows for w in _FORMAT_WORDS.findall(ws.cell(r, i).number_format or "")
                     if " — " not in w and " ·" not in w), default=0)      # a status goes to the hover
        if words > 4:
            ws.column_dimensions[get_column_letter(i)].width = max(c.width, round(8 + 0.95 * words, 1))
    for c in sorted(c for c in set(trend_cols) if c <= kept):
        L = get_column_letter(c)
        icon_arrows(ws, f"{L}5:{L}{last}")
    for c in sorted(c for c in set(period_cols) if c <= kept):
        L = get_column_letter(c)
        code_style(ws, f"{L}5:{L}{last}")
    ws.sheet_properties.outlinePr.summaryRight = False


def _cell_count(sh: Sheet, v, sign: int) -> None:
    """Count a value cell as the writers count it: a formula or number, a code, else a text."""
    if isinstance(v, (int, float)) or (isinstance(v, str) and v.startswith("=")):
        sh.numbers += sign
    elif isinstance(v, str) and v in CODES:
        sh.codes += sign
    elif v is not None:
        sh.texts += sign


def _lift_notes(sh: Sheet, ctx, tab: str, moved: list, kept: int, trend_cols: set, period_cols: set) -> None:
    """P3-6: lift the moved columns (the last len(moved) of the tab, written as every other column) off the archetype
    tab. The owning project's cell — value or formula, number format, font, fill, alignment, comment — is kept for the
    Project notes tab (ctx.notes); a headline read there follows it; the other rows' cells go with the column."""
    ws = sh.ws
    rows = {ws.cell(r, 1).value: r for r in sh.value_rows}
    lifted = {}
    for k, (col, owner) in enumerate(moved):
        ci = kept + 1 + k
        r = rows.get(owner)
        snap = None
        if r is not None:
            c = ws.cell(r, ci)
            snap = {"value": c.value, "number_format": c.number_format, "font": copy(c.font), "fill": copy(c.fill),
                    "alignment": copy(c.alignment),
                    "comment": (c.comment.text, c.comment.width, c.comment.height) if c.comment else None}
        cf = "arrows" if ci in trend_cols else "code_style" if ci in period_cols else ""
        entry = {"tab": tab, "col": col, "owner": owner, "cell": snap, "cf": cf, "headlines": [],
                 "coord": f"{get_column_letter(ci)}{r}" if r is not None else None}
        ctx.notes.append(entry)
        lifted[get_column_letter(ci)] = entry
        for r2 in sh.value_rows:
            _cell_count(sh, ws.cell(r2, ci).value, -1)
    for key, (s, cell) in list(HEADLINE_LOCATIONS.items()):
        e = lifted.get(re.match(r"[A-Z]+", cell).group(0)) if s == tab else None
        if e is None:
            continue
        del HEADLINE_LOCATIONS[key]                        # read on the audit file — or at its Project notes cell
        if cell == e["coord"]:
            e["headlines"].append(key)
    ws.delete_cols(kept + 1, len(moved))
    for L in lifted:
        if L in ws.column_dimensions:
            del ws.column_dimensions[L]
    sh.cols = sh.cols[:kept]


TREND_SHORT = {
    "a3_circ_retirement": "Quarter change: retirement rate",
    "a3_fdv_retirement": "Quarter change: FDV retirement",
    "a3_implied_buyback_pct": "Quarter change: implied buyback",
    "a3_retired_tokens": "Quarter change: retired tokens",
    "a3_actual_buyback_pct": "Quarter change: retired %",
    "a3_net_absorption": "Quarter change: net absorption",
    "a3_retire_vs_dilution": "Quarter change: retired ÷ dilution",
    "a3_retire_vs_dilution_now": "Quarter change: at rate in force",
    "a3_protocol_yield": "Quarter change: staking yield",
    "a3_buyback_locked": "Quarter change: buyback locked",
    # R45 B7: the seven columns that all read "Quarter change" on A1, A2 and A4. A header that repeats is frozen under
    # its column number, so it could not move. Each now says what it is the change of (r45_rename_b7.json maps them).
    "a1_net_issuance": "Quarter change: net issuance",
    "a1_throughput_volume": "Quarter change: trading throughput",
    "a1_nrr_throughput_headroom": "Quarter change: NRR headroom",
    "a2_rev_per_token": "Quarter change: revenue per token",
    "a2_free_float": "Quarter change: free float",
    "a4_net_change": "Quarter change: issuance − burn",
    "a4_net_change_pct": "Quarter change: issuance − burn %",
}


def _src_header(A: Audit, sheet: str, prefix: str) -> str:
    c = A.col(sheet, prefix)
    return A.header(sheet, c) if c else prefix


# ---------------------------------------------------------------------------------------------- Comparison
BUYING_PRESSURE_SHORT = "Buying pressure on float, % a year"     # P4-Q5c: the A3 tab and Comparison
BUYING_PRESSURE_DEF = ("Revenue-funded buying, held or paid out to stakers or customers, in tokens a year, ÷ the free "
                       "float — the demand side of net float pressure (R21). A burned buyback is a burn (its own "
                       "column), never buying; a buyback funded by the treasury or emissions is not in it.")
COMPARISON_COLS = (
    # (key, header, source (sheet, prefix) | "@...", format, definition, family)
    ("hvy", "Holder value yield", (CP_TAB, "HOLDER VALUE YIELD"), FMT_PCT,
     "Revenue-funded value to holders a year (retired + distributed + liquid voter bribes) ÷ the average market cap over the same days.", "buyback"),
    # R20: the two nets, each beside its two sides on the same base
    ("dil_mc", "Dilution, % of market cap", (CP_TAB, "DILUTION, % OF MARKET CAP"), FMT_PCT,
     "Every outflow a year at each day's price ÷ the average market cap over the same days — the term net holder yield "
     "subtracts.", ""),
    ("nhy", "Net holder yield", (CP_TAB, "NET HOLDER YIELD"), FMT_PCT,
     "Holder value yield − dilution, both as % of market cap: every outflow a year at each day's price ÷ the average "
     "market cap over the same days. The sort key of this tab.", ""),
    ("nfp", "Net float pressure", (CP_TAB, "NET FLOAT PRESSURE"), FMT_PCT,
     "Revenue-funded buying + burns − new supply − bought tokens returned to the float, all as % of the free float a "
     "year (R21). Above 0 the free float shrinks.", ""),
    # R21 (Jake 2026-11-25): the burns, a named supply-reduction line of net float pressure — never buying
    ("burns", "Burns on float, % a year", (CP_TAB, "BURNS ON FLOAT"), FMT_PCT,
     "Every burn, whatever its source (from float, staked or treasury — the CP memo gives the split), in tokens a year "
     "÷ the free float.", ""),
    ("ret", "Returned to float, % a year", (CP_TAB, "BOUGHT TOKENS RETURNED TO THE FLOAT"), FMT_PCT,
     "Bought-back tokens paid out liquid, sold or transferred out of the holding wallet, in tokens a year ÷ the free "
     "float — a supply line of net float pressure.", ""),
    ("buy_press", BUYING_PRESSURE_SHORT, (CP_TAB, "BUYING PRESSURE ON FLOAT"), FMT_PCT, BUYING_PRESSURE_DEF, "buyback"),
    ("dil", "Total dilution, % of float", (CP_TAB, "TOTAL DILUTION = outflows a+b+c+d+e+f (annualised) ÷ free float"),
     FMT_PCT, "Every outflow a year (security emissions, incentives, grants, unlocks) ÷ the free float — the supply "
     "side of net float pressure.", ""),
    ("payout", "Payout ratio", (CP_TAB, "Payout ratio — the project's own net basis"), FMT_X,
     "Credited holder value ÷ revenue on the project's own revenue basis, in x (1.0x = the whole revenue credited).",
     "buyback"),
    ("subsidy", "Subsidy cover (x)", (CP_TAB, "SUBSIDY COVER"), FMT_X,
     "Revenue ÷ the $ of supply-side incentives, per covered day: above 1.0x the business pays for its incentives. "
     "Each day's incentive tokens are valued at that day's price, as Summary's rank key for an A2 project values its "
     "emissions (customer revenue ÷ emissions $ at each day's price) — but it is NOT Summary's rank key: the tokens or "
     "the dating can differ; a cell's comment gives both and why they differ.",
     ""),
    ("leak", "Leakage (ii)", (CP_TAB, "LEAKAGE (ii)"), FMT_PCT,
     "Incentive spend not returned as revenue = max(0, 1 − subsidy cover). A proposed definition.", ""),
    ("fees_fdv", "Fees ÷ FDV, a year", ("Master", "Fees ÷ FDV (annualised)"), FMT_PCT,
     "Fees over the last 90 days, annualised, ÷ fully diluted value.", ""),
    ("rev_mcap", "Revenue ÷ market cap, a year", "@rev_mcap", FMT_PCT,
     "Protocol revenue, annualised (Summary's figure) ÷ market cap.", ""),
    # PR1.S13 (Jake 2026-11-05): the three revenue lines and the holder share (config.REVENUE_LINE_DEFS), from CP
    ("rl_fees", "Fees (S13), 90 days", (CP_TAB, "FEES Q0 ($) — S13"), FMT_USD,
     "FEES: all fees paid by users of the protocol over the last 90 days. 'not yet split' until the project's own "
     "round.", ""),
    ("rl_rev", "Revenue (S13), 90 days", (CP_TAB, "REVENUE Q0 ($) — S13"), FMT_USD,
     "REVENUE, the headline line: fees minus the cost of delivering them (payments to liquidity providers, suppliers "
     "or validators; not operating expenses), last 90 days. 'not yet split' until the project's own round.", ""),
    ("rl_hrev", "Holder revenue (S13), 90 days", (CP_TAB, "HOLDER REVENUE Q0 ($) — S13"), FMT_USD,
     "HOLDER REVENUE: the part of revenue that reaches token holders (burns, buybacks, distributions to stakers or "
     "lockers), last 90 days. 'not yet split' until the project's own round.", ""),
    ("rl_share", "Holder share (S13)", (CP_TAB, "HOLDER SHARE = holder revenue"), FMT_PCT,
     "HOLDER SHARE: holder revenue ÷ revenue, per covered day. 'not yet split' until the project's own round.", ""),
    ("lock", "Lock rate, % of circulating", (CP_TAB, "Holding demand — lock rate"), FMT_PCT,
     "Tokens staked or locked inside the circulating supply ÷ circulating supply.", "staking"),
    ("stake_tbill", "Staking yield minus T-bill", "@stake_tbill", FMT_PCT,
     "The staker's yield (the validator yield for an A1 chain, the protocol's token yield otherwise) minus the "
     "3-month T-bill.", "staking"),
    ("insider", "Insider share of stake", (CP_TAB, "Insider share of staked / locked supply"), FMT_PCT,
     "Insider-held tokens' share of the staked or locked supply.", ""),
)


A2_KEY_HEAD = "Customer revenue ÷ emissions value (x)"


def subsidy_vs_key_note(config, name: str, sub: Src | None, key: Src | None) -> str:
    """P5-1C.C5 (Jake 2026-11-04: Morpho read 17.60 here and 16.95 as its A2 key on Summary): why an A2 project's subsidy
    cover is not its rank key, with both figures. Same numerator (customer revenue per covered day). Since PR1B.3 (lead
    2026-11-09) both value tokens at each day's price; where (b) is the key's own emissions_tokens the tokens are the
    same too, and what is left is how a dated row meets its price: the key prices a weekly or monthly emissions row at
    that period's mean price (emissions_day_priced_usd), this column at the row's own day's price (outflow (b) $), each
    over its own covered days. '' where either figure is not a number."""
    if sub is None or key is None or sub.num is None or key.num is None or not key.num:
        return ""
    b = tuple(config.outflow_metrics(name, "b"))
    s = (f"NOT THE A2 RANK KEY: {name}'s key on Summary reads {key.num:,.2f}x (customer revenue ÷ emissions $); this "
         f"column reads {sub.num:,.2f}x. Same numerator (customer revenue, per covered day). ")
    if b == ("emissions_tokens",):
        r = sub.num / key.num
        s += ("Same tokens (emissions_tokens, outflow (b)) and both at each day's price (PR1B.3); "
              f"{sub.num:,.2f} ÷ {key.num:,.2f} = {r:.3f}. What differs is how a dated row meets its price: the key "
              "prices a weekly or monthly emissions row at THAT PERIOD's mean price (the Emissions Q0 $ column), this "
              "column at the row's own day's price (outflow (b) $), each over its own covered days; a row with no "
              "price is left out of both.")
    else:
        s += (f"Different tokens: the key divides by emissions_tokens, this column by outflow (b) = "
              f"{', '.join(b) or 'none'}; both at each day's price.")
    return s


def _write_comparison(sh: Sheet, ctx: Ctx, keys: dict) -> None:
    A, data = ctx.A, ctx.data
    ws = sh.ws
    cols = [Col("Project", "The project.", FMT_TOK, "", "", 0, 16), Col("Token", "The token's symbol.", FMT_TOK, "",
                                                                         "", 0, 8),
            Col("Primary archetype", "The archetype the project is ranked under on Summary.", TEXT_FMT, "", "", 0, 18,
                is_text=True)]
    spec = {}
    for k, h, src, fmt, d, fam in COMPARISON_COLS:
        col = Col(h, d, fmt, "Holders" if k in ("hvy", "dil", "dil_mc", "nhy", "nfp", "payout", "buy_press", "burns",
                                                "ret") else "Subsidy and value"
                  if k in ("subsidy", "leak", "fees_fdv", "rev_mcap") else "Revenue lines" if k.startswith("rl_")
                  else "Holding", (
                      f"{src[0]}, {_src_header(A, src[0], src[1])}" if isinstance(src, tuple) else "computed"), 0, 12,
                  audit=(src[0], _src_header(A, src[0], src[1])) if isinstance(src, tuple) else None, family=fam)
        cols.append(col)
        spec[k] = (col, src)
    sh.cols = cols
    ws.cell(1, 1, "Comparison — every project on one row, on figures that mean the same for each, sorted by net holder "
            "yield").font = F_TITLE
    _selector(ws)                                          # R45: the period picker lives here (a detail page)
    # R45b lane R: "Only like-for-like figures." left the line: the sentence before it already says so, and the line
    # ran past the page's last column
    ws.cell(2, 6, "Parked projects are shown greyed at the bottom. Hover a header for its "
            "definition, a cell for its source. The columns moved from the old Summary are in the closed group on the "
            "right: click + above the columns.").font = F_SUB
    write_headers(sh)
    nhy = {p["name"]: (A.cell(CP_TAB, "NET HOLDER YIELD", p["name"]) or Src("", "")).num for p in ctx.projects}
    live = [p for p in ctx.projects if not parked_reason(p["name"])]
    order = sorted([p for p in live if nhy[p["name"]] is not None], key=lambda p: -nhy[p["name"]]) + \
        sorted([p for p in live if nhy[p["name"]] is None], key=lambda p: p["name"]) + \
        sorted([p for p in ctx.projects if parked_reason(p["name"])], key=lambda p: p["name"])
    for i, p in enumerate(order):
        row, name = 5 + i, p["name"]
        sh.value_rows.append(row)
        put_text(sh, row, cols[0], name, parked_reason(name), bold=True)
        put_text(sh, row, cols[1], p.get("symbol") or "—")
        arch = _primary(p)
        put_text(sh, row, cols[2], ARCHETYPE_NAMES.get(arch, "none"))
        for k, (col, src) in spec.items():
            if isinstance(src, tuple):
                s = A.cell(src[0], src[1], name)
                extra = _payout_note(p, s, A.cell(CP_TAB, "Payout ratio — gross", name)) if k == "payout" else \
                    subsidy_vs_key_note(ctx.config, name, s, A.cell(AUDIT_A2, A2_KEY_HEAD, name)) if k == "subsidy" else ""
                cell = put_src(sh, data, row, col, p, s, extra=extra)
                ctx.record(s, COMPARISON, cell, name)
            elif src == "@rev_mcap":
                rv, mc = data.value(name, "rev_ann"), A.cell("Master", "Market cap ($)", name)
                if isinstance(rv, (int, float)) and mc is not None and mc.num:
                    rr, rm = data.ref(name, "rev_ann"), data.put(name, "mcap", mc.num)
                    put_formula(sh, row, col, f"={rr}/{rm}", None, f"Revenue, annualised {rv:,.0f} ÷ market cap "
                                f"{mc.num:,.0f}.\n\nWorking: Summary's revenue (audit file, Master, Revenue Q0 and its "
                                f"Data coverage); {mc.where}.")
                else:
                    pend = ctx.config.SERIES_PENDING.get((name, "revenue_usd"))   # R38b: its clear-by date
                    put_code(sh, row, col, "n/a", (f"{pend}\n\n" if pend and not isinstance(rv, (int, float)) else "")
                             + "No annualised revenue or no market cap for this project (see Summary).")
            elif src == "@stake_tbill":
                head = ("Spread over the 3-month T-bill: Staker yield — validator" if arch == 1 else
                        "Spread over the 3-month T-bill: Staker yield — protocol, tokens")
                s = A.cell(CP_TAB, head, name)
                put_src(sh, data, row, col, p, s, extra="The validator yield's spread (an A1 chain)." if arch == 1
                        else "The protocol's token staking yield's spread.")
        if parked_reason(name):
            grey_row(sh, row)


# ---------------------------------------------------------------------------------------------- Business
def _write_business(sh: Sheet, ctx: Ctx) -> None:
    A, data, config = ctx.A, ctx.data, ctx.config
    ws = sh.ws
    C = {k: Col(*v) for k, v in {
        "project": ("Project", "The project.", FMT_TOK, "", "", 0, 16),
        "arch": ("Primary archetype", "The archetype the project is ranked under on Summary.", TEXT_FMT, "", "", 0, 16),
        "fees": ("Fees, last 90 days", "Fees over the last 90 days (Master's fees column).", FMT_USD, "Income",
                 "Master, Fees Q0 ($)", 0, 12),
        "rev": ("Protocol revenue, last 90 days", "Protocol revenue over the last 90 days (the series Summary's "
                "protocol revenue reads; its comment names it).", FMT_USD,
                "Income", "Master, Revenue Q0 ($)", 0, 12),
        "rev_ann": (REV_HEADER, "Protocol revenue over the last 90 days × 365 ÷ the days the series covers (as on "
                    "Summary).", FMT_USD, "Income", "Master, Revenue Q0 and Data coverage", 0, 12),
        # PR1.U1 (Jake 2026-11-05): the latest 30 days against the prior 30 — what the Highlights caveat quotes
        "rev30": (REV30_HEADER, "Protocol revenue over the latest 30 days ÷ the 30 days before − 1, each window "
                  "complete (30 of 30 days held), else n/a.", FMT_PCT, "Income",
                  "audit file, Data: the revenue series' 'Now' (30-day sum) and 'Prior 30d'", 0, 12),
        "burn30": (BURN30_HEADER, "Tokens burned over the latest 30 days ÷ the 30 days before − 1 (the A1 / A4 burn "
                   "series), each window complete, else n/a; 'by design' where nothing is burned.", FMT_PCT, "Income",
                   "audit file, Data: the burn series' 'Now' (30-day sum) and 'Prior 30d'", 0, 12),
        # PR1.S13 (Jake 2026-11-05): the third revenue line and the holder share beside fees and revenue
        "hrev": ("Holder revenue (S13), 90 days", "HOLDER REVENUE: the part of revenue that reaches token holders "
                 "(burns, buybacks, distributions to stakers or lockers) over the last 90 days. 'not yet split' until "
                 "the project's own round.", FMT_USD, "Income", "CP Comparability, HOLDER REVENUE Q0 ($) — S13", 0, 12),
        "hshare": ("Holder share (S13)", "HOLDER SHARE: holder revenue ÷ revenue, per covered day. 'not yet split' "
                   "until the project's own round.", FMT_PCT, "Income", "CP Comparability, HOLDER SHARE", 0, 10),
        "growth": ("Revenue growth, selected period", "Revenue over the selected period ÷ the same number of days before "
                   "− 1, every day held.", FMT_PCT, "Income", "computed from the stored daily revenue series", 0, 12),
        "tvl": ("TVL", "Chain TVL for an A1 chain, protocol TVL otherwise (Master's TVL column).", FMT_USD, "Assets",
                "Master, TVL ($)", 0, 12),
        "tvl_g": ("TVL change, selected period", "TVL on the last day held ÷ TVL the selected number of days before − "
                  "1, nominal (US dollars).", FMT_PCT, "Assets", "computed from the stored daily TVL series", 0, 12),
        "tvl_sw": (TVL_SW_HEADER, "For a protocol: the change of its TVL over the selected period with every token "
                   "valued at the price it had on the FIRST day of the window — Σ amount at the end × start price ÷ Σ "
                   "amount at the start × start price − 1 (DefiLlama's token amounts and USD values), so a price move "
                   "cancels and only deposits and withdrawals count. A token with no price on the start day is left "
                   f"out; under {TVL_CP_COVERAGE_FLOOR:.0%} of the TVL priced the cell is n/a. For a chain: 'by "
                   "design'.", FMT_PCT, "Assets", "computed from the stored start-of-window price ratio and its "
                   "coverage", 0, 13),
        "tvl_cp": ("TVL change at constant prices", "For a protocol: the change of its TVL at CONSTANT PRICES (each "
                   "token's quantity at fixed prices, DefiLlama's token quantities), so a rising token price cannot "
                   "pass for growth. For a chain: 'by design' — chains stay in US dollars and the price change is the "
                   "price-effect line.", FMT_PCT, "Assets", "computed from the stored constant-price TVL series", 0,
                   13),
        "price": ("Price change, selected period", "The token's price change over the selected period — for a chain, the "
                  "price-effect line beside its US-dollar figures.", FMT_PCT, "Assets",
                  "computed from the stored daily price series", 0, 12),
        "unit": ("Unit of demand", "The project's own unit of demand (transactions, settlement, supply units, loans) — "
                 "the series its CP 'BUSINESS 1' slot reads.", TEXT_FMT, "Demand", "CP Comparability, Business 1 — "
                 "series, unit, source", 0, 28),
        "unit_v": ("Unit of demand, value", "The unit of demand: a stock now, or a flow over the last 90 days "
                   "annualised over its covered days.", FMT_TOK, "Demand", "CP Comparability, BUSINESS 1", 0, 13),
        "rev_unit": ("Revenue per unit of demand", "Revenue, annualised ÷ the unit of demand's value.", FMT_PRICE,
                     "Demand", "computed: Business revenue annualised ÷ CP BUSINESS 1", 0, 12),
    }.items()}
    C["arch"].is_text = C["unit"].is_text = True
    C["fees"].audit, C["rev"].audit = ("Master", "Fees Q0 ($)"), ("Master", "Revenue Q0 ($)")
    sh.cols = list(C.values())
    ws.cell(1, 1, "Business — what each project earns and the demand behind it").font = F_TITLE
    ws.cell(2, 1, "Growth columns follow the period chosen on Summary (B2). Protocols' TVL is also shown at constant "
            "prices; chains stay in US dollars beside their price change.").font = F_SUB
    write_headers(sh)
    order = sorted(ctx.projects, key=lambda p: (bool(parked_reason(p["name"])), _primary(p), p["name"]))
    period_cols = [C["growth"], C["tvl_g"], C["tvl_sw"], C["tvl_cp"], C["price"]]
    for i, p in enumerate(order):
        row, name = 5 + i, p["name"]
        sh.value_rows.append(row)
        put_text(sh, row, C["project"], name, parked_reason(name), bold=True)
        put_text(sh, row, C["arch"], ARCHETYPE_NAMES.get(_primary(p), "none"))
        for k, head in (("fees", "Fees Q0 ($)"), ("rev", "Revenue Q0 ($)"), ("tvl", "TVL ($)")):
            s = A.cell("Master", head, name)
            cell = put_src(sh, data, row, C[k], p, s)
            ctx.record(s, BUSINESS, cell, name)
        for k, head in (("hrev", "HOLDER REVENUE Q0 ($) — S13"), ("hshare", "HOLDER SHARE = holder revenue")):
            s = A.cell(CP_TAB, head, name)                # PR1.S13: the third line and the holder share, from CP
            cell = put_src(sh, data, row, C[k], p, s)
            ctx.record(s, BUSINESS, cell, name)
        _thirty_day_change(sh, ctx, row, C["rev30"], p, _revenue_metric(config, name), "revenue", lumpy=True)
        bm = config.a1_burn_metric(name)
        if bm in config.metrics_for_project(p):
            # R45d item 4 (Jake 2026-12-10: "Lumpy rule on burn growth: yes, the same rule as the 30-day revenue change")
            _thirty_day_change(sh, ctx, row, C["burn30"], p, bm, "burn", lumpy=True)
        else:
            put_code(sh, row, C["burn30"], "by design", f"No burn series applies to {name} ({bm} is not one of its "
                     "metrics).")
        rv = data.value(name, "rev_ann")
        if isinstance(rv, (int, float)):
            tl = config.revenue_tier_label(name, "Revenue Q0 ($)")      # PR1.S13: which revenue line it is
            coord = put_formula(sh, row, C["rev_ann"], f"={data.ref(name, 'rev_ann')}", None,
                                (f"{tl[1]}\n\n" if tl else "") + f"Revenue over the last 90 days × 365 ÷ covered days "
                                f"= {rv:,.0f} (as on Summary).\n\nWorking: audit file, Master, Revenue Q0 ($) and its "
                                "Data coverage.")
            _tier_suffix(sh, coord, tl)
        else:
            s = A.cell("Master", "Revenue Q0 ($)", name)
            put_src(sh, data, row, C["rev_ann"], p, s, "No annualised revenue: the 90-day revenue is not a number")
        _period_formula_cell(sh, ctx, row, C["growth"], name, _revenue_metric(config, name), "flow", "revenue")
        _period_formula_cell(sh, ctx, row, C["tvl_g"], name, _tvl_metric(p), "stock", "TVL")
        _window_start_tvl_cell(sh, ctx, row, C["tvl_sw"], p)
        if _tvl_metric(p) == "tvl_usd":                  # R42: a chain's TVL (the column's own series), as Master
            put_code(sh, row, C["tvl_cp"], "by design", "A chain: its figures stay in US dollars (no constant-price "
                     "basis is built for a chain's TVL); the price change beside it is the price-effect line.")
        elif "protocol_tvl_constant_price_usd" in config.metrics_for_project(p):
            _period_formula_cell(sh, ctx, row, C["tvl_cp"], name, "protocol_tvl_constant_price_usd", "stock",
                                 "TVL at constant prices")
        elif name in getattr(config, "TVL_BREAKDOWN_UNPUBLISHED", {}):      # PR1B.11: a source limit, dated
            put_code(sh, row, C["tvl_cp"], "n/a", f"No constant-price TVL: {config.TVL_BREAKDOWN_UNPUBLISHED[name]}.")
        else:
            put_code(sh, row, C["tvl_cp"], "not wired", f"No constant-price TVL series is wired for {name}.")
        _period_formula_cell(sh, ctx, row, C["price"], name, "price_usd", "stock", "price")
        ut = A.cell(CP_TAB, "Business 1 — series, unit, source", name)
        put_text(sh, row, C["unit"], _unit_text(config, ut.text) if ut is not None and ut.text else "—",
                 ((plain(ut.text) or f"No unit of demand is declared for {name} on the audit file's CP tab "
                   "(Business 1).") + f"\n\nWorking: {ut.where}.") if ut is not None else "No CP row.")
        uv = A.cell(CP_TAB, "BUSINESS 1 — core usage", name)
        put_src(sh, data, row, C["unit_v"], p, uv)
        if isinstance(rv, (int, float)) and uv is not None and uv.num:
            ru = data.put(name, "unit_v", uv.num)
            put_formula(sh, row, C["rev_unit"], f"={data.ref(name, 'rev_ann')}/{ru}", uv.fill,
                        f"Revenue, annualised {rv:,.0f} ÷ {uv.num:,.6g}.\n\nWorking: {uv.where}; Master, Revenue Q0.")
        else:
            put_code(sh, row, C["rev_unit"], "n/a", "No revenue per unit: " + (
                "no annualised revenue" if not isinstance(rv, (int, float)) else "no unit-of-demand value") + ".")
        if parked_reason(name):
            grey_row(sh, row)
    last = 4 + len(order)
    for col in period_cols:
        code_style(ws, f"{col.letter}5:{col.letter}{last}")


NOTES_HEADERS = (("Project and column", "A project's name (its block), then each column that belongs to that project's "
                  "own mechanism — the column's header on the archetype tab it came from. Hover a column's name for "
                  "its full definition and source.", 36),
                 ("Value", "The project's cell, moved from the archetype tab unchanged: the same formula on the same "
                  "source, number format, fill (confidence) and comment — or the same code with its reason.", 16),
                 ("Definition", "What the column measures (the first sentence of its definition) and the tab it was "
                  "on.", 90))


def _short_definition(col: Col, tabs: list) -> str:
    d = plain(col.definition).strip() or col.header
    first = d
    for m in re.finditer(r"(?<=[.;])\s(?=[A-Z])", d):      # not inside "(incl. vesting"
        if d[:m.start()].count("(") == d[:m.start()].count(")"):
            first = d[:m.start()]                          # R45b lane R: never inside brackets ("÷ the same; MEV …)")
            break
    first = first.rstrip(".; ")
    if len(first) > 200:
        first = first[:197].rstrip() + "…"
    return f"{first}. Moved from {' and '.join(tabs)}."


TEXT_NOTE_ONE_OFF = "One-off in outflow (e): the airdrop distributor's claims"
TEXT_NOTE_NHY_WITHOUT = "Net holder yield without the distributor (a note, never ranked)"


def _pct_text(x: float) -> str:
    return f"{x * 100:,.2f}%".replace("-", "−")


def _project_text_notes(ctx: Ctx) -> dict:
    """P5-1.7 (Jake 2026-11-04): Project notes rows that are TEXT a project's one-off needs — {project: [(label, text,
    definition)]}. For a declared one-off (config.ONE_OFF_DILUTION_NOTES): the note the CP cells carry, and net holder
    yield WITHOUT the one-off holder, worked out from the same CP cells (NET HOLDER YIELD + Outflow (x) $ a year ÷ Market
    cap) and written as text — so it is never a number a rank or a total can read. An input that is not a number is
    named instead."""
    out: dict = {}
    names = {p["name"] for p in ctx.projects}
    for name, spec in ctx.config.ONE_OFF_DILUTION_NOTES.items():
        if name not in names:
            continue
        p = ctx.p(name)
        c = spec["category"]
        note = ctx.bw.one_off_dilution_note(p)
        nhy = ctx.A.cell(CP_TAB, "NET HOLDER YIELD", name)
        eusd = ctx.A.cell(CP_TAB, f"Outflow ({c})", name)
        mcap = ctx.A.cell(CP_TAB, "Market cap ($)", name)
        missing = [lab for lab, src in (("net holder yield", nhy), (f"Outflow ({c}) $ a year", eusd),
                                         ("market cap", mcap)) if src is None or src.num is None]
        if mcap is not None and mcap.num is not None and mcap.num <= 0:
            missing.append("a market cap above 0")
        if missing:
            nhy_text = ("Not worked out: " + ", ".join(missing) + " is not a number on the CP tab for "
                        f"{name} this build (CP Comparability) — no estimate is given.")
        else:
            without = nhy.num + eusd.num / mcap.num
            nhy_text = (f"{_pct_text(without)} — net holder yield {_pct_text(nhy.num)} with the outflow ({c}) of "
                        f"${eusd.num:,.0f} a year added back over market cap ${mcap.num:,.0f} (CP Comparability). "
                        "The ranked net holder yield stays the one with the claims counted.")
        out[name] = [(TEXT_NOTE_ONE_OFF, note,
                      "A one-off release in a dilution leg: still counted as dilution; why the window's amount cannot "
                      "repeat at that scale (P5-1.7)."),
                     (TEXT_NOTE_NHY_WITHOUT, nhy_text,
                      f"Net holder yield with outflow ({c}) left out: net holder yield + outflow ({c}) $ a year ÷ market "
                      "cap, from the CP tab's own cells. A note only — never in a ranked or numeric cell (P5-1.7).")]
    return out


def _write_project_notes(ws, ctx: Ctx) -> Sheet:
    """P3-6: the Project notes tab — one block per project: a project row, then one row per column that belongs to that
    project's own mechanism (PROJECT_NOTE_COLUMNS): label | value | short definition. The value is the cell the archetype
    tab wrote (_lift_notes), unchanged. A column on two tabs with one source (the Sky Savings Rate) is one row; both
    audit columns map to it. Returns the tab's Sheet: its cols are the moved columns, each `letter` its value cell."""
    sh = Sheet(ws)
    pmap = {p["name"]: p for p in ctx.projects}
    blocks: dict = {}
    for e in ctx.notes or []:
        blocks.setdefault(e["owner"], {}).setdefault(e["col"].header, []).append(e)
    texts = _project_text_notes(ctx)
    for name in texts:
        blocks.setdefault(name, {})
    ws.cell(1, 1, "Project notes — the columns that belong to one project's own mechanism").font = F_TITLE
    ws.cell(2, 1, "One block per project. Each value is the project's cell from its archetype tab, moved here unchanged "
            "(the same formula, format, fill and comment). Hover a name for its definition, a value for its "
            "source.").font = F_SUB
    for i, (h, d, w) in enumerate(NOTES_HEADERS, start=1):
        assert len(h) <= MAX_HEADER, h
        c = ws.cell(4, i, h)
        c.font, c.fill = F_HEAD, FILL_HEAD
        c.alignment = Alignment(wrap_text=True, vertical="top")
        c.comment = _comment(d)
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.row_dimensions[4].height = 30
    ws.freeze_panes = "B5"
    order = sorted(blocks, key=lambda n: (bool(parked_reason(n)), _primary(pmap[n]) if n in pmap else 9, n))
    r = 5
    for name in order:
        p = pmap.get(name, {})
        why = parked_reason(name)
        a = ws.cell(r, 1, name)
        a.font = F_BOLD
        if why:
            a.comment = _comment(why)
        b = ws.cell(r, 2, p.get("symbol") or "—")
        b.font, b.number_format = F_BOLD, TEXT_FMT
        c = ws.cell(r, 3, f"Primary archetype: {ARCHETYPE_NAMES.get(_primary(p), 'none')}"
                    + (" — parked: shown with its numbers, outside the ranks" if why else ""))
        c.font, c.number_format = F_BOLD, TEXT_FMT
        sh.texts += 3
        sh.value_rows.append(r)
        r += 1
        for header, es in blocks[name].items():
            src = next((e for e in es if e["cell"] is not None), None)
            col = (src or es[0])["col"]
            lab = ws.cell(r, 1, header)
            lab.font, lab.number_format = F_BODY, TEXT_FMT
            lab.alignment = Alignment(indent=1)
            lab.comment = _comment((plain(col.definition) + (f"\n\nSource: {col.source}." if col.source else ""))[:2400])
            v = ws.cell(r, 2)
            if src is not None:
                s = src["cell"]
                v.value, v.number_format = s["value"], s["number_format"]
                v.font, v.fill, v.alignment = copy(s["font"]), copy(s["fill"]), copy(s["alignment"])
                if s["comment"]:
                    v.comment = _comment(s["comment"][0], s["comment"][1], s["comment"][2])
                _cell_count(sh, v.value, 1)
                if src["cf"] == "arrows":
                    icon_arrows(ws, f"B{r}:B{r}")
                elif src["cf"] == "code_style":
                    code_style(ws, f"B{r}:B{r}")
            else:
                v.value = "n/a"
                v.font = Font(name=FONT, size=9, italic=True, color=CODES["n/a"])
                v.alignment = Alignment(horizontal="right")
                v.comment = _comment(f"{header} for {name}: no row for {name} on {', '.join(e['tab'] for e in es)}, "
                                     "so the column holds no cell for it.")
                sh.codes += 1
            tabs_from = list(dict.fromkeys(e["tab"] for e in es))
            import reader_words                            # noqa: PLC0415
            plain_def = reader_words.NOTE_DEFINITIONS.get((name, header))     # R45d: the definition in plain words
            d = ws.cell(r, 3, f"{plain_def} Moved from {' and '.join(tabs_from)}." if plain_def
                        else _short_definition(col, tabs_from))
            d.font, d.number_format = F_BODY, TEXT_FMT
            d.alignment = Alignment(wrap_text=True, vertical="top")
            for e in es:
                e["col"].letter = f"B{r}"
                e["row"] = r
                sh.cols.append(e["col"])
                for key in e["headlines"]:
                    HEADLINE_LOCATIONS[key] = (NOTES, f"B{r}")
            sh.value_rows.append(r)
            r += 1
        for label, text, definition in texts.get(name, ()):
            lab = ws.cell(r, 1, label)
            lab.font, lab.number_format = F_BODY, TEXT_FMT
            lab.alignment = Alignment(indent=1)
            v = ws.cell(r, 2, text)
            v.font, v.number_format = F_BODY, TEXT_FMT
            v.alignment = Alignment(wrap_text=True, vertical="top")
            d = ws.cell(r, 3, definition)
            d.font, d.number_format = F_BODY, TEXT_FMT
            d.alignment = Alignment(wrap_text=True, vertical="top")
            sh.texts += 3
            sh.value_rows.append(r)
            r += 1
    if not order:
        ws.cell(5, 1, "No column on this build belongs to one project only.").font = F_BODY
    return sh


def _notes_blanks(sh: Sheet) -> list:
    """Project notes: every project and column row holds its label, its value (a number, a formula, a text or a code
    with its reason) and its definition — no blank cell."""
    out = []
    for r in sh.value_rows:
        for c in (1, 2, 3):
            cell = sh.ws.cell(r, c)
            v = cell.value
            if v is None or (isinstance(v, str) and not v.strip()):
                out.append(f"{NOTES}!{cell.coordinate} ({sh.ws.cell(r, 1).value})")
            elif isinstance(v, str) and v in CODES and not (cell.comment and cell.comment.text.strip()):
                out.append(f"{NOTES}!{cell.coordinate} ({sh.ws.cell(r, 1).value}): code without a reason")
    return out


# P3-3c (Jake 2026-11-02): TVL change at START-OF-WINDOW prices — config METRICS protocol_tvl_cp_window_ratio / _coverage
TVL_SW_HEADER = "TVL change, start-of-window prices"
TVL_CP_COVERAGE_FLOOR = 0.90                # the share of the latest TVL that must be in tokens priced on the start day
TVL_SW_METRICS = ("protocol_tvl_cp_window_ratio", "protocol_tvl_cp_window_coverage")


def _latest_basket(groups: dict, project: str, metric: str) -> pd.Series:
    """The stored daily series, ONE basket only: the rows whose source names the same latest day as the newest row (every
    row is relative to that day; a row left over from an earlier read is another basket and is not mixed in)."""
    g = groups.get((project, metric)) if groups else None
    if g is None or getattr(g, "empty", True):
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    g = g.assign(date=pd.to_datetime(g["date"]).dt.normalize()).sort_values("date")
    g = g[g["source"].astype(str) == str(g["source"].iloc[-1])]
    return pd.to_numeric(g.groupby("date")["value"].last(), errors="coerce").dropna().sort_index()


def window_start_change(ratio: pd.Series, cover: pd.Series, days: int, floor: float = TVL_CP_COVERAGE_FLOOR):
    """(change, coverage, why) for the window of `days` ending on the ratio's last day — what the cell's formula computes,
    for the comment and the tests. change None (n/a) when the start day is not held or its coverage is under `floor`."""
    if ratio.empty:
        return None, None, "no start-of-window series held"
    end = ratio.index.max()
    start = end - pd.Timedelta(days=days)
    if start not in ratio.index or start not in cover.index:
        return None, None, f"the start day {start.date()} is not held"
    c = float(cover.loc[start])
    if c < floor:
        return None, c, f"only {c:.1%} of the TVL is in tokens priced on {start.date()} (floor {floor:.0%})"
    return float(ratio.loc[start]) - 1.0, c, f"{start.date()}..{end.date()}, {c:.1%} of the TVL priced"


def _window_start_tvl_cell(sh: Sheet, ctx: Ctx, row: int, col: Col, p: dict) -> str:
    """P3-3c: the TVL change at start-of-window prices over the selected period, a formula on _series (the ratio and its
    coverage on the start day E − N); n/a under the coverage floor, with the coverage at each listed period."""
    name, config = p["name"], ctx.config
    if _tvl_metric(p) == "tvl_usd":                       # R42: a chain's TVL (the column's own series), as Master
        return put_code(sh, row, col, "by design", "A chain: its figures stay in US dollars (no constant-price basis is "
                        "built for a chain's TVL); the price change beside it is the price-effect line.")
    if name in getattr(config, "TVL_BREAKDOWN_UNPUBLISHED", {}):        # PR1B.11: a source limit, dated
        return put_code(sh, row, col, "n/a", f"No start-of-window price TVL: {config.TVL_BREAKDOWN_UNPUBLISHED[name]}.")
    if not set(TVL_SW_METRICS) <= set(config.metrics_for_project(p)):
        return put_code(sh, row, col, "not wired", f"No start-of-window price series is wired for {name} (DefiLlama's "
                        "token breakdown is read for Maple, Morpho, Pendle and Fluid).")
    r, c = (_latest_basket(ctx.groups, name, m) for m in TVL_SW_METRICS)
    Lr = ctx.ser.add(f"{name}|{TVL_SW_METRICS[0]}", r) if not r.empty else None
    Lc = ctx.ser.add(f"{name}|{TVL_SW_METRICS[1]}", c) if not c.empty else None
    if Lr is None or Lc is None:
        return put_code(sh, row, col, "n/a", f"No start-of-window price series is held for {name} yet — it is written "
                        "by the DefiLlama TVL read (fetch/llama.py window_start_price_tvl).")
    D, N = ctx.ser.dates, DAYS_REF
    at = lambda L: f"INDEX({ctx.ser.vals(L)},MATCH({ctx.ser.end(Lr)}-{N},{D},0))"  # noqa: E731
    f = (f'=IFERROR(IF(AND(ISNUMBER({at(Lr)}),ISNUMBER({at(Lc)})),IF({at(Lc)}<{TVL_CP_COVERAGE_FLOOR},"n/a",'
         f'{at(Lr)}-1),"n/a"),"n/a")')
    per = []
    for lab, d in PERIODS:
        if d is None:
            continue
        v, cv, why = window_start_change(r, c, d)
        per.append(f"{lab}: " + (f"{v:+.1%} ({why})" if v is not None else f"n/a — {why}"))
    g = ctx.groups.get((name, TVL_SW_METRICS[0]))
    src = str(g.sort_values("date")["source"].iloc[-1]) if g is not None and not g.empty else ""
    return put_formula(sh, row, col, f, None,
                       f"TVL change over the selected period (cell B2 on Summary; N days) at START-OF-WINDOW prices: "
                       f"Σ token amount on the last day held × each token's price N days earlier ÷ the TVL N days "
                       f"earlier in the same tokens − 1. A price move cancels; deposits and withdrawals count. A token "
                       f"with no price on the start day is left out of both sides; when the tokens so priced hold "
                       f"under {TVL_CP_COVERAGE_FLOOR:.0%} of the latest TVL the cell is n/a.\n\nBy period: "
                       + "; ".join(per) + f".\n\nWorking: the stored series {name}|{TVL_SW_METRICS[0]} and "
                       f"|{TVL_SW_METRICS[1]} ({src}), held {r.index.min().date()}..{r.index.max().date()}.")


def _unit_text(config, text: str) -> str:
    """The unit of demand in plain words: the series' own label and its unit, never the internal key."""
    m = re.match(r"\s*([a-z0-9_]+)\s*\(([^)]*)\)", str(text or ""))
    if not m:
        return plain(text)[:60]
    label = str((config.METRICS.get(m.group(1)) or {}).get("label") or m.group(1).replace("_", " "))
    label = re.sub(r" per day$", "", re.split(r" — | \(|: | = ", label)[0].strip())
    return f"{label[:1].upper()}{label[1:]} ({m.group(2).split(';')[0].strip()})"[:60]


# ---------------------------------------------------------------------------------------------- Charts
def _write_charts(ws, ctx: Ctx, keys: dict) -> dict:
    """Four native charts on `_data` (P2a B): the key against 1.0x; holder value yield against total dilution; revenue
    against market cap (log–log); net supply change sorted. Parked projects are left out and listed under each."""
    from openpyxl.chart import BarChart, LineChart, Reference, ScatterChart, Series
    from openpyxl.chart.label import DataLabelList
    A, data = ctx.A, ctx.data
    dws = data.ws
    start = max(len(data.rows) + 4, 60)
    notes = {}
    ws.cell(1, 1, "Charts").font = F_TITLE
    ws.cell(2, 1, "Parked projects are left out of every chart and listed under it. Values are as of "
            f"{ctx.asof.date()}.").font = F_SUB
    parked = sorted(p["name"] for p in ctx.projects if parked_reason(p["name"]))
    live = [p for p in ctx.projects if not parked_reason(p["name"])]

    def table(r0: int, title: str, heads: list, rows: list) -> int:
        dws.cell(r0, 1, title)
        for j, h in enumerate(heads):
            dws.cell(r0 + 1, 1 + j, h)
        for i, row in enumerate(rows):
            for j, v in enumerate(row):
                dws.cell(r0 + 2 + i, 1 + j, v)
        return r0 + 2

    # 1. the key per project against 1.0x, grouped by archetype (A2-A4: ratios; A1's key is a change, its own panel)
    rows1, out1 = [], []
    for arch in (2, 3, 4):
        for p in sorted((q for q in live if keys[q["name"]][0] == arch), key=lambda q: q["name"]):
            kv = keys[p["name"]][1]
            if kv is None:
                out1.append(f"{p['name']} (no measured key)")
                continue
            if kv == NO_NEW_SUPPLY_KEY:                     # P4-Q5a: a code, not a ratio — ranked first, not plotted
                out1.append(f"{p['name']} ({NO_EMISSIONS if arch == 2 else NO_NEW_SUPPLY} — ranked first)")
                continue
            rows1.append((f"A{arch} · {p['name']}", kv, 1.0))
    r1 = table(start, "chart 1: archetype key", ["project", "key (x)", "crossover"], rows1)
    a1_rows = [(p["name"], keys[p["name"]][1]) for p in live if keys[p["name"]][0] == 1 and keys[p["name"]][1] is not None]
    out1 += [f"{p['name']} (A1: its key is a 1-year change, not a ratio — "
             + ("no measured key" if keys[p['name']][1] is None else "shown in panel 1b") + ")"
             for p in live if keys[p["name"]][0] == 1]
    bar = BarChart()
    bar.type, bar.title = "col", "1. Category key against the 1.0x line (A2 to A4)"
    bar.y_axis.title, bar.x_axis.title = "key (x)", "project, by category"
    if rows1:
        bar.add_data(Reference(dws, min_col=2, min_row=r1 - 1, max_row=r1 + len(rows1) - 1), titles_from_data=True)
        bar.set_categories(Reference(dws, min_col=1, min_row=r1, max_row=r1 + len(rows1) - 1))
        line = LineChart()
        line.add_data(Reference(dws, min_col=3, min_row=r1 - 1, max_row=r1 + len(rows1) - 1), titles_from_data=True)
        bar += line
    bar.width, bar.height = 26, 12
    ws.add_chart(bar, "A5")                     # R45d: row 3 holds the 1b line when 1b is empty
    notes["1"] = out1 + [f"{n} (parked)" for n in parked]
    ws.cell(29, 1, "Not shown: " + ("; ".join(notes["1"]) or "none")).font = F_SUB
    # 1b. A1's key
    r1b = table(r1 + len(rows1) + 3, "chart 1b: A1 key", ["project", "settlement per token, 1-year change"], a1_rows)
    if a1_rows:
        b1 = BarChart()
        b1.type, b1.title = "col", "1b. A1 key: settlement per token, 1-year change"
        b1.add_data(Reference(dws, min_col=2, min_row=r1b - 1, max_row=r1b + len(a1_rows) - 1), titles_from_data=True)
        b1.set_categories(Reference(dws, min_col=1, min_row=r1b, max_row=r1b + len(a1_rows) - 1))
        b1.width, b1.height = 14, 8
        ws.add_chart(b1, "R4")
    else:
        # R45d item 3 (Jake 2026-12-10: "fix the cut title"): the line stood at R4, right of chart 1, and ran off the
        # page. It now sits under the page's subtitle, above chart 1, inside the page width.
        ws.cell(3, 1, "1b. A1 key: no A1 project has two years of settlement history yet, so there is nothing to "
                "plot.").font = F_SUB
        ws.row_dimensions[3].height = 18
    # 2. holder value yield against total dilution (÷ circulating, the basis net holder yield uses), with y = x
    rows2, out2 = [], []
    for p in live:
        h = A.cell(CP_TAB, "HOLDER VALUE YIELD", p["name"])
        d = A.cell(CP_TAB, "TOTAL DILUTION = outflows a+b+c+d+e+f (annualised) ÷ circulating", p["name"])
        if h is None or d is None or h.num is None or d.num is None:
            out2.append(p["name"])
            continue
        rows2.append((p["name"], d.num, h.num))
    r2 = table(r1b + len(a1_rows) + 3, "chart 2: holder value yield vs total dilution",
               ["project", "total dilution", "holder value yield"], rows2)
    sc = ScatterChart()
    sc.title, sc.style = "2. Holder value yield against total dilution (break-even: net holder yield = 0)", 13
    sc.x_axis.title, sc.y_axis.title = "total dilution, % of circulating a year", "holder value yield"
    for i in range(len(rows2)):
        s = Series(Reference(dws, min_col=3, min_row=r2 + i), Reference(dws, min_col=2, min_row=r2 + i),
                   title=rows2[i][0])
        s.marker.symbol, s.graphicalProperties.line.noFill = "circle", True
        s.dLbls = _name_labels(DataLabelList)
        sc.series.append(s)
    mx = max([0.01] + [max(abs(x[1]), abs(x[2])) for x in rows2])
    rd = r2 + len(rows2) + 1
    dws.cell(rd - 1, 1, "break-even")
    dws.cell(rd, 2, 0.0)
    dws.cell(rd, 3, 0.0)
    dws.cell(rd + 1, 2, mx)
    dws.cell(rd + 1, 3, mx)
    diag = Series(Reference(dws, min_col=3, min_row=rd, max_row=rd + 1), Reference(dws, min_col=2, min_row=rd,
                                                                                    max_row=rd + 1),
                  title="break-even (holder value = dilution)")
    sc.series.append(diag)
    sc.width, sc.height = 26, 14
    ws.add_chart(sc, "A32")
    notes["2"] = [f"{n} (no holder value yield or no total dilution)" for n in out2] + [f"{n} (parked)" for n in parked]
    ws.cell(61, 1, "Not shown: " + ("; ".join(notes["2"]) or "none")).font = F_SUB
    # 3. annualised revenue against market cap, log–log, labelled
    rows3, out3 = [], []
    for p in live:
        rv, mc = data.value(p["name"], "rev_ann"), A.cell("Master", "Market cap ($)", p["name"])
        if not isinstance(rv, (int, float)) or rv <= 0 or mc is None or not mc.num or mc.num <= 0:
            out3.append(p["name"])
            continue
        rows3.append((p["name"], mc.num, rv))
    r3 = table(rd + 4, "chart 3: revenue vs market cap", ["project", "market cap", "revenue, annualised"], rows3)
    sc3 = ScatterChart()
    sc3.title, sc3.style = "3. Annualised revenue against market cap (log–log)", 13
    sc3.x_axis.title, sc3.y_axis.title = "market cap ($, log)", "revenue a year ($, log)"
    sc3.x_axis.scaling.logBase = 10
    sc3.y_axis.scaling.logBase = 10
    for i in range(len(rows3)):
        s = Series(Reference(dws, min_col=3, min_row=r3 + i), Reference(dws, min_col=2, min_row=r3 + i),
                   title=rows3[i][0])
        s.marker.symbol, s.graphicalProperties.line.noFill = "circle", True
        s.dLbls = _name_labels(DataLabelList)
        sc3.series.append(s)
    sc3.width, sc3.height = 26, 14
    ws.add_chart(sc3, "A64")
    notes["3"] = [f"{n} (no positive annualised revenue or market cap)" for n in out3] + [f"{n} (parked)"
                                                                                          for n in parked]
    ws.cell(93, 1, "Not shown: " + ("; ".join(notes["3"]) or "none")).font = F_SUB
    # 4. net supply change, % a year, sorted
    rows4, out4 = [], []
    for p in live:
        s = A.cell("Master", "Net supply change, annualised % of circulating", p["name"])
        if s is None or s.num is None:
            out4.append(p["name"])
            continue
        rows4.append((p["name"], s.num))
    rows4.sort(key=lambda x: x[1])
    r4 = table(r3 + len(rows3) + 3, "chart 4: net supply change", ["project", "net supply change, % a year"], rows4)
    b4 = BarChart()
    b4.type, b4.title = "bar", "4. Net supply change, % of circulating a year (sorted; + is net inflation)"
    if rows4:
        b4.add_data(Reference(dws, min_col=2, min_row=r4 - 1, max_row=r4 + len(rows4) - 1), titles_from_data=True)
        b4.set_categories(Reference(dws, min_col=1, min_row=r4, max_row=r4 + len(rows4) - 1))
    b4.width, b4.height = 26, 14
    ws.add_chart(b4, "A96")
    notes["4"] = [f"{n} (no net supply change)" for n in out4] + [f"{n} (parked)" for n in parked]
    ws.cell(125, 1, "Not shown: " + ("; ".join(notes["4"]) or "none")).font = F_SUB
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.column_dimensions["A"].width = 12
    for ch in (bar, sc, sc3, b4):
        for ax in (ch.x_axis, ch.y_axis):
            ax.delete = False                      # openpyxl hides axes unless told (Excel then shows none)
    for ch in (sc, sc3):
        ch.legend = None                           # each point carries its project's name
    sc.x_axis.number_format = sc.y_axis.number_format = "0%"
    b4.y_axis.number_format = "0%"
    # R45d item 3 (Jake 2026-12-10: "fix the bar over its label"): a negative bar ran left over its project's name at
    # the zero line. The names now sit at the chart's left edge, clear of every bar.
    b4.x_axis.tickLblPos = "low"
    sc3.x_axis.number_format = sc3.y_axis.number_format = '[>=1000000000]$#,##0,,,"bn";$#,##0,,"m"'
    bar.y_axis.number_format = '0.0"x"'
    for r in (29, 61, 93, 125):
        ws.merge_cells(start_row=r, start_column=1, end_row=r + 1, end_column=16)
        ws.cell(r, 1).alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[r].height = 30
    return {k: len(v) for k, v in notes.items()}


def _name_labels(DataLabelList):
    """A point's label: its project's name only (no value, no legend key)."""
    d = DataLabelList()
    d.showSerName, d.showVal, d.showCatName, d.showLegendKey, d.showPercent = True, False, False, False, False
    return d


# ---------------------------------------------------------------------------------------------- Definitions, About
GLOSSARY_TERMS = (
    ("Price", "The token's price on the last day held."),
    ("Market cap", "Price times the tokens in circulation."),
    ("FDV", "Fully diluted value: price times every token that will ever exist."),
    ("Circulating supply", "The tokens that exist and are not locked away by the project itself."),
    ("Free float", "The circulating tokens that are not staked or locked, so they can be sold today."),
    ("Free-float market cap", "Price times the free float."),
    ("Fees", "Everything users pay to use the protocol."),
    ("Revenue", "The part of fees the protocol keeps after paying those who deliver the service."),
    ("Revenue (annualised)", "Revenue over the last 90 days, scaled to a year by the days the series covers."),
    ("Holder revenue", "The part of revenue that reaches token holders through burns, buybacks or payments to stakers."),
    ("Holder value yield", "What holders receive in a year as a share of the market cap."),
    ("Dilution", "New tokens reaching the market in a year from emissions and unlocks."),
    ("Dilution % of market cap", "The value of a year's new tokens as a share of the market cap."),
    ("Net holder yield", "Holder value yield minus dilution, so above zero holders are paid more than they are diluted."),
    ("Payout ratio", "The share of revenue that is sent to holders."),
    ("FDV ÷ revenue", "How many years of today's revenue the fully diluted value equals, so lower is cheaper."),
    ("Free-float market cap ÷ holder revenue", "How many years of today's holder revenue the free float is priced "
     "at, so lower is cheaper."),
    ("Buyback", "The protocol buys its own token on the market with revenue."),
    ("Burn", "Tokens destroyed for good, which lowers the supply."),
    ("Emissions", "New tokens the protocol creates and hands out, mostly as rewards."),
    ("Unlocks", "Tokens that were locked for the team or investors and become sellable."),
    ("Lock rate", "The share of circulating tokens that holders have staked or locked."),
    ("Category", "How value reaches the token: Chains, Networks, Pays holders or Burns tokens."),
    ("Category key", "The one number each category is ranked by, where higher is better."),
    ("Data label", "Good, OK or Thin: how many of a row's headline numbers are sound."),
    ("lumpy", "The number is sound, but it arrives in a few large payments instead of a steady flow."),
    ("Updated", "The oldest last day held among a row's series that are behind their own cadence. A current "
                "monthly series reads like 'Nov, monthly'."),
    ("Trend", "Thirteen small blocks, one a week, showing the direction of the last quarter."),
    ("waiting on data", "A rule held the number back until a missing or stale input is read again."),
    ("computed here", "Worked out on the page from other cells, so it carries no tint of its own."),
)


def _write_definitions(ws, sheets: dict, more: list | None = None) -> None:
    """R45 B8: the Glossary. The front-page terms first, one sentence each; then every reader column's full
    definition (the old Definitions tab, whole); then the codes, the revenue lines and the longer rules (`more`:
    the lines that left Start here)."""
    ws.cell(1, 1, "Glossary").font = F_TITLE
    ws.cell(2, 1, "The front-page terms first, one sentence each. Every column's full definition follows below.").font = \
        F_SUB
    for i, h in ((1, "Front-page term"), (4, "What it means")):
        c = ws.cell(3, i, h)
        c.font, c.fill = F_HEAD, FILL_HEAD
    for i in (2, 3, 5, 6):
        ws.cell(3, i).fill = FILL_HEAD
    r = 4
    for term, meaning in GLOSSARY_TERMS:
        ws.cell(r, 1, term).font = F_BOLD
        c = ws.cell(r, 4, meaning)
        c.font, c.alignment = F_BODY, Alignment(wrap_text=True, vertical="top")
        r += 1
    r += 1
    ws.cell(r, 1, "Every reader column").font = F_BOLD
    r += 1
    heads = ("Tab", "Column", "Header", "Definition", "Format", "Source")
    for i, h in enumerate(heads, start=1):
        c = ws.cell(r, i, h)
        c.font, c.fill = F_HEAD, FILL_HEAD
    r += 1
    seen = set()
    for name, sh in sheets.items():
        for col in sh.cols:
            if (name, col.letter) in seen:              # P3-6: one Project notes row for a column on two tabs
                continue
            seen.add((name, col.letter))
            fmt = {FMT_USD: "$ ($m / $bn)", FMT_PCT: "%", FMT_X: "x", FMT_TOK: "number", FMT_RANK: "rank",
                   FMT_PRICE: "$", TEXT_FMT: "text"}.get(col.fmt, col.fmt)
            for i, v in enumerate((name, col.letter, col.header, plain(col.definition), fmt, col.source), start=1):
                c = ws.cell(r, i, v)
                c.font = F_BODY
                c.alignment = Alignment(wrap_text=i == 4, vertical="top")
            r += 1
    for L, w in zip("ABCDEF", (18, 8, 36, 90, 12, 50)):
        ws.column_dimensions[L].width = w
    ws.freeze_panes = "A4"
    r += 1
    ws.cell(r, 1, "Codes in place of a number").font = F_BOLD
    for code, why in (("n/a", "no value — the comment says why (a missing reading, a short history, an unformed "
                       "window)"), ("blocked", "a rule refused the figure (a stale input, a basis change, a lockup "
                                    "read too old) — the comment names the rule"),
                      ("not wired", "no route to the figure yet"),
                      ("by design", "chased and closed, or suppressed on purpose, or the column does not apply to "
                       "the project — not missing data"),
                      ("parked", "the project is parked: shown greyed with its numbers, outside the ranks and the "
                       "charts; every rank and key cell of its row that holds no number reads 'parked', the "
                       "underlying state in the comment"),
                      ("unranked", "in a rank column: the project has no measured key, so it sorts last"),
                      ("secondary", "in a rank column of an archetype tab: the archetype is not the project's primary "
                       "one — its key is shown for comparison, its rank is under its primary archetype (on Summary "
                       "and that tab)"),
                      (NO_NEW_SUPPLY, "in A3's key column: the value of new supply is a measured 0 and revenue was "
                       "sent to holders, so the ratio has no denominator — it ranks first (ties by net holder yield)"),
                      (NO_EMISSIONS, "in A2's key column: the project emits no tokens (a declared 0) and its customer "
                       "revenue is held, so the ratio has no denominator — it ranks first (ties by net holder yield; "
                       "Jake 2026-12-08)"),
                      ("history filling", "'history filling - forms on <date>': the cell is empty only because "
                       "history older than 12 months is still filling, for a series that is still being read (its "
                       "last day within 7 days of the as-of) — grey, not counted as a gap; the date is the day the "
                       "figure first forms"),
                      ("not yet split", "in a revenue-line column (fees, revenue, holder revenue, holder share): the "
                       "project's three lines are populated in its own round; until then the comment says which of "
                       "the three its existing revenue cell is")):
        r += 1
        c = ws.cell(r, 1, code)
        c.font = Font(name=FONT, size=10, italic=True, color=CODES[code])
        ws.cell(r, 3, why).font = F_BODY
    r = _write_revenue_line_defs(ws, r + 2)
    if more:
        r += 2
        ws.cell(r, 1, "The rules behind the categories and the cells").font = F_BOLD
        for text in more:
            r += 1
            c = ws.cell(r, 3, text)
            c.font, c.alignment = F_BODY, Alignment(wrap_text=True, vertical="top")


def _write_revenue_line_defs(ws, r: int) -> int:
    """PR1.S13 / PR1.S8 (Jake 2026-11-05): the three revenue lines, the holder share and the net supply change, defined
    once (config.REVENUE_LINE_DEFS, config.NET_SUPPLY_CIRC) — the words every revenue and supply cell is labelled by."""
    import config                                          # noqa: PLC0415
    ws.cell(r, 1, "The three revenue lines (decided by Jake, 2026-11-05) — every revenue figure says which it is").font = \
        F_BOLD
    for key in ("fees", "revenue", "holder_revenue", "holder_share"):
        name, text = config.REVENUE_LINE_DEFS[key]
        r += 1
        ws.cell(r, 1, name).font = F_BOLD
        suf = config.REVENUE_TIER_SUFFIX.get(key, "")
        ws.cell(r, 3, text + (f" On a number: '{suf.strip()}'." if suf else "")).font = F_BODY
        ws.cell(r, 3).alignment = Alignment(wrap_text=True, vertical="top")
    r += 1
    ws.cell(r, 3, "REVENUE is the headline line for cross-project comparison, because a governance vote can change how "
            "much reaches holders. Populated for: " + ", ".join(sorted(config.REVENUE_SPLIT)) + ". Every other project "
            "reads 'not yet split' in the new lines until its own round; its existing revenue cell says which of the "
            "three it is. One line is never shown in place of another.").font = F_BODY
    ws.cell(r, 3).alignment = Alignment(wrap_text=True, vertical="top")
    r += 2
    ws.cell(r, 1, "Net supply change (decided by Jake, 2026-11-05)").font = F_BOLD
    r += 1
    ws.cell(r, 3, "NET SUPPLY CHANGE means the change in CIRCULATING supply: closing − opening circulating supply over "
            "the window (90 days), and as % a year that × 365 ÷ 90 ÷ circulating now. It counts every release into "
            "circulation and every burn. A figure that is not the circulating change says so on the number: "
            "'burn only' (nothing is minted, so mint − burn is minus the burn), 'issuance − burn' (mint − burn, a "
            "component) or 'release − burn' (the circulating change on a pre-minted supply).").font = F_BODY
    ws.cell(r, 3).alignment = Alignment(wrap_text=True, vertical="top")
    return r


CATEGORY_LINES = (
    (A1_TAB, "the token is the chain's own money. Ranked by settlement per token, 1-year change."),
    (A2_TAB, "the token pays the suppliers of a service. Ranked by customer revenue ÷ emissions."),
    (A3_TAB, "a documented programme sends revenue to holders. Ranked by revenue to holders ÷ new supply."),
    (A4_TAB, "tokens are destroyed for good. Ranked by burn ÷ issuance."),
)


def about_more() -> list:
    """The longer rules that stood on the old About tab. R45 B8 moves them to the end of the Glossary, whole."""
    import config                                          # noqa: PLC0415
    return [
        config.ARCHETYPE_RULES[0],
        *[f"{d['name']} — {d['what']}. Key: {d['key']}"
          + (f" — {d['key_reads']}" if d["key_reads"] != "holder value" else "") + "."
          for _a, d in sorted(config.ARCHETYPE_DEFINITIONS.items())],
        "A3 status labels: 'paused' (the programme is paused with stated intent to restart) and 'off' (the "
        "mechanism is not switched on); the key reads 0 with the label beside it and beside the rank.",
        config.ARCHETYPE_RULES[1],
        config.ARCHETYPE_RULES[2],
        "On A1, '6 months on 6 (interim)' is a labelled, unranked figure for Near and Ethereum, shown only while "
        "the chain's 1-year key cannot form. 'history filling - forms on <date>' (grey) marks a cell that is empty "
        "only because history older than 12 months is still filling for a series that is still being read.",
        "A word in place of a number: n/a (no value), blocked (a rule refused it), not wired (no route yet), by design "
        "(closed on purpose, or the column does not apply), parked; 'unranked' in a rank column means no "
        "measured key; 'secondary' in a category page's rank column means the project is ranked under its main "
        "category and is shown there for comparison, below the ranked projects. A missing figure is never shown as "
        "0; a real 0 says why beside it.",
        "Formats: $m and $bn for dollars; % for shares and rates; 0.0x for ratios (1.0x is the crossover). 'Last 90 "
        "days' is the trailing window to the as-of date.",
        f"The period picker: {COMPARISON}!B2 sets the period for every growth and price-change column that says "
        f"'selected period': 1D, 7D, 30D, 90D, 6M, 1Y, 3Y or custom (the days in {COMPARISON}!D2). A change needs "
        "every day of both windows; a shorter history reads n/a with the reason in its note.",
    ]


def _freeze_lines(projects: list) -> list:
    """The freeze dates and the provisional projects, which left the Leaderboard for this page (R45 B3):
    reader_boards.provisional_lines. A build without that module says the same from config."""
    from types import SimpleNamespace                      # noqa: PLC0415
    import reader_boards                                   # noqa: PLC0415
    return reader_boards.provisional_lines(SimpleNamespace(projects=projects))


def _write_about(ws, asof, sheets: dict, projects: list) -> None:
    """R45 B8: Start here, one screen. What the tracker measures, how to read a card, the tints, the Data label, the
    four categories, then the freeze dates and the provisional projects (which left the Leaderboard). The coverage
    counts follow below the first screen."""
    import build_workbook as bw                            # noqa: PLC0415
    parked = [f"{p['name']}: {parked_reason(p['name'])}" for p in projects if parked_reason(p["name"])]
    lines = [
        ("Start here", F_TITLE, None),
        (f"Data as of {pd.Timestamp(asof).date()}. Every number is checked in the audit file, {AUDIT_NAME}, built in "
         "the same run.", F_BODY, None),
        ("", F_BODY, None),
        ("What this tracker measures", F_BOLD, None),
        ("It measures whether a token's holders are paid by the business behind it or diluted to keep it going. For "
         "each project it sets what the business earns and sends to holders against the new tokens it hands out. A "
         "token that returns more than it dilutes is building value for its holders, and one that dilutes more is "
         "spending them.", F_BODY, None),
        ("", F_BODY, None),
        ("How to read a card", F_BOLD, None),
        ("A card shows one number, its change over 30 and 90 days, and a trend line of the last 13 weeks. Green or "
         "red text shows only whether a change is up or down. Hover a number for where it comes from.", F_BODY, None),
        ("", F_BODY, None),
        ("What the tints mean", F_BOLD, None),
        ("Green tint: verified. The number is checked and usable.", F_BODY, bw.FILL_GREEN),
        ("Amber tint: has a caveat. It is a real number with one qualification, and its note says which.", F_BODY,
         bw.FILL_AMBER),
        ("Red tint: not usable. Do not rely on this number.", F_BODY, bw.FILL_RED),
        ("No tint: computed here, from other cells on the page.", F_BODY, None),
        ("", F_BODY, None),
        ("The Data label", F_BOLD, None),
        ("Each row counts its headline numbers. Good means every one is sound, or all but one. OK means more than "
         "half are. Thin means half or fewer are, or the category's key number is waiting on data. The tag 'lumpy' "
         "means a number is sound but arrives in a few large payments. Updated is the oldest last day held among the "
         "series behind the row.", F_BODY, None),
        ("", F_BODY, None),
        ("The four categories", F_BOLD, None),
        *[(f"{tab}: {text}", F_BODY, None) for tab, text in CATEGORY_LINES],
        ("", F_BODY, None),
        ("Frozen and provisional projects", F_BOLD, None),
        *[(t, F_BODY, None) for t in _freeze_lines(projects)],
        ("", F_BODY, None),
        ("Parked projects", F_BOLD, None),
        ("A parked project is shown greyed with its numbers, outside the ranks and the charts, until work on it "
         "resumes.", F_BODY, None),
    ]
    lines += [(f"Parked: {x}", F_BODY, None) for x in parked] or [("No project is parked on this build.", F_BODY, None)]
    for i, (t, f, fill) in enumerate(lines, start=1):
        c = ws.cell(i, 1, t)
        c.font = f
        c.alignment = Alignment(wrap_text=True, vertical="top")
        if fill is not None:
            c.fill = fill
    ws.column_dimensions["A"].width = 120
    if COMPARISON in sheets:
        _write_coverage(ws, len(lines) + 2, sheets[COMPARISON])


COVERAGE_CODES = (("blocked", "a rule refused the key: unequal coverage of its two legs, a stale input or a basis "
                               "change; the key cell's comment names the rule"),
                  ("n/a", "the key has no value: a leg has no reading, the history is too short, or a ratio over 0"),
                  ("not wired", "no route to one of the key's inputs yet"),
                  ("by design", "the key does not apply to the project (for example a fixed supply that emits "
                                "nothing)"),
                  # R20: the two key-cell texts that are not codes — counted by their opening words (a COUNTIFS wildcard)
                  ("history filling*", "only history older than 12 months is missing, for a series still being read; "
                                       "the key cell says the day it forms"),
                  ("interim*", "the 1-year key cannot form yet; the key cell shows the labelled 6-months-on-6 figure "
                               "(Near, Ethereum), which is never ranked"))


def _summary_sections(ws) -> list:
    """[(archetype label, first row, last row)] of the Summary tab's project rows, by its section header rows."""
    out, cur = [], None
    for r in range(5, ws.max_row + 1):
        a, b = ws.cell(r, 1).value, ws.cell(r, 2).value
        if a and b is None and re.match(r"A[1-4] ", str(a)):
            cur = [str(a).split(" — ")[0], None, None]
            out.append(cur)
        elif a and b is not None and cur is not None:
            cur[1] = cur[1] or r
            cur[2] = r
    return [tuple(x) for x in out if x[1]]


def _write_coverage(ws, top: int, cmp_sh) -> None:
    """P2c-8: the honest-coverage block — per archetype, how many projects are ranked, unranked (by what the key cell
    reads) and parked, as live formulas. R45: counted on Compare, where the rank and key columns now live, by the
    project's primary archetype; the key-cell words are the reader's plain labels (reader_words)."""
    import reader_words as W                               # noqa: PLC0415
    hdr = {c.header: c.letter for c in cmp_sh.cols}
    if not cmp_sh.value_rows or not {"Primary archetype", "Archetype key", "Rank in archetype"} <= set(hdr):
        return
    aL, kL, rL = hdr["Primary archetype"], hdr["Archetype key"], hdr["Rank in archetype"]
    lo, hi = min(cmp_sh.value_rows), max(cmp_sh.value_rows)
    rng = lambda L: f"{q(COMPARISON)}!${L}${lo}:${L}${hi}"                # noqa: E731
    wild = {"history filling*": "history still loading*", "interim*": "6-month change, interim*"}
    labels = [(wild.get(code) or W.relabel(code), why) for code, why in COVERAGE_CODES]
    ws.cell(top, 1, "Coverage: counted from the Compare tab (the figures follow the data)").font = F_BOLD
    heads = ("Category", "Projects", "Ranked", "Not ranked", "Parked") + tuple(f"Key reads: {lab.rstrip('*')}"
                                                                               for lab, _ in labels)
    for j, h in enumerate(heads, start=1):
        c = ws.cell(top + 1, j, h)
        c.font, c.fill = F_HEAD, FILL_HEAD
        # R45b lane R: a count column's header stands right, over its right-aligned numbers (left, two headers ran
        # together and each sat over its neighbour's number)
        c.alignment = Alignment(wrap_text=True, vertical="top", horizontal="right" if j > 1 else None)
    r = top + 2
    first = r
    present = sorted({cmp_sh.ws[f"{aL}{x}"].value for x in cmp_sh.value_rows} - {None})
    for label in present:
        label = W.relabel(label)                           # the category's plain name, as the Compare cell will read
        ws.cell(r, 1, label).font = F_BODY
        forms = [f'=COUNTIF({rng(aL)},"{label}")', f'=COUNTIFS({rng(aL)},"{label}",{rng(rL)},">0")',
                 f"=B{r}-C{r}-E{r}", f'=COUNTIFS({rng(aL)},"{label}",{rng(rL)},"parked")']
        forms += [f'=COUNTIFS({rng(aL)},"{label}",{rng(kL)},"{lab}")' for lab, _ in labels]
        for j, f in enumerate(forms, start=2):
            c = ws.cell(r, j, f)
            c.number_format, c.font = "0", F_BODY
        r += 1
    ws.cell(r, 1, "All categories").font = F_BOLD
    for j in range(2, len(heads) + 1):
        L = get_column_letter(j)
        c = ws.cell(r, j, "=" + "+".join(f"{L}{i}" for i in range(first, r)) if r > first else "=0")
        c.number_format, c.font = "0", F_BOLD
    r += 2
    ws.cell(r, 1, "Why a project is not ranked, by what its key cell reads").font = F_BOLD
    for (lab, _), (_code, why) in zip(labels, COVERAGE_CODES):
        r += 1
        ws.cell(r, 1, f"{lab.rstrip('*')}: {why}.").font = F_BODY
    r += 1
    ws.cell(r, 1, "parked: the project is parked. Its row is greyed, its numbers shown, outside the ranks.").font = F_BODY
    r += 1
    ws.cell(r, 1, "also has this: not counted here. Each project is counted once, under its main category; on another "
                  "category's page its rank cell reads 'also has this'.").font = F_BODY
    for j in range(2, len(heads) + 1):
        ws.column_dimensions[get_column_letter(j)].width = 12


# ---------------------------------------------------------------------------------------------- the column map
MAPPED_TABS = ("Master", AUDIT_A1, AUDIT_A2, AUDIT_A3, AUDIT_A4, CP_TAB)


def _write_column_map(path: Path, A: Audit, sheets: dict) -> None:
    """Every audit column → its reader place, or why it stays audit-only (P1-9)."""
    placed: dict = {}
    for name, sh in sheets.items():
        for col in sh.cols:
            if col.audit:
                sheet, head = col.audit
                c = A.col(sheet, head) if sheet in A.wb.sheetnames else None
                if c is not None:
                    placed.setdefault((sheet, c), []).append((name, col.letter, col.header))
    rows = []
    for sheet in A.wb.sheetnames:
        if sheet in MAPPED_TABS:
            for h, c in sorted(A.cols(sheet).items(), key=lambda kv: kv[1]):
                L = get_column_letter(c)
                hits = placed.get((sheet, c))
                if hits:
                    for rt, rl, rh in hits:
                        rows.append((AUDIT_NAME, sheet, L, h, READER_NAME, rt, rl, rh,
                                     "moved to Project notes, its project's block — one project's own mechanism, "
                                     "P3-6 (also kept on the audit file)" if rt == NOTES else
                                     "moved (also kept on the audit file)"))
                    continue
                if h.startswith("Detail — "):
                    why = "audit file; a detail line (to Project View)"
                elif h.startswith("Trend — "):
                    why = "audit file (a trend string); the reader shows it as a quarter change where its figure is shown"
                elif _FIXED_WINDOW.search(h):
                    why = ("audit file; a fixed-window change — the reader shows the selected-period growth of the same "
                           "series (the period selector drives every growth column)")
                elif _QUARTER_COL.search(h):
                    why = "audit file; a past quarter — the reader's block (c) shows the last four quarters"
                elif h in ("Project", "Symbol"):
                    why = "the row label"
                elif h in ("Notes", "Data flags (stale / manual / missing)"):
                    why = "the reader's project cell comment"
                else:
                    why = "audit file"
                rows.append((AUDIT_NAME, sheet, L, h, "", "", "", "", why))
        else:
            for h, c in sorted(A.cols(sheet).items(), key=lambda kv: kv[1]):
                hits = placed.get((sheet, c))
                L = get_column_letter(c)
                if hits:
                    for rt, rl, rh in hits:
                        rows.append((AUDIT_NAME, sheet, L, h, READER_NAME, rt, rl, rh,
                                     "shown on the reader (kept on the audit file)"))
            rows.append((AUDIT_NAME, sheet, "(all)", "(every column)", "", "", "", "",
                         "audit file, unchanged (same tab, same columns)"))
    COLUMN_MAP[:] = rows
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(("audit_file", "audit_tab", "audit_column", "audit_header", "reader_file", "reader_tab",
                    "reader_column", "reader_header", "note"))
        w.writerows(rows)

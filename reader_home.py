"""reader_home.py - HOME, the reader's first tab (R45 B2, Jake 2026-12-09). It replaces the Highlights and Leaderboard
tabs. Presentation only: it reads the finished reader tabs, the audit cells behind them and the stored daily series;
it changes no value anywhere.

Top to bottom: the title bar; five number cards; the featured chart beside the "What changed" feed; eight leaderboard
cards; "Insights" (the Highlights cards, their rules untouched: highlights.build_cards); "Data health"; the tint legend.

WHERE A NUMBER COMES FROM
  * A number a reader table tab already shows is a FORMULA on that cell. The cell is found by the audit column it
    reproduces (Col.audit), else by its header text, so it follows a renamed header.
  * A number worked out here (an annualised line, a ratio, a total) is a formula on the hidden sheet `_home`, which
    holds one row a project. Those cells are "computed here" and carry no tint.
  * A 30-day or 90-day change is worked out at build time from the stored daily series and written as a value. A flow's
    change is the last N days held against the N days before, and it needs every day of both windows. Where a day is
    missing the card shows the level only, with the reason on hover. Nothing is estimated or carried forward.
  * Revenue on this page is the S13 revenue line only (build_workbook.s13_metric). A project with no S13 line shows a
    grey dash with its reason, never 0, and is left out of the totals; the card then says "N of 20 projects".

Imported, not an entry point. The hook is reader_layout.apply_layout. reader_boards.py builds the Leaderboards tab from
the same Model.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import pandas as pd
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.hyperlink import Hyperlink
from openpyxl.worksheet.properties import PageSetupProperties

import reader_theme as T

import reader_words as W
from reader_labels import data_label as _core_data_label, label_counts as _core_label_counts

SHEET = "Home"
HELPER = "_home"
BOARDS_SHEET = "Leaderboards"
TITLE = "Wiston Token Tracker"
DASH = W.DASH                                  # one grey dash on every reader page (reader_words)
C0, NCOLS = 2, 20                              # the content grid: 20 equal columns from column B
COL_W = 8.6
CP = "CP Comparability"
PP_FMT = '+0.0" pp";-0.0" pp";0.0" pp"'
BAR_LEN = 10
FEED_N = 8
FEED_PER_PROJECT = 2
WEEKS = 52
STALE_DAYS = 14                                # a series whose last day is older than this is left out of a 12-month chart

# what each concept is on the reader: (the audit column it reproduces, its header text today)
CONCEPTS = {
    "hvy": ((CP, "HOLDER VALUE YIELD"), "Holder value yield"),
    "dil_mc": ((CP, "DILUTION, % OF MARKET CAP"), "Dilution, % of market cap"),
    "nhy": ((CP, "NET HOLDER YIELD"), "Net holder yield"),
    "dil": ((CP, "TOTAL DILUTION = outflows a+b+c+d+e+f (annualised) ÷ free float"), "Total dilution, % of float"),
    "payout": ((CP, "Payout ratio — the project's own net basis"), "Payout ratio"),
    "rev90": ((CP, "REVENUE Q0 ($) — S13"), "Revenue (S13), 90 days"),
    "hrev90": ((CP, "HOLDER REVENUE Q0 ($) — S13"), "Holder revenue (S13), 90 days"),
    "fdv": (("Master", "FDV ($)"), "FDV"),
    "key": (None, "Archetype key"),
    "rank": (None, "Rank in archetype"),
    "conf": (None, "Confidence (share green)"),
}
_WORKING = re.compile(r"Working: (audit file, [^.;\n]+)")


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v in (math.inf, -math.inf):
        return None
    return float(v)


def quote(name: str) -> str:
    return f"'{name}'" if re.search(r"[^A-Za-z0-9_]", name) else name


def first_sentences(text: str, n: int = 2, cap: int = 260) -> str:
    """The first `n` sentences of a note, in plain words (reader.plain), cut at `cap` characters."""
    import reader                                          # noqa: PLC0415
    t = reader.plain(str(text or "").split("\n\nWorking:")[0]).replace("\n", " ").strip()
    parts = re.split(r"(?<=[.!?])\s+", t)
    s = " ".join(parts[:n]).strip()
    return s if len(s) <= cap else s[:cap].rsplit(" ", 1)[0] + "…"


def plain_code(v) -> str:
    """A reader code in plain words (R45 B1), for the hover note of a grey dash: reader_words, one map for every page."""
    return W.in_words(v)


# ====================================================================================================== the model
@dataclass
class Cell:
    """One cell of a finished reader tab."""
    tab: str
    row: int
    col: int
    value: object
    fmt: str
    fill: str | None
    comment: str

    @property
    def coord(self) -> str:
        return f"{get_column_letter(self.col)}{self.row}"

    @property
    def ref(self) -> str:
        return f"{quote(self.tab)}!${get_column_letter(self.col)}${self.row}"

    @property
    def num(self):
        return _num(self.value)


@dataclass
class Project:
    name: str
    token: str
    arch: int
    cat_tab: str
    cat_row: int | None
    row: int                                   # its row on _home
    cells: dict = field(default_factory=dict)  # concept -> Cell | None
    v: dict = field(default_factory=dict)      # computed values (None where there is none)
    why: dict = field(default_factory=dict)    # the reason a value is missing
    tags: dict = field(default_factory=dict)
    series: dict = field(default_factory=dict)
    audit: dict = field(default_factory=dict)  # audit cells read directly: {key: Src}


def _empty() -> pd.Series:
    return pd.Series(dtype=float, index=pd.DatetimeIndex([]))


def two_windows(s: pd.Series, days: int, end=None):
    """((sum of the `days` to `end`, sum of the `days` before), '') or (None, why). Every day of both windows held."""
    if s is None or s.empty:
        return None, "no stored daily series"
    end = s.index.max() if end is None else pd.Timestamp(end)
    w1 = pd.date_range(end - pd.Timedelta(days=days - 1), end)
    w0 = pd.date_range(w1[0] - pd.Timedelta(days=days), w1[0] - pd.Timedelta(days=1))
    have = s.reindex(w0.append(w1))
    gaps = int(have.isna().sum())
    if gaps:
        return None, (f"it needs every day from {w0[0].date()} to {end.date()} and {gaps} of those days "
                      f"{'is' if gaps == 1 else 'are'} not stored")
    return (float(have.loc[w1].sum()), float(have.loc[w0].sum())), ""


def flow_change(s: pd.Series, days: int, end=None):
    """(the last `days` ÷ the `days` before − 1, why not)."""
    w, why = two_windows(s, days, end)
    if w is None:
        return None, why
    if w[1] <= 0:
        return None, f"the earlier {days} days sum to 0, so there is no rate of change"
    return w[0] / w[1] - 1, ""


def trailing_sum(s: pd.Series, days: int, end):
    w = s.reindex(pd.date_range(end - pd.Timedelta(days=days - 1), end))
    return None if w.isna().any() else float(w.sum())


class Model:
    """Everything Home and Leaderboards show, read once from the finished reader workbook, the audit cells behind it and
    the stored daily series."""

    def __init__(self, wb, ctx):
        import config                                      # noqa: PLC0415
        import reader                                      # noqa: PLC0415
        import xlcalc                                      # noqa: PLC0415
        self.wb, self.ctx = wb, ctx
        self.X = xlcalc.Workbook(wb)
        self.asof = pd.Timestamp(ctx.asof).normalize()
        self.groups = getattr(ctx, "groups", None) or {}
        self.A = getattr(ctx, "A", None)
        self.bw = getattr(ctx, "bw", None)
        frozen = getattr(config, "FROZEN_PROJECTS", {})
        every = list(getattr(ctx, "projects", None) or [])
        chosen = [p for p in every if p["name"] in frozen] or every
        self.tabs = [t for t in (reader.COMPARISON, reader.SUMMARY, reader.BUSINESS) if t in wb.sheetnames]
        self._head: dict = {}
        cat = {1: reader.A1_TAB, 2: reader.A2_TAB, 3: reader.A3_TAB, 4: reader.A4_TAB}
        self.projects: list[Project] = []
        for i, p in enumerate(sorted(chosen, key=lambda q: q["name"])):
            arch = reader._primary(p)
            tab = cat.get(arch, reader.SUMMARY)
            if tab not in wb.sheetnames:
                tab = reader.SUMMARY if reader.SUMMARY in wb.sheetnames else ""
            pr = Project(p["name"], str(p.get("symbol") or ""), arch, tab, self._name_row(tab, p["name"]), i + 2)
            self._read(pr, p)
            self.projects.append(pr)
        self.n = len(self.projects)
        self.by_name = {p.name: p for p in self.projects}
        self.labels = {p.name: self._label(p) for p in self.projects}
        self.totals = self._totals()

    # ---- finding cells on the reader tabs
    def _layout(self, tab: str):
        """(header row, {header text: column}, {audit (sheet, header): column}) of a table tab."""
        if tab not in self._head:
            ws = self.wb[tab]
            hr = next((r for r in range(1, 13) if str(ws.cell(r, 1).value or "").strip() == "Project"), 4)
            heads = {}
            for c in range(1, ws.max_column + 1):
                h = ws.cell(hr, c).value
                if isinstance(h, str) and h.strip():
                    heads.setdefault(h.strip(), c)
            audit = {}
            sh = (getattr(self.ctx, "sheets", None) or {}).get(tab)
            for i, col in enumerate(getattr(sh, "cols", None) or [], 1):
                if getattr(col, "audit", None):
                    audit.setdefault(tuple(col.audit), i)
            self._head[tab] = (hr, heads, audit)
        return self._head[tab]

    def _name_row(self, tab: str, name: str) -> int | None:
        if not tab or tab not in self.wb.sheetnames:
            return None
        ws = self.wb[tab]
        hr = self._layout(tab)[0]
        for r in range(hr + 1, ws.max_row + 1):
            if ws.cell(r, 1).value == name and any(ws.cell(r, c).value is not None for c in range(2, 6)):
                return r
        return None

    def _places(self, concept: str, tabs=None) -> list:
        """[(tab, header texts to try)] for a concept. A column the redesign moved or renamed is found through the
        presentation handover (reader_handover.resolve), under its old header or its new one: the tabs are built
        with the old header words and relabelled by the look afterwards."""
        import reader_handover                             # noqa: PLC0415
        header = CONCEPTS[concept][1]
        out = []
        for tab in tabs or self.tabs:
            nt, nh = reader_handover.resolve(tab, header)
            for t in dict.fromkeys((tab, nt)):
                if t in self.wb.sheetnames:
                    out.append((t, tuple(dict.fromkeys((header, nh, W.HEADER_LABELS.get(header, header))))))
        return out

    def find(self, concept: str, name: str, tabs=None) -> Cell | None:
        src = CONCEPTS[concept][0]
        for tab, headers in self._places(concept, tabs):
            hr, heads, audit = self._layout(tab)
            col = None
            if src is not None:
                col = next((c for (s, h), c in audit.items() if s == src[0] and (h.startswith(src[1])
                                                                                 or src[1].startswith(h))), None)
            col = col or next((heads[h] for h in headers if h in heads), None)
            row = self._name_row(tab, name)
            if col is None or row is None:
                continue
            c = self.wb[tab].cell(row, col)
            if c.value is None:
                continue
            try:
                v = self.X.value(tab, row, col)
            except Exception:  # noqa: BLE001 — an unevaluable cell is no number
                v = None
            fill = c.fill.fgColor.rgb[-6:] if c.fill is not None and c.fill.fill_type == "solid" else None
            return Cell(tab, row, col, v, c.number_format, fill, c.comment.text if c.comment else "")
        return None

    def missing(self, cell: Cell | None, what: str) -> str:
        """Why a reader cell holds no number: its code in plain words and the lead of its own note."""
        if cell is None:
            return f"{what} is not on the reader for this project."
        lead = first_sentences(cell.comment, 1, 200)
        m = _WORKING.search(cell.comment or "")
        return (f"{what}: {plain_code(cell.value)}." + (f" {lead}" if lead else "")
                + (f" Full working: {m.group(1)}." if m else ""))

    # ---- one project
    def series(self, name: str, metric: str | None, complete: bool = True) -> pd.Series:
        import reader                                      # noqa: PLC0415
        if not metric:
            return _empty()
        s = reader._series(self.groups, name, metric)
        return s[s.index < self.asof] if complete else s[s.index <= self.asof]

    def _audit(self, sheet: str, header: str, name: str):
        try:
            return self.A.cell(sheet, header, name) if self.A is not None else None
        except Exception:  # noqa: BLE001 — a fixture build without the tab
            return None

    def _days(self, name: str, metric: str | None):
        if self.A is None or not metric:
            return None
        try:
            return _num(self.A.data_field(f"{name}|{metric}", "Q0: days of the 90 the series existed for"))
        except Exception:  # noqa: BLE001
            return None

    def _read(self, pr: Project, p: dict) -> None:
        import reader                                      # noqa: PLC0415
        name, v, why = pr.name, pr.v, pr.why
        for k in CONCEPTS:
            pr.cells[k] = self.find(k, name, [reader.SUMMARY] if k in ("key", "rank", "conf", "fdv") else None)
        s13 = (lambda role: self.bw.s13_metric(name, role)) if self.bw is not None and hasattr(self.bw, "s13_metric") \
            else (lambda role: None)
        mets = {"rev": s13("revenue"), "hrev": s13("holder_revenue")}
        pr.tags["metrics"] = mets
        for k in ("hvy", "dil_mc", "nhy", "dil", "payout", "fdv"):
            c = pr.cells[k]
            v[k] = c.num if c is not None else None
            if v[k] is None:
                why[k] = self.missing(c, CONCEPTS[k][1])
        # the S13 lines, annualised as Summary annualises its revenue: the 90-day figure x 365 / the days it covers
        for k, cell_k in (("rev", "rev90"), ("hrev", "hrev90")):
            c = pr.cells[cell_k]
            a = self._annualised(name, {"rev": "revenue", "hrev": "holder_revenue"}[k], c, mets[k])
            v[k + "_days"], v[k + "_ann"] = a["days"], a["value"]
            if a["value"] is None:
                why[k + "_ann"] = (self.missing(c, CONCEPTS[cell_k][1]) if c is None or c.num is None else
                                   f"{CONCEPTS[cell_k][1]}: no day of the last 90 is covered by the series.")
            pr.series[k] = self.series(name, mets[k])
        for k, m in (("price", "price_usd"), ("fdv", "fdv_usd"), ("ff", "free_float_tokens")):
            pr.series[k] = self.series(name, m, complete=False)
        outs = [self.series(name, f"outflow_{c}_usd") for c in "abcdef"]
        outs = [s for s in outs if not s.empty]
        pr.series["out_parts"] = outs
        # the two ratios, computed here from frozen cells
        if v["fdv"] is not None and v["rev_ann"]:
            v["fdv_rev"] = v["fdv"] / v["rev_ann"]
        else:
            v["fdv_rev"] = None
            why["fdv_rev"] = why.get("fdv") or why.get("rev_ann") or "Revenue is 0, so there is no multiple."
        ff, px = self._audit(CP, "FREE FLOAT (tokens)", name), self._audit(CP, "Price — spot ($)", name)
        pr.audit.update(ff=ff, px=px)
        ffn, pxn = (ff.num if ff is not None else None), (px.num if px is not None else None)
        v["ff_tokens"], v["px"] = ffn, pxn
        v["ffm"] = ffn * pxn if ffn is not None and pxn is not None else None
        if v["ffm"] is not None and v["hrev_ann"]:
            v["ffm_hrev"] = v["ffm"] / v["hrev_ann"]
        else:
            v["ffm_hrev"] = None
            why["ffm_hrev"] = (why.get("hrev_ann") if v["hrev_ann"] is None else
                               "Holder revenue is 0, so there is no multiple." if not v["hrev_ann"] else
                               "The free float is not measured for this project. Full working: audit file, "
                               f"{ff.sheet + '!' + ff.coord if ff is not None else CP}.")
        # new supply, $ a year: the audit's six outflow lines, each day's tokens at that day's price
        parts = [self._audit(CP, f"Outflow ({c})", name) for c in "abcdef"]
        pr.audit["out"] = [s for s in parts if s is not None and s.num is not None]
        if v["dil_mc"] is not None and pr.audit["out"]:
            v["new_supply"] = sum(s.num for s in pr.audit["out"])
        else:
            v["new_supply"] = None
            why["new_supply"] = why.get("dil_mc") or "No outflow line is measured in $ for this project."
        # changes, from the stored daily series
        # one fixed change on every page (reader.fixed_change): All projects, Home, Leaderboards and Project agree
        v["lumpy"] = self._lumpy(pr.series["rev"], 90)
        how = pr.tags.setdefault("how", {})
        for d in (30, 90):
            v[f"rev_{d}"], why[f"rev_{d}"], how[f"rev_{d}"] = self._fixed(name, mets["rev"], "flow", d)
            v[f"hrev_{d}"], why[f"hrev_{d}"], how[f"hrev_{d}"] = self._fixed(name, mets["hrev"], "flow", d)
            v[f"price_{d}"], why[f"price_{d}"], how[f"price_{d}"] = self._fixed(name, "price_usd", "stock", d)
            v[f"dil_{d}"], why[f"dil_{d}"] = self._dil_change(pr, d)
        v["growth90"], why["growth90"] = v["rev_90"], why["rev_90"]
        if not mets["rev"]:
            why["growth90"] = why.get("rev_ann", "")
        v["growth90_30"], why["growth90_30"] = self._growth_shift(pr.series["rev"])
        v["fdv_rev_30"], why["fdv_rev_30"] = self._ratio_shift(pr.series["fdv"], pr.series["rev"])
        ffm = (pr.series["ff"] * pr.series["price"]).dropna() if not pr.series["ff"].empty else _empty()
        v["ffm_hrev_30"], why["ffm_hrev_30"] = self._ratio_shift(ffm, pr.series["hrev"])
        v["status"] = reader.status_note(p, "buyback")
        bp = p.get("buyback_programme") or {}
        v["status_on"] = bp.get("halted_on") or bp.get("ended_on") or bp.get("paused_on")

    def _annualised(self, name: str, role: str, cell, metric) -> dict:
        """reader.s13_annualised: the one annualised S13 line of the reader (All projects, Home, Project)."""
        import reader                                      # noqa: PLC0415
        if self.A is not None and self.bw is not None:
            return reader.s13_annualised(self.ctx, name, role)
        days = self._days(name, metric)                    # a fixture context without the audit lookup
        ok = cell is not None and cell.num is not None and days
        return {"value": cell.num * 365 / days if ok else None, "days": days}

    def _fixed(self, name: str, metric, kind: str, days: int):
        """reader.fixed_change as (value or None, why not, how it was formed)."""
        import reader                                      # noqa: PLC0415
        if not metric:
            return None, "no stored daily series", ""
        v, how = reader.fixed_change(self.ctx, name, metric, kind, days)
        return (v, "", how) if v is not None else (None, how, "")

    def _lumpy(self, s: pd.Series, days: int) -> bool:
        """The declared lumpy rule (config.LUMPY_SHARE) on either window of a `days`-on-`days` change."""
        fn = getattr(self.bw, "_lumpy_window", None)
        if fn is None or s.empty:
            return False
        end = s.index.max()
        try:
            return bool(fn(s, end - pd.Timedelta(days=days), end)
                        or fn(s, end - pd.Timedelta(days=2 * days), end - pd.Timedelta(days=days)))
        except Exception:  # noqa: BLE001
            return False

    def _dil_sums(self, pr: Project, days: int):
        parts = pr.series["out_parts"]
        if not parts:
            return None, "no outflow line is stored in $ a day"
        end = min(s.index.max() for s in parts)
        a = b = 0.0
        for s in parts:
            w, why = two_windows(s, days, end)
            if w is None:
                return None, why
            a, b = a + w[0], b + w[1]
        return (a, b), ""

    @staticmethod
    def dil_series(pr: Project) -> pd.Series:
        """The project's outflow lines added up by day, over the days every line holds."""
        parts = pr.series["out_parts"]
        return pd.concat(parts, axis=1).dropna().sum(axis=1) if parts else _empty()

    def _dil_change(self, pr: Project, days: int):
        w, why = self._dil_sums(pr, days)
        if w is None:
            return None, why
        if w[1] <= 0:
            return None, f"the earlier {days} days sum to 0, so there is no rate of change"
        return w[0] / w[1] - 1, ""

    @staticmethod
    def _growth_shift(s: pd.Series):
        """The 90-on-90 growth today minus the same growth 30 days earlier, in percentage points."""
        if s.empty:
            return None, "no stored daily series"
        end = s.index.max()
        now, w1 = flow_change(s, 90, end)
        then, w0 = flow_change(s, 90, end - pd.Timedelta(days=30))
        if now is None or then is None:
            return None, w1 or w0
        return (now - then) * 100, ""

    @staticmethod
    def _ratio_shift(stock: pd.Series, flow: pd.Series):
        """(stock ÷ trailing-90-day flow) on the flow's last day ÷ the same 30 days earlier − 1."""
        if stock.empty or flow.empty:
            return None, "the daily series behind it are not both stored"
        end = flow.index.max()
        then = end - pd.Timedelta(days=30)
        if end not in stock.index or then not in stock.index:
            return None, f"it needs a stored value on {then.date()} and on {end.date()}"
        f1, f0 = trailing_sum(flow, 90, end), trailing_sum(flow, 90, then)
        if f1 is None or f0 is None:
            return None, "it needs every day of the 120 days behind it, and some are not stored"
        if f1 <= 0 or f0 <= 0 or float(stock.loc[then]) == 0:
            return None, "the earlier figure is 0, so there is no rate of change"
        return (float(stock.loc[end]) / f1) / (float(stock.loc[then]) / f0) - 1, ""

    # ---- the Data label
    def _label(self, pr: Project) -> dict:
        return _core_data_label(self.ctx, pr.name)

    def label_counts(self) -> dict:
        return _core_label_counts(self.ctx)

    # ---- the all-project totals and their changes
    def _weekly(self, series: list, end=None):
        """(Σ across the series of 52 weekly sums to `end`, how many series, the week-end days). Only a series that
        holds every day of the 52 weeks and is not stale is in it."""
        live = [s for s in series if not s.empty and s.index.max() >= self.asof - pd.Timedelta(days=STALE_DAYS)]
        if not live:
            return [], 0, []
        end = min(s.index.max() for s in live) if end is None else end
        idx = pd.date_range(end - pd.Timedelta(days=7 * WEEKS - 1), end)
        used = [s.reindex(idx) for s in live]
        used = [u for u in used if not u.isna().any()]
        if not used:
            return [], 0, []
        tot = sum(u.to_numpy() for u in used)
        return [float(x) for x in tot.reshape(WEEKS, 7).sum(axis=1)], len(used), [idx[7 * i + 6] for i in range(WEEKS)]

    def _total_change(self, key: str, days: int, ps: list):
        """Σ of the last `days` ÷ Σ of the `days` before − 1, over the card set `ps` (each project on its own last day
        held). THE RULE (R45b, Jake 2026-12-10): the change is worked out on the card set only. A project of the set
        that does not hold every day of both windows is left out of the change, never estimated and never carried
        forward; the card says over how many of the set the change is, and the hover names the ones left out.
        (value, how many projects, the projects left out)."""
        a = b = 0.0
        short = []
        for p in ps:
            w, _why = two_windows(p.series[key], days) if key != "dil" else self._dil_sums(p, days)
            if w is None:
                short.append(p.name)
            else:
                a, b = a + w[0], b + w[1]
        n = len(ps) - len(short)
        if not n:
            return None, 0, short
        if b <= 0:
            return None, n, short
        return a / b - 1, n, short

    def _share_change(self, days: int, ps: list):
        """The share of revenue reaching holders over the last `days` minus the share over the `days` before, in
        percentage points, over the card set `ps`. The same rule as _total_change: a project of the set without
        every day of both windows on both lines is left out of the change, and named."""
        ra = rb = ha = hb = 0.0
        short = []
        for p in ps:
            if p.series["rev"].empty or p.series["hrev"].empty:
                short.append(p.name)
                continue
            end = min(p.series["rev"].index.max(), p.series["hrev"].index.max())
            r, _ = two_windows(p.series["rev"], days, end)
            h, _ = two_windows(p.series["hrev"], days, end)
            if r is None or h is None:
                short.append(p.name)
            else:
                ra, rb, ha, hb = ra + r[0], rb + r[1], ha + h[0], hb + h[1]
        n = len(ps) - len(short)
        if not n or ra <= 0 or rb <= 0:
            return None, n, short
        return (ha / ra - hb / rb) * 100, n, short

    def card_set(self) -> tuple[list, dict]:
        """THE FIVE CARDS' ONE PROJECT SET (R45b, Jake 2026-12-10): the projects that have every number the five cards
        need: revenue and holder revenue (the S13 lines, annualised), new supply in $ a year, and net holder yield.
        Returns (the set, {project left out: what it lacks})."""
        need = (("rev_ann", "revenue"), ("hrev_ann", "holder revenue"), ("new_supply", "new supply in $"),
                ("nhy", "net holder yield"))
        inside, out = [], {}
        for p in self.projects:
            lacks = [word for k, word in need if p.v.get(k) is None]
            if lacks:
                out[p.name] = lacks
            else:
                inside.append(p)
        return inside, out

    def _totals(self) -> dict:
        S, left = self.card_set()                          # one set for the five cards (R45b)
        P = S
        t: dict = {"set": S, "left": left}
        t["rev"] = t["hrev"] = t["share"] = t["supply"] = t["nhy"] = S
        t["nhy_pos"] = [p for p in S if p.v["nhy"] > 0]
        shares = sorted(p.v["hrev_ann"] / p.v["rev_ann"] for p in S if p.v["rev_ann"])
        k = len(shares)
        t["share_median"] = (None if not k else shares[k // 2] if k % 2 else (shares[k // 2 - 1] + shares[k // 2]) / 2)
        for key, name in (("rev", "rev"), ("hrev", "hrev"), ("dil", "supply")):
            for d in (30, 90):
                t[f"{name}_{d}"] = self._total_change(key, d, S)
        for d in (30, 90):
            t[f"share_{d}"] = self._share_change(d, S)
        t["rev_w"] = self._weekly([p.series["rev"] for p in P])
        t["hrev_w"] = self._weekly([p.series["hrev"] for p in P])
        both = [p for p in P if not p.series["rev"].empty and not p.series["hrev"].empty]
        t["share_w"] = ([], 0, [])
        if both:
            live = [p for p in both if min(p.series["rev"].index.max(), p.series["hrev"].index.max())
                    >= self.asof - pd.Timedelta(days=STALE_DAYS)]
            if live:
                end = min(min(p.series["rev"].index.max(), p.series["hrev"].index.max()) for p in live)
                idx = pd.date_range(end - pd.Timedelta(days=7 * WEEKS - 1), end)
                ok = [p for p in live if not p.series["rev"].reindex(idx).isna().any()
                      and not p.series["hrev"].reindex(idx).isna().any()]
                if ok:
                    r = sum(p.series["rev"].reindex(idx).to_numpy() for p in ok).reshape(WEEKS, 7).sum(axis=1)
                    h = sum(p.series["hrev"].reindex(idx).to_numpy() for p in ok).reshape(WEEKS, 7).sum(axis=1)
                    t["share_w"] = ([float(b / a) if a > 0 else None for a, b in zip(r, h)], len(ok),
                                    [idx[7 * i + 6] for i in range(WEEKS)])
        dil = []
        for p in P:
            parts = p.series["out_parts"]
            if parts:
                end = min(s.index.max() for s in parts)
                idx = pd.date_range(end - pd.Timedelta(days=7 * WEEKS + 6), end)
                got = [s.reindex(idx) for s in parts]
                if not any(g.isna().any() for g in got):
                    dil.append(sum(got))
        t["supply_w"] = self._weekly(dil)
        return t


# ====================================================================================================== the boards
@dataclass
class Board:
    key: str
    title: str
    definition: str
    fmt: str
    value: str                 # Project.v key
    helper: str                # the _home column that holds it
    desc: bool                 # True: highest first
    tint: str | None = None    # the concept whose confidence tint the value cell carries (None: computed here)
    bottom: bool = False       # Home also shows the bottom three
    change: str | None = None  # Project.v key of the 30-day change (None: level only)
    change_fmt: str = T.FMT_PCT_SIGNED
    change_head: str = "30d"
    level_only: str = ""       # why there is no 30-day change
    computed: bool = False
    home_top: int = 5          # R45d: how many from the top Home shows
    home_title: str = ""       # R45d: the card's title on Home, where it differs from the Leaderboards title


_YIELD_ONLY = ("The audit file works this out on one 90-day window. It is not stored as a daily series, so a 30-day "
               "change cannot be worked out.")
BOARDS = (
    Board("revenue", "Biggest businesses", "Revenue, annualised.", T.FMT_USD, "rev_ann", "D", True, tint="rev90",
          change="rev_30"),
    Board("growth", "Fastest growing", "Revenue, last 90 days on the 90 before.", T.FMT_PCT_SIGNED, "growth90", "T",
          True, change="growth90_30", change_fmt=PP_FMT, computed=True),
    Board("hvy", "Pays holders most", "Holder value yield: revenue reaching holders a year ÷ market cap.", T.FMT_PCT,
          "hvy", "O", True, tint="hvy", level_only=_YIELD_ONLY),
    Board("nhy", "Fairest after dilution", "Net holder yield: holder value yield minus dilution.", T.FMT_PCT_SIGNED,
          "nhy", "Q", True, tint="nhy", bottom=True, level_only=_YIELD_ONLY),
    Board("dil", "Least dilution", "Total dilution: new supply a year, % of free float.", T.FMT_PCT, "dil", "R", False,
          tint="dil", bottom=True, level_only=_YIELD_ONLY),
    Board("fdv_rev", "Cheapest on revenue", "FDV ÷ revenue. Computed here.", T.FMT_X, "fdv_rev", "I", False,
          change="fdv_rev_30", computed=True),
    Board("ffm_hrev", "Cheapest on what holders get", "Free-float market cap ÷ holder revenue. Computed here.", T.FMT_X,
          "ffm_hrev", "M", False, change="ffm_hrev_30", computed=True),
    Board("price", "Price movers", "Price change over 30 days.", T.FMT_PCT_SIGNED, "price_30", "U", True,
          change="price_90", change_head="90d", computed=True, bottom=True, home_top=3, home_title="Price, 30 days"),
)
# R45d (Jake 2026-12-10): "Price movers card: show the top three and the bottom three, titled 'Price, 30 days'. In a
# falling market the top five are all red." The Leaderboards tab keeps the full list under its own title.


def ranked(model: Model, b: Board) -> tuple[list, list]:
    """([projects with a number, best first], [projects without one, by name])."""
    have = [p for p in model.projects if p.v.get(b.value) is not None]
    have.sort(key=lambda p: (-p.v[b.value] if b.desc else p.v[b.value], p.name))
    return have, [p for p in model.projects if p.v.get(b.value) is None]


def bar(value: float, top: float) -> str:
    if not top or value is None:
        return ""
    return "█" * max(1, round(abs(value) / top * BAR_LEN)) if value else ""


def board_scale(model: Model, b: Board) -> float:
    vals = [abs(p.v[b.value]) for p in model.projects if p.v.get(b.value) is not None]
    return max(vals) if vals else 0.0


def tint_of(p: Project, b: Board):
    c = p.cells.get(b.tint) if b.tint else None
    if c is None or not c.fill:
        return None
    if c.fill in (T.TINT_VERIFIED, T.TINT_CAVEAT, T.TINT_NOT_USABLE):
        return c.fill
    return T.TINT_FROM_LIGHT.get(c.fill)


def value_note(p: Project, b: Board) -> str:
    """The hover note of a board value: what it is and where it comes from."""
    mets = p.tags.get("metrics", {})
    if b.key == "revenue":
        return (f"Revenue over the last 90 days × 365 ÷ the {int(p.v['rev_days'])} days the series covers. It is the "
                f"revenue line on {p.cells['rev90'].tab}. Full working: audit file, {CP}, REVENUE Q0 ($) — S13.")
    if b.key == "growth":
        return ("Revenue over the last 90 days held ÷ revenue over the 90 days before, minus 1. Worked out here from "
                f"the stored daily revenue series ({mets.get('rev')})."
                + (" Most of one window falls on one or two days, so read it as lumpy." if p.v.get("lumpy") else ""))
    if b.key == "fdv_rev":
        return (f"FDV ({T.usd(p.v['fdv'])}) ÷ revenue, annualised ({T.usd(p.v['rev_ann'])}). Computed here from the "
                f"FDV cell on {p.cells['fdv'].tab} and the revenue line on {p.cells['rev90'].tab}.")
    if b.key == "ffm_hrev":
        ff, px = p.audit.get("ff"), p.audit.get("px")
        return (f"Free float ({T.tokens(p.v['ff_tokens'])} tokens) × price ÷ holder revenue, annualised "
                f"({T.usd(p.v['hrev_ann'])}). Computed here. Full working: audit file, {ff.sheet}!{ff.coord} and "
                f"{px.sheet}!{px.coord}.")
    if b.key == "price":
        return "Price on the last day held ÷ the price 30 days earlier, minus 1. Worked out here from the stored daily price series."
    c = p.cells.get(b.tint)
    m = _WORKING.search(c.comment or "") if c is not None else None
    return (f"{b.definition} It is the cell on {c.tab}." + (f" Full working: {m.group(1)}." if m else ""))


# ====================================================================================================== drawing
_SIDE = Side(style="thin", color=T.CARD_BORDER)


def al(**kw) -> Alignment:
    """An alignment. An indent needs an explicit horizontal side to show in LibreOffice."""
    if kw.get("indent") and not kw.get("horizontal"):
        kw["horizontal"] = "left"
    return Alignment(**kw)


def fmt_for(fmt: str, value) -> str:
    """The format of one value: a $ figure of exactly 0 reads $0, not $0.0k."""
    return "$0" if fmt == T.FMT_USD and value == 0 else fmt


def put(ws, r, c1, c2, value, font=None, align=None, fmt=None, r2=None):
    if c2 > c1 or (r2 and r2 > r):
        ws.merge_cells(start_row=r, start_column=c1, end_row=r2 or r, end_column=c2)
    cell = ws.cell(r, c1, value)
    cell.font = font or T.font()
    cell.alignment = align or T.ALIGN_LEFT
    if fmt:
        cell.number_format = fmt
    for rr in range(r, (r2 or r) + 1):                      # a written cell loses the column's dark fill: give it back
        for cc in range(c1, c2 + 1):
            ws.cell(rr, cc).fill = T.FILL_BG
    return cell


def simple_fmt(fmt: str) -> str:
    """The theme's number format for a quoted cell: the reader's own format can carry words that do not fit a card."""
    f = str(fmt or "")
    if "%" in f:
        return T.FMT_PCT_SIGNED if f.startswith("+") else T.FMT_PCT
    if '"x' in f:
        return T.FMT_X
    if "$" in f:
        return T.FMT_USD
    return f or "General"


def note(cell, text: str, w: int = 340, h: int = 130) -> None:
    if text:
        cell.comment = Comment(text[:1800], "Wiston", width=w, height=h)


def frame(ws, r1, c1, r2, c2) -> None:
    """A card: card fill on every cell without a tint, a thin border round the block."""
    for r in range(r1, r2 + 1):
        for c in range(c1, c2 + 1):
            cell = ws.cell(r, c)
            if cell.fill is None or cell.fill.fill_type is None or cell.fill.fgColor.rgb[-6:] == T.BG:
                cell.fill = T.FILL_CARD
            b = cell.border
            cell.border = Border(left=_SIDE if c == c1 else b.left, right=_SIDE if c == c2 else b.right,
                                 top=_SIDE if r == r1 else b.top, bottom=_SIDE if r == r2 else b.bottom)


def link(cell, tab: str, row: int | None, col: str = "A") -> None:
    if tab and row:
        if isinstance(cell.value, str) and not cell.value.startswith("="):
            cell.value = '="' + cell.value.replace('"', '""') + '"'    # a formula keeps its own font in LibreOffice
        cell.hyperlink = Hyperlink(ref=cell.coordinate, location=f"{quote(tab)}!{col}{row}",
                                   display=None)


def height(ws, r, h) -> None:
    ws.row_dimensions[r].height = h


def lines_for(text: str, width_units: float) -> int:
    return max(1, math.ceil(len(str(text)) / max(8.0, width_units * 0.95)))


def sign_colour(v) -> str:
    return T.MUTED if v is None or v == 0 else T.UP if v > 0 else T.DOWN


def section(ws, r: int, text: str, c1: int = C0, c2: int = C0 + NCOLS - 1) -> int:
    put(ws, r, c1, c2, text, T.font(13, bold=True))
    height(ws, r, 26)
    return r + 1


def dark_chart(ch) -> None:
    from openpyxl.chart.shapes import GraphicalProperties  # noqa: PLC0415
    ch.graphical_properties = GraphicalProperties(solidFill=T.CARD)
    ch.graphical_properties.line.noFill = True
    ch.plot_area.graphicalProperties = GraphicalProperties(solidFill=T.CARD)
    ch.plot_area.graphicalProperties.line.noFill = True
    ch.legend = None


def axis_text(ax, size: int = 800) -> None:
    from openpyxl.chart.shapes import GraphicalProperties  # noqa: PLC0415
    from openpyxl.chart.text import RichText                # noqa: PLC0415
    from openpyxl.drawing.text import CharacterProperties, Paragraph, ParagraphProperties  # noqa: PLC0415
    cp = CharacterProperties(sz=size, solidFill=T.MUTED)
    ax.delete = False
    ax.txPr = RichText(p=[Paragraph(pPr=ParagraphProperties(defRPr=cp), endParaRPr=cp)])
    ax.graphicalProperties = GraphicalProperties()
    ax.graphicalProperties.line.noFill = True


# ====================================================================================================== the helper sheet
class Helper:
    """`_home`: one row a project (the numbers Home and Leaderboards compute), the totals, the chart ranges."""
    HEAD = ("project", "revenue S13 90d", "days covered", "revenue annualised", "holder revenue S13 90d", "days covered",
            "holder revenue annualised", "FDV", "FDV / revenue", "free float tokens", "price", "free-float market cap",
            "free-float market cap / holder revenue", "new supply $ a year", "holder value yield",
            "dilution % of market cap", "net holder yield", "total dilution % of float", "payout ratio",
            "revenue growth 90d on 90d", "price 30d", "price 90d", "in the five cards' set")
    SET_COL = 23                               # column W
    TOT_K, TOT_V = 25, 26                      # columns Y, Z
    WK = 28                                    # column AB: week, then revenue, holder revenue, share, new supply
    FC = 34                                    # column AH: the featured chart's names, yield, dilution

    def __init__(self, wb, model: Model):
        self.ws = ws = wb.create_sheet(HELPER)
        ws.sheet_state = "hidden"
        self.m = model
        self.tot: dict = {}
        for i, h in enumerate(self.HEAD, 1):
            ws.cell(1, i, h)
        for p in model.projects:
            self._row(p)
        self._totals()
        self._weeks()

    def ref(self, p: Project, col: str) -> str:
        return f"{HELPER}!${col}${p.row}"

    def _row(self, p: Project) -> None:
        ws, r, v = self.ws, p.row, p.v
        ws.cell(r, 1, p.name)

        def quote_cell(col: int, concept: str):
            c = p.cells.get(concept)
            if c is not None and c.num is not None:
                ws.cell(r, col, f"={c.ref}")

        quote_cell(2, "rev90")
        if v["rev_ann"] is not None:
            ws.cell(r, 3, v["rev_days"])
            ws.cell(r, 4, f"=B{r}*365/C{r}")
        quote_cell(5, "hrev90")
        if v["hrev_ann"] is not None:
            ws.cell(r, 6, v["hrev_days"])
            ws.cell(r, 7, f"=E{r}*365/F{r}")
        quote_cell(8, "fdv")
        if v["fdv_rev"] is not None:
            ws.cell(r, 9, f"=H{r}/D{r}")
        if v["ffm"] is not None:
            ws.cell(r, 10, v["ff_tokens"])
            ws.cell(r, 11, v["px"])
            ws.cell(r, 12, f"=J{r}*K{r}")
        if v["ffm_hrev"] is not None:
            ws.cell(r, 13, f"=L{r}/G{r}")
        if v["new_supply"] is not None:
            ws.cell(r, 14, v["new_supply"])
        for col, concept in ((15, "hvy"), (16, "dil_mc"), (17, "nhy"), (18, "dil"), (19, "payout")):
            quote_cell(col, concept)
        for col, k in ((20, "growth90"), (21, "price_30"), (22, "price_90")):
            if v.get(k) is not None:
                ws.cell(r, col, v[k])

    def _set(self, key: str, value) -> str:
        r = len(self.tot) + 2
        self.ws.cell(r, self.TOT_K, key)
        self.ws.cell(r, self.TOT_V, value)
        self.tot[key] = f"{HELPER}!${get_column_letter(self.TOT_V)}${r}"
        return self.tot[key]

    def _totals(self) -> None:
        t = self.m.totals

        def plus(ps, col):
            return "+".join(f"{col}{p.row}" for p in ps)

        self._set("revenue, all projects, annualised", f"={plus(t['rev'], 'D')}" if t["rev"] else None)
        self._set("paid to holders, annualised", f"={plus(t['hrev'], 'G')}" if t["hrev"] else None)
        self._set("share of revenue reaching holders",
                  f"=({plus(t['share'], 'G')})/({plus(t['share'], 'D')})" if t["share"] else None)
        self._set("new supply, $ a year", f"={plus(t['supply'], 'N')}" if t["supply"] else None)
        last = self.m.projects[-1].row if self.m.projects else 2
        for p in t["set"]:                                 # column W marks the five cards' one project set
            self.ws.cell(p.row, self.SET_COL, 1)
        L = get_column_letter(self.SET_COL)
        self._set("paying holders more than they dilute", f'=COUNTIFS({L}2:{L}{last},1,Q2:Q{last},">0")')
        self._set("share of revenue reaching holders, median project", t["share_median"])
        for k in ("rev_30", "rev_90", "hrev_30", "hrev_90", "share_30", "share_90", "supply_30", "supply_90"):
            self._set(k, t[k][0])

    def _weeks(self) -> None:
        ws, t = self.ws, self.m.totals
        self.weeks = {}
        for j, key in enumerate(("rev_w", "hrev_w", "share_w", "supply_w")):
            vals, n, days = t[key]
            col = self.WK + 1 + j
            ws.cell(1, col, key)
            for i, x in enumerate(vals):
                ws.cell(2 + i, self.WK, days[i].date().isoformat())
                if x is not None:
                    ws.cell(2 + i, col, x)
            self.weeks[key] = (col, len(vals), n)

    def featured(self, rows: list) -> tuple[int, int]:
        ws = self.ws
        ws.cell(1, self.FC, "featured chart")
        for i, p in enumerate(rows):
            ws.cell(2 + i, self.FC, p.name)
            ws.cell(2 + i, self.FC + 1, f"=O{p.row}")
            ws.cell(2 + i, self.FC + 2, f"=P{p.row}")
        return 2, 1 + len(rows)


# ====================================================================================================== the page
class Home:
    def __init__(self, wb, model: Model, helper: Helper, anchors: dict, cards, omitted, min_cards: int):
        self.wb, self.m, self.h = wb, model, helper
        self.anchors = anchors or {}
        self.cards, self.omitted, self.min_cards = cards, omitted, min_cards
        self.chips: list = []
        self.ws = ws = wb.create_sheet(SHEET, 0)
        T.dark_sheet(ws, last_col=60, headings=False)
        ws.column_dimensions["A"].width = 1.6
        for c in range(C0, C0 + NCOLS):
            ws.column_dimensions[get_column_letter(c)].width = COL_W
        ws.column_dimensions[get_column_letter(C0 + NCOLS)].width = 1.6
        r = self._title(1)
        r = self._number_cards(r)
        r = self._chart_and_feed(r + 1)
        r = self._boards(r + 1)
        r = self._insights(r + 1)
        r = self._health(r + 1)
        put(ws, r + 1, C0, C0 + NCOLS - 1, T.LEGEND, T.label_font())
        self.last_row = r + 1
        ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
        ws.page_setup.orientation = "landscape"
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
        ws.page_margins.left = ws.page_margins.right = ws.page_margins.top = ws.page_margins.bottom = 0.2
        ws.print_area = f"A1:{get_column_letter(C0 + NCOLS)}{self.last_row + 1}"
        ws.sheet_view.zoomScale = 90

    # ---- 1. title bar
    def _title(self, r: int) -> int:
        ws, m = self.ws, self.m
        height(ws, r, 8)
        put(ws, r + 1, C0, C0 + 7, TITLE, T.font(T.SIZE_TITLE + 2, bold=True))
        n = m.label_counts()
        text = (f"As of {m.asof.date()}  ·  {m.n} projects  ·  Data: Good {n.get('Good', 0)} · OK {n.get('OK', 0)} · "
                f"Thin {n.get('Thin', 0)}")
        c = put(ws, r + 1, C0 + 8, C0 + NCOLS - 1, text, T.font(10, color=T.MUTED),
                al(horizontal="right", vertical="center"))
        note(c, "The Data label counts each project's headline numbers. Good: all are sound, or all but one. OK: more "
                "than half are. Thin: half or fewer, or the category's key number is waiting on data.")
        height(ws, r + 1, 30)
        height(ws, r + 2, 8)
        return r + 3

    # ---- 2. the five number cards
    def _number_cards(self, r: int) -> int:
        ws, m, t, tot = self.ws, self.m, self.m.totals, self.h.tot
        N = m.n

        S, left = t["set"], t["left"]
        n_set = len(S)
        out_line = ("Left out: " + "; ".join(f"{k} (no {', no '.join(v)})" for k, v in left.items()) + "."
                    if left else "")
        twins = [p.name for p in S if p.tags["metrics"].get("rev") == p.tags["metrics"].get("hrev")]
        same = (f"For {', '.join(twins)} the two lines are one series, so the share there is 100% by definition. "
                if twins else "")
        med = t.get("share_median")
        cards = [
            dict(label="Revenue, all projects, annualised", ref=tot["revenue, all projects, annualised"],
                 has=bool(S), fmt=T.FMT_USD, ch=("rev_30", "rev_90"), chfmt=T.FMT_PCT_SIGNED, week="rev_w",
                 note="Each project's revenue line over the last 90 days × 365 ÷ the days its series covers, added up "
                      "over the projects these five cards cover. A project with no revenue line is left out, never "
                      "counted as 0."),
            dict(label="Paid to holders, annualised", ref=tot["paid to holders, annualised"], has=bool(S),
                 fmt=T.FMT_USD, ch=("hrev_30", "hrev_90"), chfmt=T.FMT_PCT_SIGNED, week="hrev_w",
                 note="Each project's holder revenue line (burns, buybacks and payouts to stakers or lockers) over the "
                      "last 90 days × 365 ÷ the days its series covers, added up over the same projects."),
            dict(label="Share of revenue reaching holders", ref=tot["share of revenue reaching holders"],
                 has=bool(S), fmt=T.FMT_PCT, ch=("share_30", "share_90"), chfmt=PP_FMT, week="share_w",
                 sub=(f"median project: {W.pct(med)}" if med is not None else ""),
                 sub_note=("The middle of the projects' own shares, holder revenue ÷ revenue, over the same "
                           f"{n_set} projects. The total above is weighted by revenue, so the largest project moves "
                           "it most. Computed here."),
                 note="Holder revenue ÷ revenue, both annualised, added up over the same projects. " + same),
            dict(label="New supply, $ a year", ref=tot["new supply, $ a year"], has=bool(S), fmt=T.FMT_USD,
                 ch=("supply_30", "supply_90"), chfmt=T.FMT_PCT_SIGNED, week="supply_w",
                 note="Total dilution in dollars: every new token a year (emissions, incentives, grants and unlocks), "
                      "each day's tokens at that day's price, added up over the same projects. "
                      f"Full working: audit file, {CP}, the six Outflow columns."),
            dict(label="Paying holders more than they dilute", ref=tot["paying holders more than they dilute"],
                 has=True, fmt=f'0" of {n_set}"', ch=None, week=None,
                 note="The number of these projects whose net holder yield is above zero."),
        ]
        # the one "N of 20" line for the row, the projects left out named on hover
        line = put(ws, r, C0, C0 + NCOLS - 1,
                   f"These five cards cover {n_set} of {N} projects: those with revenue, holder revenue, new supply "
                   "and net holder yield." + ("  Hover for the ones left out." if left else ""),
                   T.font(9, color=T.MUTED), al(vertical="center", indent=1))
        note(line, (f"The cards add up the same {n_set} projects, so the five numbers can be read together. "
                    + out_line), w=420, h=200)
        height(ws, r, 18)
        r += 1
        top = r
        rows = dict(label=r, big=r + 1, sub=r + 2, ch=r + 3, chart=r + 4, foot=r + 8)
        height(ws, rows["label"], 20)
        height(ws, rows["big"], 36)
        height(ws, rows["sub"], 16)
        height(ws, rows["ch"], 18)
        for k in range(4):
            height(ws, rows["chart"] + k, 15)
        height(ws, rows["foot"], 16)
        for i, cd in enumerate(cards):
            c0 = C0 + 4 * i
            put(ws, rows["label"], c0, c0 + 3, cd["label"], T.label_font(), al(vertical="bottom", indent=1))
            if cd["has"]:
                big = put(ws, rows["big"], c0, c0 + 3, f"={cd['ref']}", T.card_number_font(),
                          al(vertical="center", indent=1), cd["fmt"])
                self.chips.append(big)
            else:
                big = put(ws, rows["big"], c0, c0 + 3, DASH, T.font(T.SIZE_CARD_NUMBER, bold=True, color=T.MUTED),
                          al(vertical="center", indent=1))
            note(big, cd["note"])
            if cd.get("sub"):
                sc = put(ws, rows["sub"], c0, c0 + 3, cd["sub"], T.font(10, color=T.TEXT),
                         al(vertical="center", indent=1))
                note(sc, cd["sub_note"])
            if cd["ch"]:
                for j, key in enumerate(cd["ch"]):
                    val, n, why = t[key]
                    days = key.rsplit("_", 1)[1]
                    put(ws, rows["ch"], c0 + 2 * j, c0 + 2 * j, f"{days}d", T.label_font(),
                        al(horizontal="right", vertical="center"))
                    short = ", ".join(why)
                    left_out = (f" Left out of the change, without every day of both windows: {short}. They are in "
                                "the level. Nothing is estimated." if why else "")
                    cd.setdefault("ch_n", []).append(n)
                    if val is None:
                        c = put(ws, rows["ch"], c0 + 2 * j + 1, c0 + 2 * j + 1, DASH, T.font(10, color=T.MUTED))
                        note(c, f"Level only. No project of the {n_set} holds every day of both {days}-day windows, "
                                "or the earlier window sums to 0." + left_out)
                    else:
                        c = put(ws, rows["ch"], c0 + 2 * j + 1, c0 + 2 * j + 1, f"={tot[key]}",
                                T.font(10, bold=True, color=sign_colour(val)), fmt=cd["chfmt"])
                        self.chips.append(c)
                        base = (f"The last {days} days held against the {days} days before, over {n} of the "
                                f"{n_set} projects the cards cover.")
                        note(c, base + (" In percentage points." if cd["chfmt"] == PP_FMT else "") + left_out)
            else:
                c = put(ws, rows["ch"], c0, c0 + 3, "level only", T.label_font(), al(vertical="center", indent=1))
                note(c, "Net holder yield is worked out on one 90-day window in the audit file. It is not stored as a "
                        "daily series, so a 30-day or 90-day change of this count cannot be worked out.")
            if cd["week"]:
                col, k, n = self.h.weeks[cd["week"]]
                ns = sorted(set(cd.get("ch_n") or [0]))
                chg = f"changes: {' and '.join(map(str, ns))} of {n_set}"
                if k:
                    self._mini(col, k, f"{get_column_letter(c0)}{rows['chart']}")
                    foot = f"{chg}  ·  chart: {n} of {n_set}, 12 months"
                else:
                    foot = f"{chg}  ·  no 12-month daily series"
            else:
                names = ", ".join(p.name for p in t["nhy_pos"]) or "none"
                put(ws, rows["chart"], c0, c0 + 3, names, T.font(10), al(wrap_text=True, vertical="top", indent=1),
                    r2=rows["chart"] + 3)
                foot = ""
            put(ws, rows["foot"], c0, c0 + 3, foot, T.font(8, color=T.MUTED), al(vertical="center", indent=1))
            frame(ws, top, c0, rows["foot"], c0 + 3)
        height(ws, rows["foot"] + 1, 10)
        return rows["foot"] + 1

    def _mini(self, col: int, n: int, anchor: str) -> None:
        from openpyxl.chart import AreaChart, Reference    # noqa: PLC0415
        from openpyxl.chart.shapes import GraphicalProperties  # noqa: PLC0415
        ch = AreaChart()
        ch.add_data(Reference(self.h.ws, min_col=col, min_row=2, max_row=1 + n), titles_from_data=False)
        dark_chart(ch)
        s = ch.series[0]
        s.graphicalProperties = GraphicalProperties(solidFill=T.CHART_SERIES[0])
        s.graphicalProperties.line.solidFill = T.CHART_SERIES[0]
        ch.x_axis.delete = ch.y_axis.delete = True
        ch.y_axis.majorGridlines = None
        ch.height, ch.width = 2.05, 6.6
        self.ws.add_chart(ch, anchor)

    # ---- 3. the featured chart and the feed
    def _chart_and_feed(self, r: int) -> int:
        ws, m = self.ws, self.m
        left2, right1 = C0 + 12, C0 + 13
        last = C0 + NCOLS - 1
        put(ws, r, C0, left2, "What holders get against what dilutes them", T.font(13, bold=True),
            al(vertical="center", indent=1))
        put(ws, r, right1, last, "What changed", T.font(13, bold=True), al(vertical="center", indent=1))
        height(ws, r, 26)
        put(ws, r + 1, C0, C0 + 3, "■ Holder value yield", T.font(9, color=T.UP), al(vertical="center", indent=1))
        put(ws, r + 1, C0 + 4, C0 + 7, "■ Dilution, % of market cap", T.font(9, color=T.DOWN))
        put(ws, r + 1, C0 + 8, left2, "sorted by net holder yield, best first", T.label_font())
        put(ws, r + 1, right1, last, "The biggest moves over 30 days, from the stored daily series", T.label_font(),
            al(vertical="center", indent=1))
        height(ws, r + 1, 16)
        shown = sorted((p for p in m.projects if p.v["hvy"] is not None and p.v["dil_mc"] is not None
                        and p.v["nhy"] is not None), key=lambda p: (-p.v["nhy"], p.name))
        hidden = [p for p in m.projects if p not in shown]
        items = feed_items(m)
        actions = action_lines(m)
        body = max(22, 2 * len(items) + 2 * len(actions) + 1)
        top = r + 2
        for k in range(body):
            height(ws, top + k, 17)
        if shown:
            self._featured(shown, f"{get_column_letter(C0)}{top}", body)
        else:
            put(ws, top, C0, left2, "No project has both numbers on this build.", T.label_font(),
                al(vertical="center", indent=1))
        rr = top
        for line in actions:
            c = put(ws, rr, right1, last, line, T.font(10, bold=True, color=T.CAVEAT),
                    al(wrap_text=True, vertical="top", indent=1), r2=rr + 1)
            note(c, "The build's run log raised this line. It needs a person to act.")
            rr += 2
        for it in items:
            c = put(ws, rr, right1, right1 + 1, it["name"], T.font(10, bold=True, underline="single"),
                    al(vertical="top", indent=1), r2=rr + 1)
            link(c, it["tab"], it["row"])
            s = put(ws, rr, right1 + 2, last, it["text"], T.font(10, color=sign_colour(it["value"])),
                    al(wrap_text=True, vertical="top"), r2=rr + 1)
            note(s, it["note"])
            rr += 2
        if not items and not actions:
            put(ws, rr, right1, last, "No 30-day move can be worked out from the stored daily series on this build.",
                T.label_font(), al(wrap_text=True, vertical="top", indent=1), r2=rr + 1)
        foot = top + body
        text = ("Not in the chart, no net holder yield: " + ", ".join(p.name for p in hidden) + "."
                if hidden else "Every project is in the chart.")
        c = put(ws, foot, C0, left2, text, T.font(8, color=T.MUTED), al(vertical="center", indent=1))
        note(c, " ".join(f"{p.name}: {first_sentences(p.why.get('nhy') or p.why.get('hvy') or '', 1, 150)}"
                         for p in hidden)[:1700])
        put(ws, foot, right1, last, "A change needs every day of both 30-day windows. A lumpy window is left out.",
            T.font(8, color=T.MUTED), al(vertical="center", indent=1))
        height(ws, foot, 16)
        frame(ws, r, C0, foot, left2)
        frame(ws, r, right1, foot, last)
        height(ws, foot + 1, 10)
        return foot + 1

    def _featured(self, shown: list, anchor: str, body_rows: int) -> None:
        from openpyxl.chart import BarChart, Reference     # noqa: PLC0415
        from openpyxl.chart.shapes import GraphicalProperties  # noqa: PLC0415
        hs = self.h.ws
        r1, r2 = self.h.featured(shown)
        ch = BarChart()
        ch.type, ch.grouping = "bar", "clustered"
        ch.add_data(Reference(hs, min_col=Helper.FC + 1, min_row=r1, max_row=r2), titles_from_data=False)
        ch.add_data(Reference(hs, min_col=Helper.FC + 2, min_row=r1, max_row=r2), titles_from_data=False)
        ch.set_categories(Reference(hs, min_col=Helper.FC, min_row=r1, max_row=r2))
        dark_chart(ch)
        for s, col in zip(ch.series, (T.UP, T.DOWN)):
            s.graphicalProperties = GraphicalProperties(solidFill=col)
            s.graphicalProperties.line.noFill = True
        axis_text(ch.x_axis, 900)
        axis_text(ch.y_axis, 800)
        ch.y_axis.majorGridlines.spPr = GraphicalProperties()
        ch.y_axis.majorGridlines.spPr.line.solidFill = T.GRIDLINE
        ch.y_axis.number_format = "0%"
        ch.x_axis.scaling.orientation = "maxMin"           # the best net holder yield at the top
        ch.y_axis.crosses = "max"                          # the % axis at the bottom
        ch.gapWidth = 60
        ch.height = body_rows * 17 / 28.35 - 0.6           # 17-point rows, in cm
        ch.width = 13 * (COL_W * 7 + 5) / 96 * 2.54 - 0.5
        self.ws.add_chart(ch, anchor)

    # ---- 4. the eight leaderboard cards
    def _boards(self, r: int) -> int:
        ws, m = self.ws, self.m
        r = section(ws, r, "Leaderboards")
        for band in (BOARDS[:4], BOARDS[4:]):
            extra = any(b.bottom for b in band)
            rows = 2 + 5 + (4 if extra else 0) + 1
            for i, b in enumerate(band):
                self._board_card(b, r, C0 + 5 * i, extra)
            height(ws, r, 22)
            height(ws, r + 1, 28)
            for k in range(2, rows):
                height(ws, r + k, 17)
            r += rows
        height(ws, r, 10)
        return r

    def _board_card(self, b: Board, r: int, c0: int, extra: bool) -> None:
        ws, m = self.ws, self.m
        have, none = ranked(m, b)
        scale = board_scale(m, b)
        put(ws, r, c0, c0 + 4, b.home_title or b.title, T.font(11, bold=True), al(vertical="center", indent=1))
        c = put(ws, r + 1, c0, c0 + 4, b.definition, T.label_font(), al(wrap_text=True, vertical="top", indent=1))
        if b.computed and b.key in ("fdv_rev", "ffm_hrev"):
            note(c, "Computed here: this ratio is worked out in the reader from frozen cells, so it carries no tint.")
        rr = r + 2
        for p in have[:b.home_top]:
            self._board_row(b, p, rr, c0, scale)
            rr += 1
        rr = r + 2 + b.home_top
        if b.bottom:
            put(ws, rr, c0, c0 + 4, "Bottom three", T.label_font(), al(vertical="bottom", indent=1))
            for p in have[b.home_top:][-3:]:
                rr += 1
                self._board_row(b, p, rr, c0, scale)
        last = r + 7 + (4 if extra else 0)
        n_text = "" if not none else f"   ·   {len(have)} of {m.n} have a number"
        c = put(ws, last, c0, c0 + 4, "View all →" + n_text, T.font(9, color=T.CHART_SERIES[2]),
                al(vertical="center", indent=1))
        link(c, BOARDS_SHEET, *self.anchors.get(b.key, (None, "A")))
        frame(ws, r, c0, last, c0 + 4)

    def _board_row(self, b: Board, p: Project, r: int, c0: int, scale: float) -> None:
        ws = self.ws
        n = put(ws, r, c0, c0 + 1, p.name, T.font(10), al(vertical="center", indent=1))
        link(n, p.cat_tab, p.cat_row)
        v = put(ws, r, c0 + 2, c0 + 2, f"={self.h.ref(p, b.helper)}", T.font(10, bold=True), T.ALIGN_RIGHT,
                fmt_for(b.fmt, p.v[b.value]))
        self.chips.append(v)
        tint = tint_of(p, b)
        if tint:
            v.fill = T.fill(tint)
        note(v, value_note(p, b))
        val = p.v[b.value]
        lumpy = b.key == "growth" and p.v.get("lumpy")
        put(ws, r, c0 + 3, c0 + 4, " " + bar(val, scale) + (" lumpy" if lumpy else ""),
            T.font(9, color=T.CAVEAT if lumpy else T.DOWN if val < 0 else T.UP), al(vertical="center"))

    # ---- 5. Insights: the Highlights cards, restyled
    def _insights(self, r: int) -> int:
        import highlights                                  # noqa: PLC0415
        ws = self.ws
        r = section(ws, r, "Insights")
        last = C0 + NCOLS - 1
        if len(self.cards) < self.min_cards:
            put(ws, r, C0, last, highlights.FLOOR_NOTE, T.font(10, bold=True), al(vertical="center", indent=1))
            rr = r + 1
            for text in highlights.floor_lines(self.cards, self.omitted, self.min_cards):
                put(ws, rr, C0, last, text.strip(), T.font(9, color=T.MUTED),
                    al(wrap_text=True, vertical="top", indent=2 if text.startswith("  ") else 1))
                height(ws, rr, 13 * lines_for(text, NCOLS * COL_W) + 3)
                rr += 1
            frame(ws, r, C0, rr - 1, last)
            return rr
        shown = [c for c in self.cards if c.cid not in INSIGHTS_DROPPED]
        plain = [c for c in shown if c.table is None]
        i = 0
        for k in insight_rows(len(plain)):
            r = self._insight_pair(r, plain[i:i + k])
            i += k
        for card in (c for c in shown if c.table is not None):
            r = self._insight_table(r, card)
        return r

    def _chip(self, r: int, c0: int, chip) -> None:
        ws, ref = self.ws, chip.ref
        put(ws, r, c0, c0 + 1, chip.label, T.font(8, color=T.MUTED),
            al(wrap_text=True, vertical="bottom", horizontal="left", indent=1))
        isnum = _num(ref.value) is not None
        cell = put(ws, r + 1, c0, c0 + 1, ref.formula if isnum else DASH,
                   T.font(15, bold=True) if isnum else T.font(15, bold=True, color=T.MUTED),
                   al(horizontal="left", vertical="center", indent=1), simple_fmt(ref.fmt) if isnum else None)
        src = ref.cell
        if isnum and src.fill is not None and src.fill.fill_type == "solid":
            hexv = src.fill.fgColor.rgb[-6:]
            tint = T.TINT_FROM_LIGHT.get(hexv)
            if tint:
                for c in (c0, c0 + 1):
                    ws.cell(r + 1, c).fill = T.fill(tint)
        if isnum:
            self.chips.append(cell)
            note(cell, f"{ref.header}, {ref.project}. It is the cell on {ref.tab}. Hover that cell for its working.")
        else:
            lead = first_sentences(src.comment.text if src.comment else "", 1, 200)
            note(cell, f"{ref.header}, {ref.project}: {plain_code(ref.value)}." + (f" {lead}" if lead else ""))

    def _insight_pair(self, r: int, pair: list) -> int:
        """One row of Insights cards. The row is split into len(pair) cards that fill the 20 columns whole."""
        import highlights                                  # noqa: PLC0415
        ws = self.ws
        widths = card_widths(len(pair))
        per = [max(1, wd // 2) for wd in widths]           # a chip is two columns wide
        bands = max(len(highlights._chunks(c.chips, n)) for c, n in zip(pair, per))
        r_read = r + 1 + 2 * bands
        r_cav, r_link = r_read + 1, r_read + 2
        height(ws, r, max(24 if lines_for(c.headline, wd * COL_W) <= 1 else 38 for c, wd in zip(pair, widths)))
        for b in range(bands):
            height(ws, r + 1 + 2 * b, 26)
            height(ws, r + 2 + 2 * b, 26)
        h_read = h_cav = 17
        c0 = C0
        for card, wd, n in zip(pair, widths, per):
            c1 = c0 + wd - 1
            w = wd * COL_W
            put(ws, r, c0, c1, card.headline, T.font(11, bold=True),
                al(wrap_text=True, vertical="center", indent=1))
            for b, chunk in enumerate(highlights._chunks(card.chips, n)):
                for k, chip in enumerate(chunk):
                    self._chip(r + 1 + 2 * b, c0 + 2 * k, chip)
            put(ws, r_read, c0, c1, f"Reading: {W.tab_words(card.reading)}", T.font(10), al(wrap_text=True, vertical="top", indent=1))
            h_read = max(h_read, 14 * lines_for("Reading: " + card.reading, w) + 4)
            if card.caveat_formula:
                cell = put(ws, r_cav, c0, c1, card.caveat_formula, T.font(10, color=T.CAVEAT),
                           al(wrap_text=True, vertical="top", indent=1))
                card.facts["_caveat_cell"] = cell
                self.chips.append(cell)
                h_cav = max(h_cav, 14 * (lines_for(card.caveat, w) + 1) + 4)
            elif card.caveat:
                put(ws, r_cav, c0, c1, f"Caveat: {W.tab_words(card.caveat)}", T.font(10, color=T.CAVEAT),
                    al(wrap_text=True, vertical="top", indent=1))
                h_cav = max(h_cav, 14 * lines_for("Caveat: " + card.caveat, w) + 4)
            c = put(ws, r_link, c0, c1, f"Open {card.link_tab} →", T.font(9, color=T.CHART_SERIES[2]),
                    al(vertical="center", indent=1))
            link(c, card.link_tab, card.link_row)
            frame(ws, r, c0, r_link, c1)
            c0 = c1 + 1
        height(ws, r_read, h_read)
        height(ws, r_cav, h_cav)
        height(ws, r_link, 18)
        return r_link + 1

    def _insight_table(self, r: int, card) -> int:
        ws, t = self.ws, card.table
        last = C0 + NCOLS - 1
        put(ws, r, C0, last, card.headline, T.font(11, bold=True), al(vertical="center", indent=1))
        height(ws, r, 24)
        if "rows" in t:
            refs = t["rows"]
            k = math.ceil(len(refs) / 2)
            halves = ((t["header"] + ", highest first", refs[:k], C0), (t["header"] + ", continued", refs[k:], C0 + 10))
        else:
            halves = (("Lowest: " + t["header"], t["low"], C0), ("Highest: " + t["header"], t["high"], C0 + 10))
        for title, refs, c0 in halves:
            put(ws, r + 1, c0, c0 + 9, title, T.label_font(), al(vertical="bottom", indent=1))
            for i, ref in enumerate(refs):
                n = put(ws, r + 2 + i, c0, c0 + 3, f"={quote(ref.tab)}!A{ref.row}", T.font(10),
                        al(vertical="center", indent=1), "General")
                self.chips.append(n)
                v = put(ws, r + 2 + i, c0 + 4, c0 + 5, ref.formula, T.font(10, bold=True), T.ALIGN_RIGHT, simple_fmt(ref.fmt))
                self.chips.append(v)
                if ref.cell.fill is not None and ref.cell.fill.fill_type == "solid":
                    tint = T.TINT_FROM_LIGHT.get(ref.cell.fill.fgColor.rgb[-6:])
                    if tint:
                        for c in (c0 + 4, c0 + 5):
                            ws.cell(r + 2 + i, c).fill = T.fill(tint)
                note(v, f"{ref.header}, {ref.project}. It is the cell on {ref.tab}. Hover that cell for its working.")
        rr = r + 2 + max(len(h[1]) for h in halves)
        put(ws, rr, C0, last, f"Reading: {W.tab_words(card.reading)}", T.font(10), al(wrap_text=True, vertical="top", indent=1))
        height(ws, rr, 14 * lines_for(card.reading, NCOLS * COL_W) + 4)
        if card.caveat:
            rr += 1
            if card.caveat_count:
                args = ",".join(f"{quote(x.tab)}!{x.coord}" for x in card.caveat_count)
                cell = put(ws, rr, C0, last, f'="Caveat: "&COUNTA({args})&" {W.tab_words(card.caveat)}"', T.font(10, color=T.CAVEAT),
                           al(wrap_text=True, vertical="top", indent=1))
                card.facts["_caveat_cell"] = cell
                self.chips.append(cell)
            else:
                put(ws, rr, C0, last, f"Caveat: {W.tab_words(card.caveat)}", T.font(10, color=T.CAVEAT),
                    al(wrap_text=True, vertical="top", indent=1))
            height(ws, rr, 14 * lines_for("Caveat: " + card.caveat, NCOLS * COL_W) + 4)
        c = put(ws, rr + 1, C0, last, f"Open {card.link_tab} →", T.font(9, color=T.CHART_SERIES[2]),
                al(vertical="center", indent=1))
        link(c, card.link_tab, card.link_row)
        height(ws, rr + 1, 18)
        frame(ws, r, C0, rr + 1, last)
        return rr + 2

    # ---- 6. Data health
    def _health(self, r: int) -> int:
        ws, m = self.ws, self.m
        r = section(ws, r, "Data health")
        last = C0 + NCOLS - 1
        top = r
        ranks = [p.cells["rank"] for p in m.projects if p.cells.get("rank") is not None]
        n_ranked = sum(1 for c in ranks if c.num is not None)
        if ranks:
            args = ",".join(c.ref for c in ranks)
            c = put(ws, r, C0, C0 + 9, f'=COUNT({args})&" of {m.n} projects are ranked in their category"',
                    T.font(11, bold=True), al(vertical="center", indent=1))
            if not _count_ok():
                c.value = f"{n_ranked} of {m.n} projects are ranked in their category"
            else:
                self.chips.append(c)
            note(c, "A project is ranked when its category's key number is measured. The others are listed on the "
                    "Leaderboards tab with the reason.")
        n = m.label_counts()
        put(ws, r, C0 + 10, last, f"Data label: Good {n.get('Good', 0)}  ·  OK {n.get('OK', 0)}  ·  Thin "
            f"{n.get('Thin', 0)}", T.font(10, color=T.MUTED), al(horizontal="right", vertical="center"))
        height(ws, r, 22)
        r += 1
        for c1, c2, text in ((C0, C0 + 3, "Project"), (C0 + 4, C0 + 6, "Data"), (C0 + 7, C0 + 15, "Waiting on"),
                             (C0 + 16, last, "Until")):
            put(ws, r, c1, c2, text, T.label_font(), al(vertical="center", indent=1))
        r += 1
        rows = [(p, m.labels[p.name]) for p in m.projects if m.labels[p.name]["label"] != "Good"]
        order = {"Thin": 0, "OK": 1}
        rows.sort(key=lambda x: (order.get(x[1]["label"], 2), x[0].name))
        for p, lab in rows:
            what, until, why = health_line(m, p, lab)
            n_ = put(ws, r, C0, C0 + 3, p.name, T.font(10, underline="single"), al(vertical="center", indent=1))
            link(n_, p.cat_tab, p.cat_row)
            put(ws, r, C0 + 4, C0 + 6, lab["label"] + (" · lumpy" if lab.get("tags") else ""), T.font(10),
                al(vertical="center", indent=1))
            wc = put(ws, r, C0 + 7, C0 + 15, what, T.font(10), al(vertical="center", indent=1))
            note(wc, why, w=420, h=160)
            uc = put(ws, r, C0 + 16, last, until or "no date given", T.font(10, color=T.TEXT if until else T.MUTED),
                     al(vertical="center", indent=1))
            if not until:
                note(uc, "The audit file gives no clear-by date for this.")
            height(ws, r, 17)
            r += 1
        if not rows:
            put(ws, r, C0, last, "Every project reads Good.", T.font(10), al(vertical="center", indent=1))
            r += 1
        c = put(ws, r, C0, last, "Everything each project waits on, with its date, is listed on Start here.",
                T.font(8, color=T.MUTED), al(vertical="center", indent=1))
        link(c, START_HERE, START_ROW.get("row") or 1)
        height(ws, r, 16)
        r += 1
        frame(ws, top, C0, r - 1, last)
        return r


# ====================================================================================================== Data health
# R45b (Jake 2026-12-10): Data health is one line per project that is not Good: the project, its label, the one thing
# its key number waits on in six words at most, and the date. The full waiting list moves to Start here.
HEALTH_WORDS = 6
START_HERE = "Start here"
START_ROW: dict = {}                           # the row the full list starts on, once written
SHORT_NAME = {"Price": "price", "FDV": "FDV", "Revenue": "revenue", "Holder revenue": "holder revenue",
              "Holder value yield": "holder value yield", "Dilution % of market cap": "dilution",
              "Net holder yield": "net holder yield", "Category key": "key"}
CONCEPT_OF = {"Holder value yield": "hvy", "Dilution % of market cap": "dil_mc", "Net holder yield": "nhy",
              "Category key": "key"}


def _clip(text: str, n: int = HEALTH_WORDS) -> str:
    """Plain words (no raw series name, no unit tag), at most `n` of them."""
    t = W.humanize(str(text)) if "_" in str(text) else str(text)
    t = t.replace(" (tokens)", "").replace(" ($)", "")
    words = t.replace("  ", " ").strip().rstrip(".;:,").split()
    return " ".join(words[:n]).rstrip(".;:,")


def waits_phrase(text: str) -> str:
    """The one thing a blocked number waits on, read off its reason by rule, in six words at most; '' where no rule
    reads it. Nothing is guessed: a reason no rule matches gives ''."""
    t = re.sub(r"\s+", " ", str(text or ""))
    m = re.search(r"outflow \((\w)\) is not formed: ([^:;]+?)(?: \(tokens\))?: (no rows stored|BLOCKED)", t)
    if m:
        return _clip(f"{m.group(2)} {'not stored' if m.group(3) == 'no rows stored' else 'not formed'}")
    cov = re.findall(r"([a-z][a-z ]*?[a-z])(?: \([^()]*\))? \((?:[^()]|\([^()]*\))*?, q0\) covers (\d+) days of a "
                     r"(\d+)-day window", t)
    if cov:
        name, d, w = min(cov, key=lambda x: int(x[1]))
        return _clip(f"{name}: {d}/{w} days held")
    m = re.search(r"clears by \d{4}-\d{2}-\d{2}(?: \([^)]*\))? ?[—-] ?([^(;:—]+)(: [^.;]*)?", t)
    if m:
        tail = " not published" if m.group(2) and "not published" in m.group(2) else ""
        return _clip(m.group(1).strip() + tail)
    m = re.search(r"no trailing-(\d+)-day ([a-z ]+?) series", t)
    if m:
        return _clip(f"no {m.group(1)}-day {m.group(2)} series")
    return ""


def unsound_phrase(n: dict) -> str:
    """A headline number that is not sound, in six words at most, from its state and the reason the label gives."""
    what, why = SHORT_NAME.get(n["what"], n["what"].lower()), str(n.get("why") or "")
    if "CHECK NOT PASSED" in why:
        out = f"{what}: handover check not passed"
    elif "STITCHED SERIES" in why:
        out = f"{what}: stitched, seam not checked"
    elif why.startswith("covers only") or ": covers only" in why:
        m = re.search(r"covers only (\d+) of the (\d+) days", why)
        out = f"{what}: {m.group(1)} of {m.group(2)} days" if m else f"{what}: days missing"
    elif "PARTIAL" in why:
        out = f"{what}: partial sum, understates"
    elif why in ("not built yet", "not yet split"):
        out = f"{what} {why}"
    elif why == "no number":
        out = f"{what}: no number yet"
    elif why == "waiting on data":
        out = f"{what}: waiting on data"
    else:
        out = f"{what}: data caveat"
    return _clip(out)


def health_line(m: Model, p: Project, lab: dict) -> tuple:
    """(the one thing, its clear-by date or None, the hover note) for one project that is not Good. The key number
    comes first: what it waits on, read from its reason. Then a headline number waiting on data. Then the key, or the
    first headline number, that is not sound."""
    nums = lab.get("numbers") or []
    by = {n["what"]: n for n in nums}
    order = ["Category key"] + [n["what"] for n in nums if n["what"] != "Category key"]

    def reason(what: str) -> str:
        c = p.cells.get(CONCEPT_OF.get(what, ""))
        text = c.comment if c is not None else ""
        if what == "Category key":
            kw = (getattr(m.ctx, "keys", None) or {}).get(p.name)
            text = f"{text} {kw[3] if kw and len(kw) > 3 else ''}"
        return text

    pick = None
    for want in ("waiting", "unsound"):
        for w in order:
            n = by.get(w)
            if n is not None and n["state"] == want:
                pick = n
                break
        if pick:
            break
    if pick is None:
        return "nothing waiting", None, "Every headline number is sound but more than one carries a caveat."
    what = waits_phrase(reason(pick["what"])) if pick["state"] == "waiting" or pick["what"] == "Category key" else ""
    what = what or unsound_phrase(pick)
    until = pick.get("until") or (_until_in(reason(pick["what"])) if pick["state"] == "waiting" else None)
    lead = first_sentences(reason(pick["what"]), 2, 300)
    why = (f"{pick['what']}: {'waiting on data' if pick['state'] == 'waiting' else 'not sound'}. "
           + (lead + " " if lead else "") + f"{lab['label']}: {lab['sound']} of {lab['total']} headline numbers are "
           "sound. The full list of what this project waits on is on Start here.")
    return what, until, why


def _until_in(text: str):
    mm = re.search(r"(?:until|clears? by|by)\s+(\d{4}-\d{2}-\d{2})", str(text or ""))
    return mm.group(1) if mm else None


def write_waiting_list(wb, m: Model) -> None:
    """The full waiting list on Start here (R45b): one line a project, every number it waits on and the date, below
    what the page already holds. Presentation only."""
    import reader                                          # noqa: PLC0415
    START_ROW.clear()
    if START_HERE not in wb.sheetnames:
        return
    ws = wb[START_HERE]
    r = ws.max_row + 2
    ws.cell(r, 1, "What each project is waiting on").font = reader.F_BOLD
    START_ROW["row"] = r
    r += 1
    ws.cell(r, 1, "Every number on the reader that waits on data, with the day it is due to clear where the audit "
                  "gives one. Home shows the one thing each project's key number waits on.").font = reader.F_BODY
    r += 1
    any_ = False
    for p in m.projects:
        lab = m.labels[p.name]
        items = []
        for w in lab.get("waiting") or []:
            name = W.heading_words(str(w.get("what")))
            items.append(f"{name}, until {w['until']}" if w.get("until") else name)
        items = list(dict.fromkeys(items))
        if not items:
            continue
        any_ = True
        c = ws.cell(r, 1, f"{p.name} ({lab['label']}): " + "; ".join(items) + ".")
        c.font = reader.F_BODY
        c.alignment = Alignment(wrap_text=True, vertical="top")
        r += 1
    if not any_:
        ws.cell(r, 1, "No project is waiting on data.").font = reader.F_BODY


# R45b (Jake 2026-12-10): the two league cards leave Insights. The Leaderboards cards and tab already show them. The
# Highlights card rules and the floor are unchanged: the floor still counts every card highlights.build_cards makes.
INSIGHTS_DROPPED = ("C8", "C9")                # Dilution league, Fairness league


MOVED_TITLE = "League cards, moved from Home"


def moved_cards(ws, r: int, cards) -> list:
    """The Insights cards that left Home (R45b: the Dilution and Fairness leagues), drawn whole on `ws` from row `r`
    with Home's own card layout: the same headline, quoted cells, Reading and Caveat. Nothing is deleted from the
    reader. Returns the formula cells, for the caller's check that each one evaluates."""
    cards = list(cards or ())
    if not cards:
        return []
    page = Home.__new__(Home)
    page.ws, page.chips = ws, []
    r = section(ws, r, MOVED_TITLE)
    put(ws, r, C0, C0 + NCOLS - 1, "The same leagues are the Least dilution and Fairest after dilution boards above. "
        "These are the cards as Home showed them before.", T.label_font(), al(vertical="center", indent=1))
    height(ws, r, 18)
    r += 1
    for card in cards:
        r = page._insight_table(r, card)
        if "_caveat_cell" in card.facts:
            card.facts["_caveat_sheet"] = ws.title             # add_home reads the caveat back from this sheet
    return page.chips


def insight_rows(n: int) -> list:
    """How many Insights cards go in each row, so every row is full: two a row, and one row of three when the count is
    odd (a single card takes the whole row). No empty slot, no invented card."""
    if n <= 0:
        return []
    if n == 1:
        return [1]
    return ([3] if n % 2 else []) + [2] * ((n - (3 if n % 2 else 0)) // 2)


def card_widths(k: int) -> list:
    """The widths in grid columns of `k` cards side by side, adding up to the 20 columns."""
    base, extra = divmod(NCOLS, k)
    return [base + (1 if i < extra else 0) for i in range(k)]


def _count_ok() -> bool:
    """COUNT is not a function the stored-value evaluator knows (xlcalc.SUPPORTED): the line is then text."""
    import xlcalc                                          # noqa: PLC0415
    return "COUNT" in getattr(xlcalc, "SUPPORTED", ())


# ====================================================================================================== the feed
FEED_RULES = (("rev_30", "revenue", "rev"), ("hrev_30", "holder revenue", "hrev"), ("dil_30", "new supply in $", None),
              ("price_30", "price", None))


def _same_move(p) -> bool:
    """R45d (Jake 2026-12-10: "'What changed': one line per project per move. Solana's revenue and holder revenue are
    the same series and both read -55.4%, so merge them into one line."). THE RULE: a project's revenue move and its
    holder revenue move are one move when both read the same stored series, or when both 30-day changes are the same
    number (equal to one part in a billion: the holder share is 100% on both windows, as lane A-R lists for Ethereum,
    Chainlink and Solana). The line then names both: "revenue and holder revenue up 12.3%"."""
    if p.tags["metrics"].get("rev") == p.tags["metrics"].get("hrev"):
        return True
    a, b = p.v.get("rev_30"), p.v.get("hrev_30")
    return a is not None and b is not None and abs(a - b) <= 1e-9 * max(1.0, abs(a))


def feed_items(m: Model) -> list:
    """The 8 biggest 30-day moves across revenue, holder revenue, dilution and price, one short sentence each, at most
    two a project. A flow whose window is lumpy (config.LUMPY_SHARE) is left out. A buyback status that changed in the
    last 30 days comes first."""
    out, moves = [], []
    for p in m.projects:
        when = p.v.get("status_on")
        try:
            day = pd.Timestamp(when) if when else None
        except Exception:  # noqa: BLE001
            day = None
        if day is not None and m.asof - pd.Timedelta(days=30) <= day <= m.asof and p.v.get("status"):
            out.append({"name": p.name, "tab": p.cat_tab, "row": p.cat_row, "value": None,
                        "text": f"buyback {p.v['status']}.",
                        "note": "The buyback status changed in the last 30 days. It is read from the project's record."})
        same = _same_move(p)
        for key, word, ser in FEED_RULES:
            v = p.v.get(key)
            if v is None or (key == "hrev_30" and same):
                continue
            if key == "rev_30" and same and p.v.get("hrev_30") is not None:
                word = "revenue and holder revenue"
            if ser and m._lumpy(p.series[ser], 30):
                continue
            if key == "dil_30" and m._lumpy(m.dil_series(p), 30):
                continue
            moves.append((abs(v), p, key, word, v))
    moves.sort(key=lambda x: (-x[0], x[1].name, x[2]))
    per: dict = {}
    for _a, p, key, word, v in moves:
        if len(out) >= FEED_N:
            break
        if per.get(p.name, 0) >= FEED_PER_PROJECT:
            continue
        per[p.name] = per.get(p.name, 0) + 1
        if key == "price_30":
            text = f"price {'up' if v > 0 else 'down'} {W.pct(abs(v))} over 30 days."
            why = "Price on the last day held against the price 30 days earlier."
        elif "monthly series" in p.tags.get("how", {}).get(key, ""):
            text = f"{word} {'up' if v > 0 else 'down'} {W.pct(abs(v))} on the month before."
            why = (f"The series is published once a month. This is {p.tags['how'][key]}, from the stored {word} "
                   "series.")
        else:
            text = f"{word} {'up' if v > 0 else 'down'} {W.pct(abs(v))} on the 30 days before."
            why = f"The last 30 days held against the 30 days before, from the stored daily {word} series."
        out.append({"name": p.name, "tab": p.cat_tab, "row": p.cat_row, "value": v, "text": text, "note": why})
    return out[:FEED_N + 2]


def action_lines(m: Model) -> list:
    """Every ACTION NEEDED line the build wrote at the top of the audit file's Run Log."""
    wb = getattr(m.A, "wb", None)
    if wb is None or "Run Log" not in wb.sheetnames:
        return []
    ws = wb["Run Log"]
    out = []
    for r in range(4, min(ws.max_row, 14) + 1):
        v = ws.cell(r, 1).value
        if isinstance(v, str) and v.startswith("ACTION NEEDED"):
            out.append(first_sentences(v, 1, 180))
    return out


# ====================================================================================================== the entry point
def model_for(wb, ctx) -> Model:
    m = getattr(ctx, "_r45_model", None)
    if m is None or m.wb is not wb:
        m = Model(wb, ctx)
        try:
            ctx._r45_model = m
        except Exception:  # noqa: BLE001 — a context that takes no attribute: the model is rebuilt
            pass
    return m


def add_home(wb, ctx, min_cards: int = 5, anchors: dict | None = None, model: Model | None = None,
             helper: Helper | None = None, built=None) -> dict:
    """Add Home, first, to the reader workbook `wb`. Returns what highlights.add_highlights returned (the Insights
    cards and the printable lines), so the run's report is unchanged."""
    import highlights                                      # noqa: PLC0415
    import xlcalc                                          # noqa: PLC0415
    if SHEET in wb.sheetnames:
        raise ValueError("the workbook already has a Home sheet")
    cards, omitted = built or highlights.build_cards(highlights.Lookup(wb))
    m = model or model_for(wb, ctx)
    h = helper or Helper(wb, m)
    page = Home(wb, m, h, anchors or {}, cards, omitted, min_cards)
    ws = page.ws
    for w in wb.worksheets:
        w.sheet_view.tabSelected = False
    ws.sheet_view.tabSelected = True
    wb.active = 0
    X = xlcalc.Workbook(wb)
    bad = []
    for cell in page.chips:                                 # every formula on the page gives a value, never an error
        v = X.value(SHEET, cell.row, cell.column)
        if isinstance(v, xlcalc.XLError) or v is None or (isinstance(v, str) and not v.strip()):
            bad.append(f"{SHEET}!{cell.coordinate} = {cell.value} evaluates to {xlcalc.display(v)!r}")
    if bad:
        raise highlights.HighlightsError(f"Home: {len(bad)} formula(s) are not usable:\n  " + "\n  ".join(bad[:25]))
    floor_met = len(cards) >= min_cards
    if not floor_met:
        lines = ["", "INSIGHTS (Home): FLOOR NOT MET - no card is shown; the tab says so",
                 *highlights.floor_lines(cards, omitted, min_cards)]
        return {"cards": [], "rendered": [c.cid for c in cards], "omitted": omitted, "floor_met": False,
                "lines": lines, "shown": {}, "sheet": ws, "model": m, "helper": h}
    for card in cards:                                      # a counted or formula caveat is printed as the tab shows it
        cell = card.facts.pop("_caveat_cell", None)
        where = card.facts.pop("_caveat_sheet", SHEET)
        if cell is not None:
            card.caveat = str(X.value(where, cell.row, cell.column)).removeprefix("Caveat: ")
    lines = highlights.report_lines(cards, omitted, ws, {})
    return {"cards": [c.cid for c in cards], "rendered": [c.cid for c in cards], "omitted": omitted, "floor_met": True,
            "lines": lines, "shown": {}, "sheet": ws, "model": m, "helper": h}


__all__ = ["add_home", "model_for", "Model", "Helper", "BOARDS", "SHEET", "HELPER", "feed_items", "action_lines"]


def add_front(wb, ctx) -> dict:
    """The one hook for Home and Leaderboards (reader_layout.PAGE_HOOKS): they share one Model and one helper sheet,
    and Home's "View all" links need the Leaderboards anchors, so Leaderboards is built first."""
    import reader_boards                                   # noqa: PLC0415
    import reader_layout                                   # noqa: PLC0415
    model = model_for(wb, ctx)
    helper = Helper(wb, model)
    write_waiting_list(wb, model)                          # before Home, which links to its first row
    import highlights                                      # noqa: PLC0415
    built = highlights.build_cards(highlights.Lookup(wb))  # once, before either page: the floor counts every card
    moved = [c for c in built[0] if c.cid in INSIGHTS_DROPPED] if len(built[0]) >= reader_layout.MIN_CARDS else []
    board = reader_boards.add_leaderboards(wb, ctx, model=model, helper=helper, moved_cards=moved)
    return add_home(wb, ctx, min_cards=reader_layout.MIN_CARDS, anchors=board["anchors"], model=model, helper=helper,
                    built=built)


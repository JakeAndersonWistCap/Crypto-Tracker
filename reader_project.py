"""reader_project.py - THE PROJECT PAGE of the reader (R45 B6 and B9, Jake 2026-12-09).

One dark page, "Project", with a dropdown in a marked cell at the top (the 20 frozen projects). Everything on the page
follows the dropdown through INDEX / MATCH against the hidden sheet `_project`:

    _project!B1          the selected project's position: MATCH(Project!<the dropdown>, the names, 0)
    _project row 2       one cell per fact: INDEX(that fact's column, B1) - the page's cells read these
    _project rows 5..24  one row per project, one column per fact (values written at build time)
    _project rows 30..   the chart series: one column per project, and beside them the selected project's column
                         (INDEX keyed on B1) - the three charts read the selected columns, a fixed range

Presentation only. Every number is read from the build the reader is made from: the audit cells the reader's own tables
copy (found by tab, header and project, so a renamed reader tab cannot break a lookup), the reader's Project notes tab,
and the stored daily series. Nothing is estimated, nothing is carried forward, and an unknown is never 0: it shows a grey
dash with the reason in plain words.

Changes are fixed 30-day and 90-day changes worked out from the stored daily series. Where one cannot be worked out the
card shows the level and a grey dash in the change cell. `LAST["level_only"]` lists each such card with its reason.

Formulas: INDEX, MATCH, IF, IFERROR only (Excel, LibreOffice and xlcalc all evaluate them).

The hook is reader_layout.apply_layout (one call: add_project). The brief text is config.PROJECT_BRIEF (Jake's to edit).
"""
from __future__ import annotations

import re

import pandas as pd
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L
from openpyxl.worksheet.datavalidation import DataValidation

import reader_theme as T

SHEET = "Project"
HELPER = "_project"
SELECT = "H2"                      # the dropdown cell (merged H2:I2)
DEFAULT_PROJECT = "Ethereum"
FIRST = 5                          # the first project row on the helper sheet
SERIES_TOP = 30                    # the chart series start here on the helper sheet
N_DAILY = 366                      # points of a 12-month daily line
MIN_POINTS = 10                    # R45b: a chart series with fewer points in the 12 months shows a note instead
N_WEEKS = 53                       # weekly revenue bars: a label every 4th week lands on the first and the last
N_NOTES = 6                        # Project notes rows shown
N_WAIT = 7                         # "Waiting on" rows shown
DASH = "—"
LAST: dict = {}                    # the last build: {"projects", "level_only", "unresolved", "label_source"}

# ---- the Data label is reader_labels.data_label; the code words are reader_words (one map for every reader page) ------
from reader_labels import data_label as _data_label        # noqa: E402
import reader_words as W                                   # noqa: E402

LABEL_SOURCE = "reader_labels.data_label"
PROGRAMME_WORDS = {3: "revenue-to-holders programme", 4: "burn programme"}
_SHAPE = (("CONCENTRATED", "concentrated"), ("LUMPY", "lumpy"), ("ONE-OFF", "one-off"))
_DATA_CAVEAT = (("STITCHED SERIES", "stitched series"), ("STALE", "stale"), ("COVERS", "coverage hole"),
                ("reference", "reference check not passed"))
_UNTIL = re.compile(r"(?:clears by|until|forms on)\s+(\d{4}-\d{2}-\d{2})", re.I)
_RAW_NAME = re.compile(r"[a-z0-9]+_[a-z0-9_]+")

MASTER, CP = "Master", "CP Comparability"
# the cards: (id, label, kind, the series behind its fixed changes). kind: usd | price | pct
CARDS = (
    ("price", "Price", "price"),
    ("fdv", "FDV", "usd"),
    ("mcap", "Market cap", "usd"),
    ("ffmc", "Free-float market cap", "usd"),
    ("rev", "Revenue (annualised)", "usd"),
    ("hrev", "Holder revenue (annualised)", "usd"),
    ("hvy", "Holder value yield", "pct"),
    ("dil", "Dilution, % of market cap", "pct"),
    ("nhy", "Net holder yield", "pct"),
    ("payout", "Payout ratio", "x"),
)
PP_CARDS = ("hvy", "dil", "nhy", "payout")        # a change of these is in percentage points
FACTS = ("Buyback status", "Burn status", "Where bought tokens go", "Share of revenue applied",
         "Programmed or discretionary", "Lock rate", "Unlocks, % of float a year",
         "Team tokens still to release, as a share of circulating")
TEAM_RELEASE_NOTE = ("Tokens still held in the team wallet, as a share of circulating supply on the same day. It can "
                     "be above 100%: by Jake's rule (2026-12-10) a team token counts as released only when it leaves "
                     "the team wallet, so the tokens it still holds sit outside circulating.")
CARD_COLS = ((2, 3), (5, 6), (8, 9), (11, 12), (14, 15))     # the five card slots: two columns each, a spacer between
CHART_BLOCKS = ((2, 5), (6, 10), (11, 15))         # R45b: the three charts' column blocks (title, chart, note)
W_CARD, W_GAP = 13.5, 1.6


# ====================================================================================================== plain words
def _date_words(d) -> str:
    d = pd.Timestamp(d)
    return f"{d.day} {d:%b %Y}"


def _until(*texts) -> str | None:
    for t in texts:
        m = _UNTIL.search(str(t or ""))
        if m:
            return m.group(1)
    return None


def _price_text(v: float) -> str:
    a = abs(v)
    if a >= 1000:
        return f"${v:,.0f}"
    if a >= 1:
        return f"${v:,.2f}"
    if a >= 0.01:
        return f"${v:.4f}"
    return f"${v:.6f}"


def _level_text(v: float, kind: str) -> str:
    if kind == "price":
        return _price_text(v)
    if kind == "usd":
        return "$0" if v == 0 else T.usd(v)
    if kind == "x":
        return T.mult(v)                                   # the tables show the payout ratio as a multiple
    return W.pct(v)


def _why_text(src, what: str = "") -> tuple[str, str | None]:
    """(plain words for a cell that holds no number, the day it clears or None). Raw config names never show."""
    import reader                                          # noqa: PLC0415
    if src is None:
        return "not on this project's tables", None
    text = str(src.text or "")
    code = reader.code_of(text)
    until = _until(text, src.comment)
    if code == "blocked" or "BLOCKED" in text:
        return "waiting on data" + (f" until {_date_words(until)}" if until else ""), until
    if code == "not wired":
        return "not built yet", None
    if code == "by design":
        return "does not apply to this project", None
    clause = reader.plain(text)
    clause = re.sub(r"^n/a\s*[—-]\s*", "", clause)
    clause = re.split(r"\. | — | \(|;", clause)[0].strip()
    if _RAW_NAME.search(clause) or len(clause) > 70:
        clause = clause.split(": ")[0].strip()
    clause = clause.replace(": ", ", ")
    if (clause and clause.lower() != "n/a" and not _RAW_NAME.search(clause) and len(clause.split()) >= 3
            and len(clause) <= 70):
        return f"not available: {clause}", None
    return "not available", None


_INTERNAL = re.compile(r"Jake|config|\bR\d+\b|\bPR?\d|fetch/|0x[0-9a-fA-F]{4}")


def _clean(text: str, limit: int = 110) -> str:
    """A status text for the page: its leading clauses, up to the first that carries a raw series name, a round id or
    an internal note. Those stay in the audit file."""
    keep = []
    for part in re.split(r" — | \| ", str(text or "")):
        if _RAW_NAME.search(part) or _INTERNAL.search(part):
            head = re.split(r"[(:;]", part)[0].strip()
            if head and not _RAW_NAME.search(head) and not _INTERNAL.search(head) and not keep:
                keep.append(head)
            break
        keep.append(part.strip())
    out = " — ".join(k for k in keep if k)
    return out if len(out) <= limit else out[:limit - 1].rstrip() + "…"


def _tint(src) -> str:
    """v (verified), c (caveat), n (not usable) or '' (computed here) from the audit cell's confidence fill."""
    if src is None or src.fill is None:
        return ""
    rgb = str(src.fill.fgColor.rgb)[-6:].upper()
    return {"D6E9CE": "v", "FDE9D0": "c", "F4CCCC": "n"}.get(rgb, "")


def _caveat_words(src) -> str:
    """The caveat on an amber cell, in a word or two."""
    if _tint(src) != "c":
        return ""
    c = str(src.comment or "")
    hits = [w for k, w in _SHAPE + _DATA_CAVEAT if k in c]
    return "caveat: " + ", ".join(dict.fromkeys(hits)) if hits else "has a caveat"


# ====================================================================================================== the series
def _s(ctx, name: str, metric: str | None) -> pd.Series:
    import reader                                          # noqa: PLC0415
    return reader._series(ctx.groups, name, metric) if metric else pd.Series(dtype=float, index=pd.DatetimeIndex([]))


def _weekly(s: pd.Series) -> list:
    """[(week-ending day, the week's sum or None)] for the N_WEEKS weeks to the series' last day, oldest first. A week of a
    daily series is given only when all 7 days hold a row. A series stored once a week (an epoch series) gives each
    week its one row. Nothing is filled."""
    if s.empty:
        return []
    end = s.index.max()
    gaps = s.index.to_series().diff().dt.days.dropna()
    sparse = len(gaps) > 0 and float(gaps.median()) >= 6
    _CACHE["cadence"] = "monthly" if sparse and float(gaps.median()) >= 27 else "weekly" if sparse else "daily"
    out = []
    for k in range(N_WEEKS - 1, -1, -1):
        hi = end - pd.Timedelta(days=7 * k)
        w = s[(s.index > hi - pd.Timedelta(days=7)) & (s.index <= hi)]
        ok = len(w) == 7 or (sparse and len(w) >= 1)
        out.append((hi, float(w.sum()) if ok else None))
    return out


def _last_year(s: pd.Series, end=None) -> pd.Series:
    if s.empty:
        return s
    end = s.index.max() if end is None else end
    return s[(s.index >= end - pd.Timedelta(days=N_DAILY - 1)) & (s.index <= end)]


# ====================================================================================================== the Data label
def data_label(ctx, project: str) -> dict:
    return _data_label(ctx, project)


# ====================================================================================================== one project
def _annualised_s13(ctx, name: str, role: str, head: str):
    """(annualised value or None, the audit cell, the series' metric, covered days): reader.s13_annualised, the one
    annualised S13 line of the reader. All projects, Home and this page show the same figure."""
    import reader                                          # noqa: PLC0415
    a = reader.s13_annualised(ctx, name, role)
    return a["value"], a["src"], a["metric"], a["days"]


def _fixed(ctx, name: str, metric, kind: str, days: int) -> tuple:
    """reader.fixed_change as (value or None, why not): the one fixed 30- or 90-day change of the reader."""
    import reader                                          # noqa: PLC0415
    if not metric:
        return None, "no revenue line is wired"
    v, how = reader.fixed_change(ctx, name, metric, kind, days)
    return (v, how) if v is not None else (None, how)


def _quarters(ctx, name: str, pp: bool = True):
    """{card id: (Q0, Q-1)} for the yield cards from the audit's Trajectory rows (the same formula, one quarter back)."""
    import reader                                          # noqa: PLC0415
    if "traj" not in _CACHE:
        _CACHE["traj"] = reader._trajectory(ctx.A)
    tr = _CACHE["traj"]
    out = {}
    for card, tid in (("hvy", "cp_hvy"), ("nhy", "cp_nhy")):
        t = tr.get(f"CP|{name}|{tid}")
        if t:
            out[card] = (t["vals"][0], t["vals"][1])
    return out


_CACHE: dict = {}


# ---- R45b (Jake 2026-12-10): 30- and 90-day changes of the four ratio cards, from the stored daily series of their
# inputs. No daily series of the ratios themselves is stored (the Data tab holds one row per input series, its window
# sums; the store holds the inputs). So the change is the audit's own formula applied to the same 90-day window moved
# back 30 or 90 days. The legs are read from the audit cell's formula itself (every `Data` reference it makes), so the
# page cannot pick another input. A card shows a change only when (1) every leg is a plain daily input, (2) the
# formula forms over each window by the audit's own coverage rules (a day with no row is a hole, never a 0; nothing is
# filled or carried forward), and (3) the formula over the current window reproduces the audit cell's level exactly.
# Anything else shows the level only.
RATIO_HEADS = {"hvy": "HOLDER VALUE YIELD", "nhy": "NET HOLDER YIELD", "dil": "DILUTION, % OF MARKET CAP",
               "payout": "Payout ratio — the project's own net basis"}
_DATA_LEG = re.compile(r'Data!\$([A-Z]+)\$\d+:\$[A-Z]+\$\d+,MATCH\(\$A\d+&"\|([^"]+)"')
WINDOW = 90
LEVEL_TOL = 1e-9                   # relative: the replica of the current window must equal the audit's level


def _data_cols(A) -> dict:
    if "data_cols" not in _CACHE:
        from openpyxl.utils import get_column_letter          # noqa: PLC0415
        ws = A.wb["Data"]
        _CACHE["data_cols"] = {get_column_letter(c): str(ws.cell(1, c).value or "") for c in range(1, ws.max_column + 1)}
    return _CACHE["data_cols"]


def _legs(ctx, name: str, src) -> tuple:
    """({metric: role}, why not). role: hv (holder value), out (an outflow), mc (market cap), rv (revenue)."""
    f = ctx.A.wb[src.sheet][src.coord].value if src is not None else None
    if not isinstance(f, str) or not f.startswith("="):
        return None, "the audit cell is not a formula over the Data tab"
    cols = _data_cols(ctx.A)
    legs = {}
    for col, metric in _DATA_LEG.findall(f):
        head = cols.get(col, "")
        if not (head.startswith("Q0 (") or head.startswith("Q0: days of the 90") or head == "Note"):
            return None, f"the formula reads the Data column '{head[:40]}', which is not a plain 90-day window"
        if "@" in metric or metric.endswith(("_lagm", "_sinceburn")) or metric.startswith("schedule_"):
            return None, f"the formula reads {W.humanize(metric)} over its own window, not a plain 90-day window"
        if ctx.config.series_granularity(name, metric) == "monthly" or ctx.config.events_per_year(name, metric):
            return None, f"{W.humanize(metric)} is a monthly or event series, annualised by its own rule"
        role = ("mc" if metric == "market_cap_usd" else "out" if metric.startswith("outflow_")
                else "hv" if metric.startswith("holder_value") else "rv")
        legs[metric] = role
    if not legs:
        return None, "the formula reads no Data row"
    return legs, ""


def _window(ctx, name: str, metric: str, end, how: str):
    """(the 90-day window to `end` of a stored series: its sum (flow) or the mean of its rows (stock), the days it
    covers) or None. The audit's own rules (build_workbook.aggregate): a stock's window value is the mean of the rows
    held in it; a flow covers the days its rows hold (k daily rows cover k days, a missing day is a hole, never a 0),
    or the whole span since its first row where it is a log scan read from the chain's start. A flow stored weekly or
    monthly is not read here: its coverage follows other rules."""
    s = _s(ctx, name, metric)
    lo = end - pd.Timedelta(days=WINDOW)
    w = s[(s.index > lo) & (s.index <= end)]
    if w.empty:
        return None
    if how == "mean":
        return float(w.mean()), len(w)
    if ctx.bw._observed_cadence(ctx.groups.get((name, metric))) != "daily":
        return None
    if ctx.config.scanned_from_genesis(name, metric):
        cov = min(int((end - max(lo, s.index.min() - pd.Timedelta(days=1))).days), WINDOW)
    else:
        cov = len(w)
    return float(w.sum()), cov


def _ratio_at(ctx, name: str, cid: str, legs: dict, end):
    """The audit's formula for card `cid` over the 90 days to `end`, or None where it does not form. As the audit
    (build_workbook._annualise_flow, _flow_rate, _coverage_guard): a flow is annualised over its covered days (a lumpy
    series over the window's 90), a yield divides by the window's average market cap, the payout ratio is holder value
    per covered day over revenue per covered day, a leg covering fewer than RATE_MIN_DAYS days blocks, and two legs
    whose covered days differ by more than a tenth of the window block."""
    v = {m: _window(ctx, name, m, end, "mean" if r == "mc" else "sum") for m, r in legs.items()}
    if any(x is None for x in v.values()):
        return None
    flows = [m for m, r in legs.items() if r != "mc"]
    covs = [v[m][1] for m in flows]
    if any(c < ctx.bw.RATE_MIN_DAYS for c in covs) or (len(covs) > 1 and max(abs(c - covs[0]) for c in covs) > WINDOW / 10):
        return None

    def ann(m):
        total, cov = v[m]
        return total * 365.0 / (WINDOW if ctx.bw._lumpy(name, m) else cov)

    if cid == "payout":
        hv = sum(v[m][0] / v[m][1] for m, r in legs.items() if r == "hv")
        rv = sum(v[m][0] / v[m][1] for m, r in legs.items() if r == "rv")
        return hv / rv if rv else None
    hv = sum(ann(m) for m, r in legs.items() if r == "hv")
    out = sum(ann(m) for m, r in legs.items() if r == "out")
    mc = next((v[m][0] for m, r in legs.items() if r == "mc"), None)
    if not mc:
        return None
    return {"hvy": hv / mc, "dil": out / mc, "nhy": (hv - out) / mc}[cid]


def _ratio_changes(ctx, name: str, cid: str, src) -> dict:
    """{"30d": (change or None, how / why not), "90d": (...)} for one ratio card: the level now less the same formula
    over the window 30 or 90 days earlier. A yield's change is in percentage points, the payout ratio's in x."""
    legs, why = _legs(ctx, name, src)
    if legs is None:
        return {"30d": (None, why), "90d": (None, why)}
    end = ctx.asof.normalize()
    now = _ratio_at(ctx, name, cid, legs, end)
    if now is None:
        why = "the formula does not form from the stored daily inputs over the current window"
        return {"30d": (None, why), "90d": (None, why)}
    if src.num is None or abs(now - src.num) > LEVEL_TOL * max(1.0, abs(src.num)):
        why = "the stored daily inputs do not reproduce the audit's level exactly, so no change is shown"
        return {"30d": (None, why), "90d": (None, why)}
    out = {}
    unit = 1.0 if cid == "payout" else 100.0
    for days in (30, 90):
        then = _ratio_at(ctx, name, cid, legs, end - pd.Timedelta(days=days))
        if then is None:
            out[f"{days}d"] = (None, f"the formula does not form over the 90 days to "
                                     f"{(end - pd.Timedelta(days=days)).date()}: an input is not held or too short there")
        else:
            out[f"{days}d"] = ((now - then) * unit, f"the audit's formula over the 90 days to {end.date()} less the "
                                                    f"same over the 90 days to {(end - pd.Timedelta(days=days)).date()}"
                                                    f" ({', '.join(sorted(legs))})")
    return out


STOCK_METRIC = {"price": "price_usd", "fdv": "fdv_usd", "mcap": "market_cap_usd"}


def _cards(ctx, name: str, level_only: list) -> dict:
    import reader                                          # noqa: PLC0415
    A = ctx.A
    out = {}
    price = A.cell(MASTER, "Price — spot ($)", name)
    ff = A.cell(CP, "FREE FLOAT (tokens)", name)
    rev, rev_src, rev_m, _d = _annualised_s13(ctx, name, "revenue", "REVENUE Q0 ($) — S13")
    hrev, hrev_src, hrev_m, _d = _annualised_s13(ctx, name, "holder_revenue", "HOLDER REVENUE Q0 ($) — S13")
    srcs = {"price": price, "fdv": A.cell(MASTER, "FDV ($)", name), "mcap": A.cell(MASTER, "Market cap ($)", name),
            "ffmc": ff, "rev": rev_src, "hrev": hrev_src, "hvy": A.cell(CP, "HOLDER VALUE YIELD", name),
            "dil": A.cell(CP, "DILUTION, % OF MARKET CAP", name), "nhy": A.cell(CP, "NET HOLDER YIELD", name),
            "payout": A.cell(CP, "Payout ratio — the project's own net basis", name)}
    levels = {k: (s.num if s is not None else None) for k, s in srcs.items()}
    levels["rev"], levels["hrev"] = rev, hrev
    levels["ffmc"] = (ff.num * price.num if ff is not None and ff.num is not None and price is not None
                      and price.num is not None else None)
    p_s, f_s = _s(ctx, name, "price_usd"), _s(ctx, name, "free_float_tokens")
    ffmc_s = (f_s * p_s).dropna() if not f_s.empty and not p_s.empty else pd.Series(dtype=float)
    series = {"ffmc": ffmc_s}
    q = _quarters(ctx, name)
    for cid, label, kind in CARDS:
        src, v = srcs[cid], levels[cid]
        c30 = c90 = None
        why30 = why90 = ""
        if v is not None:
            if cid in STOCK_METRIC:
                c30, why30 = _fixed(ctx, name, STOCK_METRIC[cid], "stock", 30)
                c90, why90 = _fixed(ctx, name, STOCK_METRIC[cid], "stock", 90)
            elif cid in series:                            # free float x price: the same rule on the product series
                c30, why30 = reader.price_change(series[cid], 30, ctx.asof) if len(series[cid]) else (None, "no daily series is held")
                c90, why90 = reader.price_change(series[cid], 90, ctx.asof) if len(series[cid]) else (None, "no daily series is held")
            elif cid in ("rev", "hrev"):
                c30, why30 = _fixed(ctx, name, rev_m if cid == "rev" else hrev_m, "flow", 30)
                c90, why90 = _fixed(ctx, name, rev_m if cid == "rev" else hrev_m, "flow", 90)
            else:
                # R45b: the audit's formula over the window moved back (_ratio_changes); the 90-day change keeps the
                # audit's own Trajectory row where it is formed (the same formula, one quarter back)
                rc = _ratio_changes(ctx, name, cid, src)
                (c30, why30), (r90, rwhy90) = rc["30d"], rc["90d"]
                t90 = None
                if cid in ("hvy", "nhy") and cid in q and None not in q[cid]:
                    t90, why90 = (q[cid][0] - q[cid][1]) * 100, "the audit's Trajectory row: latest quarter − the one before"
                elif cid == "dil" and all(k in q and None not in q[k] for k in ("hvy", "nhy")):
                    t90 = ((q["hvy"][0] - q["nhy"][0]) - (q["hvy"][1] - q["nhy"][1])) * 100
                    why90 = "holder value yield − net holder yield, latest quarter − the one before (Trajectory rows)"
                if t90 is not None:
                    c90 = t90
                    if r90 is not None:
                        _CACHE.setdefault("xcheck", []).append((name, cid, round(t90, 6), round(r90, 6)))
                else:
                    c90, why90 = r90, rwhy90
                if c30 is not None or r90 is not None:
                    _CACHE.setdefault("computed", []).append((name, cid, c30 is not None, c90 is not None and t90 is None,
                                                              rwhy90 if r90 is not None else why30))
            for span, c, why in (("30d", c30, why30), ("90d", c90, why90)):
                if c is None:
                    level_only.append((name, label, span, why))
        if v is None:
            words, _u = _why_text(src)
            if cid == "ffmc" and src is not None and src.num is not None:
                words, _u = _why_text(price)
            out[cid] = {"txt": DASH, "num": "", "c30": "", "c90": "", "note": words, "tint": ""}
        else:
            note = _caveat_words(src)
            if cid == "ffmc":
                note = "computed here: free float × price"
            nd = 2 if cid == "payout" else 1 if cid in PP_CARDS else 3   # as shown: a change never reads "-0.0"
            both_missing = c30 is None and c90 is None
            out[cid] = {"txt": _level_text(v, kind), "num": float(v),
                        # a change that cannot be worked out is a grey dash, as on All projects, Home and Leaderboards;
                        # R45b: where neither can be, the change line is empty
                        "c30": "" if both_missing else f"30d  {DASH}" if c30 is None else round(float(c30), nd) + 0.0,
                        "c90": "" if both_missing else f"90d  {DASH}" if c90 is None else round(float(c90), nd) + 0.0,
                        "note": note, "tint": "" if cid == "ffmc" else _tint(src)}
    out["_rev_metric"] = rev_m
    return out


def _status_line(ctx, name: str, p: dict) -> str:
    """The status the data holds now, shown beside the brief line (which may say 'paused' or 'off')."""
    import reader                                          # noqa: PLC0415
    parts = []
    for a in p.get("archetypes") or []:
        lab = ctx.config.archetype_status(name, a)
        if lab:
            parts.append(f"{PROGRAMME_WORDS.get(int(a), 'programme')} {lab}")
    for what, head in (("buyback", "Buyback status"), ("burn", "Burn status")):
        src = ctx.A.cell(MASTER, head, name)
        text = reader.plain(src.text) if src is not None and src.text else ""
        if text and not text.lower().startswith("n/a"):
            parts.append(f"{what} {_clean(text)}")
    return "In the data now: " + ("; ".join(parts) if parts else "no buyback or burn programme is declared") + "."


def _fact(src, kind: str = "text") -> str:
    import reader                                          # noqa: PLC0415
    if src is None:
        return f"{DASH} no row for this project on that table"
    if kind == "pct" and src.num is not None:
        return W.pct(src.num)
    text = reader.plain(src.text) if src.text else ""
    if src.num is None and (not text or text.lower().startswith("n/a") or reader.code_of(text) != "n/a"
                            or text.lower() == "not sourced yet"):
        if text.lower() == "not sourced yet" or not text:
            return f"{DASH} not sourced yet"
        words, _u = _why_text(src)
        return f"{DASH} {words[len('not available: '):] if words.startswith('not available: ') else words}"
    text = _clean(text)
    if kind == "destination":
        return W.DESTINATION_LABELS.get(text.strip().lower(), text)
    if kind == "programmed":
        return {"yes": "programmed (contract-enforced)", "no": "discretionary (revisable by governance)"}.get(
            text.strip().lower(), text)
    return text[:140]


def _status_fact(ctx, name: str, head: str) -> str:
    """R45b: a buyback or burn status as one short status, by the rule the category pages use (reader_words.status_short).
    The page follows a dropdown, so no hover can carry the sentence: the status line under the brief shows it."""
    import reader                                          # noqa: PLC0415
    src = ctx.A.cell(MASTER, head, name)
    text = reader.plain(src.text) if src is not None and src.text else ""
    short = W.status_short(text, ctx.config.archetype_status(name, W.STATUS_HEADERS[head]))
    _CACHE.setdefault("statuses", []).append((name, head, text, short))
    return short or _fact(src)


def _facts(ctx, name: str) -> list:
    A = ctx.A
    A3, A4 = "A3 Revenue Buyback", "A4 Permanent Burn"
    share = A.cell(A3, "Share applied to this window", name)
    status = A.cell(A3, "Status of that window's split", name)
    if share is not None and share.num is not None:
        st = _fact(status)
        share_text = W.pct(share.num) + (f" · {st}" if st and not st.startswith(DASH) else "")
    elif share is None and A.cell(A4, "Documented share burned", name) is not None:
        b = A.cell(A4, "Documented share burned", name)
        share_text = (W.pct(b.num) + " burned") if b.num is not None else _fact(b)
    else:
        share_text = _fact(share, "pct")
    return [_status_fact(ctx, name, "Buyback status"),
            _status_fact(ctx, name, "Burn status"),
            _fact(A.cell(A3, "Buyback destination", name), "destination"),
            share_text,
            _fact(A.cell(A3, "Programmed?", name), "programmed"),
            _fact(A.cell(CP, "Holding demand — lock rate", name), "pct"),
            _fact(A.cell(CP, "Dilution (e) unlocks (annualised) ÷ free float", name), "pct"),
            _team_releasable(ctx, name)]


def _team_releasable(ctx, name: str) -> str:
    """R45i item 5 (Jake 2026-12-10): what a DECLARED team wallet still holds (config.TEAM_WALLET_RELEASABLE: the stored
    series of its holding) as a share of circulating on the same day, both read from the build's own series. Payout is
    the measuring point, so this is what the team could still release. A dash for a project with no team wallet
    declared, or where either series holds no value on the wallet's latest day."""
    spec = (getattr(ctx.config, "TEAM_WALLET_RELEASABLE", {}) or {}).get(name)
    if not spec:
        return f"{DASH} no team wallet declared"
    held = _s(ctx, name, spec["metric"]).dropna()
    if held.empty:
        return f"{DASH} the team wallet's holding is not stored"
    day = held.index.max()
    circ = _s(ctx, name, "circulating_supply_used").dropna()
    if day not in circ.index or not circ[day]:
        return f"{DASH} circulating supply is not held on {_date_words(day)}"
    sym = (ctx.config.PROJECT_BY_NAME.get(name) or {}).get("symbol") or ""
    return (f"{W.pct(held[day] / circ[day])} ({held[day] / 1e6:,.1f}M {sym} in the team wallet, "
            f"{_date_words(day)})").replace("  ", " ")


def _fmt_by_format(v, fmt: str) -> str:
    """A reader cell's value as the page shows it: codes in plain words, numbers by the cell's own number format."""
    import reader                                          # noqa: PLC0415
    if v is None or v == "":
        return DASH
    if isinstance(v, str):
        if v.startswith(reader.BLOCKED_UNTIL):
            return f"waiting on data until {_date_words(v[len(reader.BLOCKED_UNTIL):].strip()[:10])}"
        return W.relabel(v)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return str(v)
    f = str(fmt or "")
    if "pp" in f:
        return f"{v:+.1f} pp"
    if "%" in f:
        return W.pct(v)
    if '"x' in f:
        return T.mult(v)
    if "$" in f:
        return _price_text(v) if abs(v) < 1000 else T.usd(v)
    return T.tokens(v) if abs(v) >= 1000 else f"{v:,.2f}".rstrip("0").rstrip(".")


def _reader_cell(ctx, tab: str, header: str, name: str):
    """The reader's own cell on `tab` under `header` on the project's row, or None."""
    sh = (ctx.sheets or {}).get(tab)
    if sh is None:
        return None
    i = next((i for i, c in enumerate(sh.cols, start=1) if c.header == header), None)
    r = next((r for r in sh.value_rows if sh.ws.cell(r, 1).value == name), None)
    return None if i is None or r is None else sh.ws.cell(r, i)


def _key_quarters(ctx, wb, name: str, p: dict, unresolved: list) -> tuple[str, list]:
    """(the category key's name, its last four quarters as the category tab shows them, latest first)."""
    import reader                                          # noqa: PLC0415
    arch = reader._primary(p)
    spec = next((s for s in reader.tab_specs(ctx.bw) if s.arch == arch), None)
    if spec is None or not spec.key_traj:
        return DASH, [DASH] * 4
    tid, stem, fmt = spec.key_traj[0], spec.key_traj[1], spec.key_traj[2]
    out = []
    for i, lab in enumerate(reader.TRAJ_LABELS):
        v = ctx.data.value(name, f"keytraj|{spec.tab}|{tid}|{i}")
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            out.append(_fmt_by_format(float(v), fmt))
            continue
        cell = _reader_cell(ctx, spec.tab, reader._traj_header(stem, lab), name)
        if cell is None:
            unresolved.append(f"{name}: {spec.tab} | {stem}, {lab}")
            out.append(DASH)
            continue
        val = cell.value
        if isinstance(val, str) and val.startswith("="):
            val = _xl(wb).value(cell.parent.title, cell.row, cell.column)
        out.append(_fmt_by_format(val, cell.number_format))
    return reader.ARCHETYPE_KEYS.get(arch, (DASH,))[0], out


def _xl(wb):
    if _CACHE.get("xl_wb") is not wb:
        import xlcalc                                      # noqa: PLC0415
        _CACHE["xl_wb"], _CACHE["xl"] = wb, xlcalc.Workbook(wb)
    return _CACHE["xl"]


# round ids and "Jake <date>" stay in the audit file (R45 B1); the notes tab's own wording is lane B-core's to rewrite
_NOTE_INTERNAL = re.compile(r",? ?Jake,? \d{4}-\d{2}-\d{2}|;? ?\b(?:PR|P|R)\d+[\w.\-]*(?: trace)?| \(\)|"
                            r" ?\(fetch/[^)]*\)|,? ?fetch/\S+")


_MOVED_FROM = re.compile(r"\s*Moved from [^.]*\.")


def _notes(ctx, wb, name: str) -> list:
    """The project's block on the reader's Project notes tab: [(label, value, definition)], as that tab shows them."""
    import reader                                          # noqa: PLC0415
    sh = (ctx.sheets or {}).get(reader.NOTES)
    if sh is None:
        return []
    ws = sh.ws
    rows = sorted(sh.value_rows)
    heads = [r for r in rows if str(ws.cell(r, 3).value or "").startswith("Primary archetype")]
    start = next((r for r in heads if ws.cell(r, 1).value == name), None)
    if start is None:
        return []
    end = min((r for r in heads if r > start), default=max(rows) + 1)
    out = []
    for r in range(start + 1, end):
        label = ws.cell(r, 1).value
        if not label:
            continue
        c = ws.cell(r, 2)
        v = c.value
        if isinstance(v, str) and v.startswith("="):
            try:
                v = _xl(wb).value(ws.title, r, 2)
            except Exception:  # noqa: BLE001 - an unevaluable cell is no number: a dash, never a guess
                v = None
        value = _fmt_by_format(v, c.number_format)
        if (isinstance(v, str) and re.match(r"n/a(\s*$|\s*[—-])", v.strip().lower())) or value.strip().lower() == "n/a":
            continue                                       # R45b: a row that reads n/a is not shown on the page
        # R45b: the definition without "Moved from <tab>." (where the column stood before; the notes tab keeps it)
        definition = _MOVED_FROM.sub("", str(ws.cell(r, 3).value or "")).strip()
        if len(value) > 40:
            value = _NOTE_INTERNAL.sub("", reader.plain(value)).replace("  ", " ")
        definition = _NOTE_INTERNAL.sub("", definition)
        if len(value) > 40:                                # a text note: the text is the row, in the wide column
            value, definition = "note", value
        if len(definition) > 260:
            definition = definition[:257].rstrip() + "…"
        out.append((str(label), value, definition))
    return out


def _wait_words(what: str) -> str:
    return W.heading_words(what)


def _waiting(ctx, name: str, cards: dict) -> list:
    """Everything blocked on the project's rows of the reader's tables, with the day it clears: [(what, until)]."""
    import reader                                          # noqa: PLC0415
    seen, out = set(), []

    def add(what, until):
        what = _wait_words(what)
        key = what.replace(",", "").lower()                # R45b lane R: "Dilution, % of market cap" (Compare) and
        if key not in seen:                                # "Dilution % of market cap" (All projects) are one number
            seen.add(key)
            out.append((what, until))

    A = ctx.A
    for label, sheet, head in (("Revenue (S13 line)", CP, "REVENUE Q0 ($) — S13"),
                               ("Holder revenue (S13 line)", CP, "HOLDER REVENUE Q0 ($) — S13"),
                               ("Holder value yield", CP, "HOLDER VALUE YIELD"),
                               ("Dilution, % of market cap", CP, "DILUTION, % OF MARKET CAP"),
                               ("Net holder yield", CP, "NET HOLDER YIELD"),
                               ("Payout ratio", CP, "Payout ratio — the project's own net basis"),
                               ("Free float", CP, "FREE FLOAT (tokens)")):
        src = A.cell(sheet, head, name)
        if src is not None and src.num is None:
            words, until = _why_text(src)
            if words.startswith("waiting"):
                add(label, until)
    shown = reader.category_header_labels(ctx.config)      # R45 B7: a category page's key column by the header it shows
    for tab, sh in (ctx.sheets or {}).items():
        if tab == reader.NOTES:
            continue
        r = next((r for r in sh.value_rows if sh.ws.cell(r, 1).value == name), None)
        if r is None:
            continue
        for i, col in enumerate(sh.cols, start=1):
            c = sh.ws.cell(r, i)
            v = c.value
            if isinstance(v, str) and (v == "blocked" or v.startswith(reader.BLOCKED_UNTIL)):
                add(shown.get((tab, col.header), col.header), _until(v, c.comment.text if c.comment else ""))
    out.sort(key=lambda x: (x[1] is None, x[1] or ""))
    return out


def _project(ctx, wb, p: dict, level_only: list, unresolved: list) -> dict:
    import reader                                          # noqa: PLC0415
    name = p["name"]
    brief = (getattr(ctx.config, "PROJECT_BRIEF", {}) or {}).get(name) or {}
    lab = data_label(ctx, name)
    arch = reader._primary(p)
    cards = _cards(ctx, name, level_only)
    key_name, quarters = _key_quarters(ctx, wb, name, p, unresolved)
    waiting = _waiting(ctx, name, cards)
    notes = _notes(ctx, wb, name)
    look = list(brief.get("look_for") or []) + [DASH] * 3
    f = {"name": name, "token": p.get("symbol") or DASH,
         "category": reader.CATEGORY.get(arch, DASH) if arch else DASH,
         "label": lab.get("label") or DASH,
         "label_detail": (f"{lab.get('sound')} of {lab.get('total')} sound"
                          + (" · " + ", ".join(lab["tags"]) if lab.get("tags") else ""))[:40],
         # R45e item 2: Updated respects cadence ("Sep, monthly" where the oldest series is a current monthly one)
         "updated": (lab.get("updated_text") or _date_words(lab["updated"])) if lab.get("updated") else DASH,
         "paid": brief.get("paid") or DASH, "status": _status_line(ctx, name, p),
         "look1": look[0], "look2": look[1], "look3": look[2], "key_name": key_name}
    f["sub"] = f"{f['token']} · {f['category']}"
    for cid, _l, _k in CARDS:
        for k, v in cards[cid].items():
            f[f"{cid}_{k}"] = v
    for i, qv in enumerate(quarters):
        f[f"kq{i}"] = qv
    for i, v in enumerate(_facts(ctx, name), start=1):
        f[f"fact{i}"] = v
    lines = [f"{what}: until {_date_words(u)}" if u else what for what, u in waiting]
    if len(lines) > N_WAIT:
        more = len(lines) - (N_WAIT - 1)
        lines = lines[:N_WAIT - 1] + [f"and {more} more, on the detail pages"]
    if not lines:
        lines = ["Nothing is waiting on data."]
    for i in range(N_WAIT):
        f[f"wait{i + 1}"] = lines[i] if i < len(lines) else ""
    if not notes:
        notes = [("No project-specific notes.", "", "")]
    if len(notes) > N_NOTES:
        notes = notes[:N_NOTES - 1] + [(f"and {len(notes) - N_NOTES + 1} more", "", "on the notes tab")]
    for i in range(N_NOTES):
        nl, nv, nd = notes[i] if i < len(notes) else ("", "", "")
        f[f"nl{i + 1}"], f[f"nv{i + 1}"], f[f"nd{i + 1}"] = nl, nv, nd
    # the chart series
    price = _last_year(_s(ctx, name, "price_usd"))
    circ = _last_year(_s(ctx, name, "circulating_supply_used"))
    flt = _s(ctx, name, "free_float_tokens")
    flt = _last_year(flt, circ.index.max()) if not circ.empty and not flt.empty else flt.iloc[0:0]
    _CACHE["cadence"] = "daily"
    weekly = _weekly(_s(ctx, name, cards["_rev_metric"]))
    cadence = _CACHE["cadence"]
    n_bars = sum(v is not None for _d, v in weekly)
    # R45b (Jake 2026-12-10): a chart whose series holds fewer than MIN_POINTS points in the 12 months shows a one-line
    # note in its place. Its series is left empty for this project, so nothing is drawn and nothing is guessed.
    short = {"price": len(price) < MIN_POINTS, "rev": n_bars < MIN_POINTS, "supply": len(circ) < MIN_POINTS}
    f["t_price"] = "Price, last 12 months"
    f["t_rev"] = ("Revenue per month, last 12 months" if cadence == "monthly" and weekly
                  else "Revenue per week, last 12 months")
    f["t_supply"] = "Circulating supply and free float, last 12 months"
    f["cn_price"] = (f"Too few prices to chart: {len(price)} day{'s' if len(price) != 1 else ''} held in the last 12 "
                     "months." if short["price"] else "")
    if not weekly:
        w, _u = _why_text(ctx.A.cell(CP, "REVENUE Q0 ($) — S13", name))
        f["cn_rev"] = f"No revenue line yet: {w}."
    elif short["rev"]:
        unit = "month" if cadence == "monthly" else "week"
        f["cn_rev"] = (f"Too few {unit}s to chart: {n_bars} {unit}{'s' if n_bars != 1 else ''} of the last 12 months "
                       + ("hold revenue for all 7 days." if cadence == "daily" else "hold revenue."))
    else:
        f["cn_rev"] = ""
    f["cn_supply"] = (f"Too few days to chart: circulating supply is held for {len(circ)} "
                      f"day{'s' if len(circ) != 1 else ''} of the last 12 months." if short["supply"] else "")
    flt_short = len(flt) < MIN_POINTS
    f["float_name"] = ("Free float" if not flt_short else "Free float (no daily series held)" if not len(flt)
                       else f"Free float (too few days to draw: {len(flt)})")
    notes_c = []
    if weekly and not short["rev"]:
        if cadence == "weekly":
            notes_c.append(f"Revenue chart: this series is stored once a week, held for {n_bars} of the last "
                           f"{N_WEEKS} weeks.")
        elif cadence == "daily" and n_bars < N_WEEKS:
            notes_c.append(f"Revenue chart: {n_bars} of {N_WEEKS} weeks hold every day, and only those show a bar.")
    if MIN_POINTS <= len(circ) < 300:
        notes_c.append(f"Supply chart: circulating supply is held for {len(circ)} days of the last 12 months.")
    if not short["supply"] and flt_short:
        notes_c.append("Supply chart: " + ("no daily free-float series is held" if not len(flt) else
                                           f"the free float is held for {len(flt)} days only")
                       + ", so only circulating supply is drawn.")
    f["chart_note"] = " ".join(notes_c)
    empty = price.iloc[0:0]
    if short["price"]:
        price = empty
    if short["supply"]:
        circ, flt = empty, empty
    elif flt_short:
        flt = empty
    if short["rev"]:
        weekly = [(d, None) for d, _v in weekly]
    f["_series"] = {"price": price, "circ": circ, "float": flt, "weekly": weekly}
    return f


# ====================================================================================================== the sheets
FIELD_ORDER = (["name", "token", "category", "sub", "label", "label_detail", "updated", "paid", "status", "look1",
                "look2", "look3", "key_name", "kq0", "kq1", "kq2", "kq3"]
               + [f"{cid}_{k}" for cid, _l, _k in CARDS for k in ("txt", "num", "c30", "c90", "note", "tint")]
               + [f"fact{i}" for i in range(1, len(FACTS) + 1)] + [f"wait{i}" for i in range(1, N_WAIT + 1)]
               + [f"n{k}{i}" for i in range(1, N_NOTES + 1) for k in ("l", "v", "d")]
               + ["chart_note", "float_name", "t_price", "t_rev", "t_supply", "cn_price", "cn_rev",
                  "cn_supply"])


def _write_helper(ws, rows: list) -> dict:
    """The hidden sheet. Returns {"sel": {field: 'cell ref'}, "series": {block: (x col, y col, first row, last row)}}."""
    n = len(rows)
    last = FIRST + n - 1
    ws.cell(1, 1, "selected project, its position")
    ws.cell(1, 2, f"=IFERROR(MATCH({SHEET}!${SELECT[0]}${SELECT[1:]},$A${FIRST}:$A${last},0),1)")
    ws.cell(2, 1, "the selected project's value of each field")
    ws.cell(3, 1, "field")
    ws.cell(4, 1, "project")
    sel = {}
    for j, fid in enumerate(FIELD_ORDER, start=2):
        col = L(j)
        ws.cell(3, j, fid)
        rng = f"${col}${FIRST}:${col}${last}"
        ws.cell(2, j, f'=IF(INDEX({rng},$B$1)="","",INDEX({rng},$B$1))')
        sel[fid] = f"{HELPER}!${col}$2"
        for i, f in enumerate(rows):
            v = f[fid]
            ws.cell(FIRST + i, j, "" if v is None else v)
    for i, f in enumerate(rows):
        ws.cell(FIRST + i, 1, f["name"])
    # the chart series: block k holds, per point, the x and y of every project, then the selected project's x and y
    series = {}
    top = SERIES_TOP
    c0 = 1

    def block(key: str, npts: int, xy: list) -> None:
        """xy: per project [(x, y)] already padded to npts."""
        nonlocal c0
        ws.cell(top, c0, f"series: {key}")
        ws.cell(top + 1, c0, "selected x")
        ws.cell(top + 1, c0 + 1, "selected y")
        x0, y0 = c0 + 2, c0 + 2 + n
        for i, f in enumerate(rows):
            ws.cell(top + 1, x0 + i, f"{f['name']} x")
            ws.cell(top + 1, y0 + i, f"{f['name']} y")
            for k, (x, y) in enumerate(xy[i]):
                ws.cell(top + 2 + k, x0 + i, x)
                ws.cell(top + 2 + k, y0 + i, y)
        for k in range(npts):
            r = top + 2 + k
            xr = f"${L(x0)}{r}:${L(x0 + n - 1)}{r}"
            yr = f"${L(y0)}{r}:${L(y0 + n - 1)}{r}"
            ws.cell(r, c0, f'=IF(INDEX({xr},1,$B$1)="","",INDEX({xr},1,$B$1))')
            ws.cell(r, c0 + 1, f'=IF(INDEX({yr},1,$B$1)="","",INDEX({yr},1,$B$1))')
        series[key] = (c0, c0 + 1, top + 2, top + 1 + npts)
        c0 = y0 + n + 1

    import reader                                          # noqa: PLC0415

    def daily(s: pd.Series, end) -> list:
        """The held points, oldest first. R45b: the rows after the last held point repeat that last point, the same
        day and the same value, so the line ends there and no value is put on a day that holds none. The selected column
        then never holds #N/A, whichever project is picked (recalc_check stays clean). A series left empty (too few
        points to chart) holds a date and no value on every row: a date, because one text x would make Excel number
        every point 1, 2, 3; one date, so nothing is drawn."""
        pts = [(reader.excel_serial(d), float(v)) for d, v in s.items()][-N_DAILY:]
        pad = pts[-1] if pts else (reader.excel_serial(end), "")
        return pts + [pad] * (N_DAILY - len(pts))

    ends = [next((x.index.max() for x in (f["_series"]["circ"], f["_series"]["price"]) if len(x)),
                 pd.Timestamp("2026-01-01")) for f in rows]
    block("price", N_DAILY, [daily(f["_series"]["price"], ends[i]) for i, f in enumerate(rows)])
    block("circ", N_DAILY, [daily(f["_series"]["circ"], ends[i]) for i, f in enumerate(rows)])
    block("float", N_DAILY, [daily(f["_series"]["float"], ends[i]) for i, f in enumerate(rows)])
    wk = []
    for f in rows:
        wl = f["_series"]["weekly"]
        w = [(f"{d.day} {d:%b %y}", "" if v is None else v)
             for k, (d, v) in enumerate(wl)]
        wk.append(w + [(" ", "")] * (N_WEEKS - len(w)))
    block("weekly", N_WEEKS, wk)
    return {"sel": sel, "series": series}


def _full(f: dict) -> bool:
    """True where the project's three line series each fill the whole chart range, so the selected columns hold no
    #N/A when it is the stored selection."""
    return all(len(f["_series"][k]) >= N_DAILY for k in ("price", "circ", "float"))


def default_project(rows: list) -> str:
    """The project the file is saved with: DEFAULT_PROJECT. R45b: a series shorter than its chart range no longer
    shows #N/A anywhere (the helper repeats its last point), so any project can be the stored selection and
    recalc_check stays clean whichever project is picked. Was: the first project whose three line series were full."""
    names = [f["name"] for f in rows]
    return DEFAULT_PROJECT if DEFAULT_PROJECT in names else names[0]


def _px(width: float) -> int:
    return int(width * 7 + 5)


def _dark_chart(chart, *, y_format: str, x_format: str | None = None, legend: bool = False) -> None:
    """Chart and plot area filled dark, light grey axis text, no borders, thin gridlines (R45 B0)."""
    from openpyxl.chart.axis import ChartLines            # noqa: PLC0415
    from openpyxl.chart.shapes import GraphicalProperties  # noqa: PLC0415
    from openpyxl.chart.text import RichText               # noqa: PLC0415
    from openpyxl.drawing.line import LineProperties       # noqa: PLC0415
    from openpyxl.drawing.text import CharacterProperties, Font as DFont, Paragraph, ParagraphProperties  # noqa: PLC0415

    def text(size=800, colour=T.MUTED, bold=False):
        cp = CharacterProperties(sz=size, b=bold, solidFill=colour, latin=DFont(typeface=T.FONT_NAME))
        return RichText(p=[Paragraph(pPr=ParagraphProperties(defRPr=cp), endParaRPr=cp)])

    none = LineProperties(noFill=True)
    # R45b: the chart and plot areas are see-through over the dark page, so the one-line note in the cells beneath
    # shows when the chosen project's series is too short to chart (the series is then empty)
    chart.graphical_properties = GraphicalProperties(noFill=True, ln=LineProperties(solidFill=T.CARD_BORDER, w=6350))
    chart.plot_area.graphicalProperties = GraphicalProperties(noFill=True, ln=none)
    chart.roundedCorners = False
    _no_auto_title(chart)
    chart.style = None
    for ax, fmt in ((chart.x_axis, x_format), (chart.y_axis, y_format)):
        ax.delete = False
        ax.txPr = text()
        ax.graphicalProperties = GraphicalProperties(ln=LineProperties(solidFill=T.GRIDLINE, w=6350))
        ax.majorTickMark = "none"
        ax.minorTickMark = "none"
        if fmt:
            ax.number_format = fmt
            ax.numFmt.sourceLinked = False
    chart.x_axis.majorGridlines = None
    chart.y_axis.majorGridlines = ChartLines(spPr=GraphicalProperties(ln=LineProperties(solidFill=T.GRIDLINE, w=6350)))
    if legend:
        chart.legend.position = "b"
        chart.legend.txPr = text()
        chart.legend.overlay = False
    else:
        chart.legend = None
    if chart.title is not None:
        chart.title.tx.rich.p[0].pPr = ParagraphProperties(defRPr=CharacterProperties(
            sz=900, b=False, solidFill=T.MUTED, latin=DFont(typeface=T.FONT_NAME)))
        for run in chart.title.tx.rich.p[0].r or []:
            run.rPr = CharacterProperties(sz=900, b=False, solidFill=T.MUTED, latin=DFont(typeface=T.FONT_NAME))
        chart.title.overlay = False


def _no_auto_title(chart) -> None:
    """R45b: the chart carries no title of its own (the cell above it is the title and follows the dropdown). Excel
    would otherwise make one from a single series, so the chart says the automatic title is deleted."""
    from openpyxl.xml.functions import Element                 # noqa: PLC0415
    ns = "http://schemas.openxmlformats.org/drawingml/2006/chart"
    write = chart._write

    def _write():
        tree = write()
        c = tree.find(f"{{{ns}}}chart")
        if c is not None and c.find(f"{{{ns}}}autoTitleDeleted") is None:
            c.insert(1 if c.find(f"{{{ns}}}title") is not None else 0, Element(f"{{{ns}}}autoTitleDeleted", val="1"))
        return tree
    chart._write = _write


def _line(colour: str, width_emu: int = 19050):
    from openpyxl.chart.shapes import GraphicalProperties  # noqa: PLC0415
    from openpyxl.drawing.line import LineProperties       # noqa: PLC0415
    return GraphicalProperties(ln=LineProperties(solidFill=colour, w=width_emu))


def _charts(ws, hws, series: dict, sel: dict, top_row: int, rows_tall: int, row_pt: float) -> None:
    from openpyxl.chart import BarChart, Reference, ScatterChart, Series  # noqa: PLC0415
    from openpyxl.chart.marker import Marker               # noqa: PLC0415
    from openpyxl.chart.series import SeriesLabel          # noqa: PLC0415
    from openpyxl.chart.data_source import StrRef          # noqa: PLC0415
    from openpyxl.chart.shapes import GraphicalProperties  # noqa: PLC0415
    from openpyxl.drawing.line import LineProperties       # noqa: PLC0415
    from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor  # noqa: PLC0415
    from openpyxl.drawing.xdr import XDRPositiveSize2D     # noqa: PLC0415
    from openpyxl.utils.units import pixels_to_EMU         # noqa: PLC0415

    widths = {c: W_GAP for c in range(1, 17)}
    for a, b in CARD_COLS:
        widths[a] = widths[b] = W_CARD
    widths[1] = 2.0
    gap = 12
    ch = int(rows_tall * row_pt * 96 / 72)

    def anchor(k: int):
        """R45b: chart k starts on the first column of its block (CHART_BLOCKS), where its title cell and its note
        cell stand, and fills the block less a gap (the last block to its edge)."""
        c1, c2 = CHART_BLOCKS[k]
        w = sum(_px(widths[c]) for c in range(c1, c2 + 1)) - (gap if k < len(CHART_BLOCKS) - 1 else 0)
        return OneCellAnchor(_from=AnchorMarker(col=c1 - 1, colOff=0, row=top_row - 1, rowOff=0),
                             ext=XDRPositiveSize2D(pixels_to_EMU(w), pixels_to_EMU(ch)))

    def scatter(title: str, keys: list, colours: list, y_format: str, names: list | None = None):
        ch_ = ScatterChart()
        ch_.title = None                                    # the title is the cell above, which follows the dropdown
        ch_.scatterStyle = "lineMarker"
        for i, key in enumerate(keys):
            xc, yc, r0, r1 = series[key]
            s = Series(Reference(hws, min_col=yc, min_row=r0, max_row=r1),
                       Reference(hws, min_col=xc, min_row=r0, max_row=r1), title=None)
            if names and names[i]:
                s.tx = SeriesLabel(strRef=StrRef(f=names[i]))
            s.marker = Marker(symbol="none")
            s.graphicalProperties = _line(colours[i])
            s.smooth = False
            ch_.series.append(s)
        _dark_chart(ch_, y_format=y_format, x_format="mmm yy", legend=bool(names))
        ch_.x_axis.majorUnit = 61
        return ch_

    price = scatter("Price, last 12 months", ["price"], [T.CHART_SERIES[0]],
                    '[>=100]$#,##0;[>=1]$#,##0.00;$0.00##')
    price.anchor = anchor(0)
    ws.add_chart(price)

    bar = BarChart()
    bar.type = "col"
    bar.title = None                                       # the cell above: "Revenue per week" or "per month"
    xc, yc, r0, r1 = series["weekly"]
    s = Series(Reference(hws, min_col=yc, min_row=r0, max_row=r1), title=None)
    s.graphicalProperties = GraphicalProperties(solidFill=T.CHART_SERIES[1], ln=LineProperties(noFill=True))
    bar.series.append(s)
    bar.set_categories(Reference(hws, min_col=xc, min_row=r0, max_row=r1))
    bar.gapWidth = 40
    _dark_chart(bar, y_format='[>=1000000000]$0.0,,,"bn";[>=1000000]$0.0,,"m";$0,"k"')
    bar.x_axis.tickLblSkip = 4
    bar.x_axis.tickMarkSkip = 4
    bar.anchor = anchor(1)
    ws.add_chart(bar)

    ws.cell(1, 1)                                           # (keeps the sheet's first cell)
    circ_name = f"{HELPER}!$A${SERIES_TOP - 2}"
    hws.cell(SERIES_TOP - 2, 1, "Circulating supply")
    supply = scatter("Circulating supply and free float, last 12 months", ["circ", "float"],
                     [T.CHART_SERIES[2], T.CHART_SERIES[0]], '[>=1000000000]0.0,,,"bn";[>=1000000]0,,"m";0,"k"',
                     names=[circ_name, sel["float_name"]])
    supply.anchor = anchor(2)
    ws.add_chart(supply)


def _side(colour: str = T.CARD_BORDER) -> Side:
    return Side(style="thin", color=colour)


def _box(ws, r1: int, c1: int, r2: int, c2: int, fill: PatternFill = T.FILL_CARD, colour: str = T.CARD_BORDER) -> None:
    """A card: the fill on every cell and a thin border round the block."""
    for r in range(r1, r2 + 1):
        for c in range(c1, c2 + 1):
            cell = ws.cell(r, c)
            cell.fill = fill
            cell.border = Border(left=_side(colour) if c == c1 else None, right=_side(colour) if c == c2 else None,
                                 top=_side(colour) if r == r1 else None, bottom=_side(colour) if r == r2 else None)


def _put(ws, r: int, c: int, value, font: Font, *, merge_to: int | None = None, align: Alignment = T.ALIGN_LEFT,
         fmt: str | None = None, fill: PatternFill | None = None):
    cell = ws.cell(r, c, value)
    cell.font, cell.alignment = font, align
    if fill is not None:
        cell.fill = fill
    if fmt:
        cell.number_format = fmt
    if merge_to and merge_to > c:
        ws.merge_cells(start_row=r, start_column=c, end_row=r, end_column=merge_to)
    return cell


def _write_page(ws, hws, names: list, refs: dict, default: str = DEFAULT_PROJECT) -> None:
    sel, series = refs["sel"], refs["series"]
    T.dark_sheet(ws, last_col=60, headings=False)
    ws.sheet_properties.tabColor = T.CHART_SERIES[0]
    ws.sheet_view.zoomScale = 100
    for c in range(1, 17):
        ws.column_dimensions[L(c)].width = W_GAP
    for a, b in CARD_COLS:
        ws.column_dimensions[L(a)].width = ws.column_dimensions[L(b)].width = W_CARD
    ws.column_dimensions["A"].width = 2.0
    wrap = Alignment(horizontal="left", vertical="center", wrap_text=True)
    wrap_top = Alignment(horizontal="left", vertical="top", wrap_text=True)
    section = T.font(T.SIZE_LABEL, bold=True, color=T.MUTED)
    f = lambda fid: "=" + sel[fid]                          # noqa: E731

    def height(r, h):
        ws.row_dimensions[r].height = h

    # ---- the top bar: the title and the dropdown
    height(1, 8)
    height(2, 26)
    _put(ws, 2, 2, "Project", T.font(T.SIZE_TITLE, bold=True), merge_to=3)
    _put(ws, 2, 5, "Choose a project", T.label_font(), merge_to=6,
         align=Alignment(horizontal="right", vertical="center"))
    sr, sc = int(SELECT[1:]), 8
    pick = _put(ws, sr, sc, default if default in names else names[0], T.font(12, bold=True),
                merge_to=sc + 1, align=Alignment(horizontal="center", vertical="center"))
    edge = Side(style="medium", color=T.CAVEAT)
    for c in (sc, sc + 1):
        ws.cell(sr, c).fill = T.FILL_CARD
        ws.cell(sr, c).border = Border(left=edge if c == sc else None, right=edge if c == sc + 1 else None, top=edge,
                                       bottom=edge)
    _put(ws, 2, 11, "◂ pick from the list. The whole page follows.", T.label_font(), merge_to=15)
    last = FIRST + len(names) - 1
    dv = DataValidation(type="list", formula1=f"{HELPER}!$A${FIRST}:$A${last}", allow_blank=False, showDropDown=False)
    dv.error, dv.errorTitle = "Pick one of the projects in the list.", "Project"
    dv.prompt, dv.promptTitle = "Pick a project. Everything on this page follows.", "Project"
    ws.add_data_validation(dv)
    dv.add(pick.coordinate)

    # ---- the name, the token and category, the Data label, the updated date
    height(3, 8)
    height(4, 34)
    height(5, 18)
    height(6, 16)
    _put(ws, 4, 2, f("name"), T.font(24, bold=True), merge_to=9)
    _put(ws, 5, 2, f("sub"), T.font(11, color=T.MUTED), merge_to=9)
    _box(ws, 4, 11, 6, 12)
    _box(ws, 4, 14, 6, 15)
    _put(ws, 4, 11, "DATA", section, merge_to=12, align=Alignment(horizontal="left", vertical="bottom", indent=1))
    _put(ws, 5, 11, f("label"), T.font(14, bold=True), merge_to=12, align=Alignment(horizontal="left", indent=1))
    _put(ws, 6, 11, f("label_detail"), T.font(8, color=T.MUTED), merge_to=12,
         align=Alignment(horizontal="left", indent=1))
    _put(ws, 4, 14, "UPDATED", section, merge_to=15, align=Alignment(horizontal="left", vertical="bottom", indent=1))
    _put(ws, 5, 14, f("updated"), T.font(14, bold=True), merge_to=15, align=Alignment(horizontal="left", indent=1))
    _put(ws, 6, 14, "by each series' cadence", T.font(8, color=T.MUTED), merge_to=15,
         align=Alignment(horizontal="left", indent=1))

    # ---- how the token gets paid (left), what we look for (right)
    height(7, 10)
    height(8, 16)
    for r in (9, 10, 11):
        height(r, 32)
    _put(ws, 8, 2, "HOW THE TOKEN GETS PAID", section, merge_to=9)
    _put(ws, 8, 11, "WHAT WE LOOK FOR", section, merge_to=15)
    _put(ws, 9, 2, f("paid"), T.font(11), merge_to=9, align=wrap)
    ws.merge_cells(start_row=10, start_column=2, end_row=11, end_column=9)
    c = ws.cell(10, 2, f("status"))
    c.font, c.alignment = T.font(9, color=T.CAVEAT), wrap_top
    for i, r in enumerate((9, 10, 11), start=1):
        _put(ws, r, 11, f(f"look{i}"), T.font(10), merge_to=15, align=wrap)

    # ---- the number cards: two rows of five
    height(12, 10)
    r0 = 13
    change = Alignment(horizontal="left", vertical="center", indent=1)
    for k, (cid, label, _kind) in enumerate(CARDS):
        c1, c2 = CARD_COLS[k % 5]
        top = r0 + (k // 5) * 5
        height(top, 18)
        height(top + 1, 34)
        height(top + 2, 17)
        height(top + 3, 24)
        height(top + 4, 8)
        _box(ws, top, c1, top + 3, c2)
        _put(ws, top, c1, label, T.label_font(), merge_to=c2,
             align=Alignment(horizontal="left", vertical="bottom", indent=1))
        _put(ws, top + 1, c1, f(f"{cid}_txt"), T.card_number_font(), merge_to=c2,
             align=Alignment(horizontal="left", vertical="center", indent=1))
        unit = '"x"' if cid == "payout" else '" pp"' if cid in PP_CARDS else "%"
        digits = ("0.00" if cid == "payout" else "0.0") + unit
        for c, span in ((c1, "30d"), (c2, "90d")):
            fmt = f'"{span}  "+{digits};"{span}  "-{digits};"{span}  "{digits}'
            _put(ws, top + 2, c, f(f"{cid}_c{span[:2]}"), T.font(9, color=T.MUTED), align=change, fmt=fmt)
            ref = f"{L(c)}{top + 2}"
            for colour, op in ((T.UP, ">"), (T.DOWN, "<")):
                ws.conditional_formatting.add(ref, FormulaRule(formula=[f"AND(ISNUMBER({ref}),{ref}{op}0)"],
                                                               font=Font(color=colour)))
        _put(ws, top + 3, c1, f(f"{cid}_note"), T.font(8, color=T.MUTED), merge_to=c2,
             align=Alignment(horizontal="left", vertical="top", wrap_text=True, indent=1))
        # the confidence tint of the card's number (the page's one use of a fill), and a grey dash for an unknown
        # (LibreOffice applies the first true rule of a range only, so the tint has its own range: the number's row)
        rng = f"{L(c1)}{top + 1}:{L(c2)}{top + 1}"
        tint = sel[f"{cid}_tint"]
        for code, shade in (("v", T.TINT_VERIFIED), ("c", T.TINT_CAVEAT), ("n", T.TINT_NOT_USABLE)):
            ws.conditional_formatting.add(rng, FormulaRule(
                formula=[f'{tint}="{code}"'], fill=PatternFill(start_color=shade, end_color=shade, fill_type="solid")))
        ws.conditional_formatting.add(rng, FormulaRule(formula=[f'${L(c1)}${top + 1}="{DASH}"'],
                                                       font=Font(color=T.MUTED)))

    # ---- the category key over the last four quarters
    r = r0 + 10
    height(r, 16)
    height(r + 1, 18)
    height(r + 2, 16)
    height(r + 3, 34)
    height(r + 4, 10)
    _put(ws, r, 2, "THE CATEGORY KEY, LAST FOUR QUARTERS", section, merge_to=15)
    _put(ws, r + 1, 2, f("key_name"), T.font(10), merge_to=15)
    for i, lab in enumerate(("Latest quarter", "One quarter back", "Two quarters back", "Three quarters back")):
        c1, c2 = CARD_COLS[i]
        _box(ws, r + 2, c1, r + 3, c2)
        _put(ws, r + 2, c1, lab, T.label_font(), merge_to=c2,
             align=Alignment(horizontal="left", vertical="bottom", indent=1))
        _put(ws, r + 3, c1, f(f"kq{i}"), T.font(11, bold=True), merge_to=c2,
             align=Alignment(horizontal="left", vertical="center", indent=1, wrap_text=True))

    # ---- the mechanism facts (left) and "Waiting on" (right)
    r = r + 5
    height(r, 16)
    _put(ws, r, 2, "THE MECHANISM, READ FROM THE DATA", section, merge_to=9)
    _put(ws, r, 11, "WAITING ON", section, merge_to=15)
    rows = max(len(FACTS), N_WAIT)
    _box(ws, r + 1, 2, r + rows, 9)
    _box(ws, r + 1, 11, r + rows, 15)
    for i in range(rows):
        rr = r + 1 + i
        height(rr, 26)
        if i < len(FACTS):
            _put(ws, rr, 2, FACTS[i], T.label_font(), merge_to=3,      # R45i: wraps, two lines at most
                 align=Alignment(horizontal="left", vertical="center", indent=1, wrap_text=True))
            if FACTS[i].startswith("Team tokens still to release"):    # R45k (Jake 2026-12-11): the hover note
                from openpyxl.comments import Comment             # noqa: PLC0415
                ws.cell(rr, 2).comment = Comment(TEAM_RELEASE_NOTE, "tracker")
            _put(ws, rr, 5, f(f"fact{i + 1}"), T.font(10), merge_to=9, align=wrap)
        if i < N_WAIT:
            _put(ws, rr, 11, f(f"wait{i + 1}"), T.font(9), merge_to=15,
                 align=Alignment(horizontal="left", vertical="center", indent=1))
    r = r + rows + 1
    height(r, 10)

    # ---- the three charts
    # R45b: each chart's title is the cell above it (the revenue title follows the dropdown: per week or per month),
    # and a note cell sits behind the middle of the see-through chart: empty, or the one-line note when the chosen
    # project's series is too short to chart (its series is then empty)
    height(r + 1, 18)
    for k, key in enumerate(("price", "rev", "supply")):
        c1, c2 = CHART_BLOCKS[k]
        _put(ws, r + 1, c1, f(f"t_{key}"), T.font(9, color=T.MUTED), merge_to=c2,
             align=Alignment(horizontal="left", vertical="bottom", indent=1))
    chart_top, chart_rows, row_pt = r + 2, 14, 16
    for rr in range(chart_top, chart_top + chart_rows):
        height(rr, row_pt)
    mid = chart_top + 4                                   # between the top gridline and the middle one
    for k, key in enumerate(("price", "rev", "supply")):
        c1, c2 = CHART_BLOCKS[k]
        ws.merge_cells(start_row=mid - 1, start_column=c1 + 1, end_row=mid + 1, end_column=c2)
        c = ws.cell(mid - 1, c1 + 1, f(f"cn_{key}"))
        c.font = T.font(9, color=T.CAVEAT)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    _charts(ws, hws, series, sel, chart_top, chart_rows, row_pt)
    r = chart_top + chart_rows
    height(r, 16)
    _put(ws, r, 2, f("chart_note"), T.font(8, color=T.MUTED), merge_to=15)
    height(r + 1, 8)

    # ---- the Project notes block
    r = r + 2
    height(r, 16)
    _put(ws, r, 2, "PROJECT NOTES", section, merge_to=15)
    _box(ws, r + 1, 2, r + N_NOTES, 15)
    for i in range(1, N_NOTES + 1):
        rr = r + i
        height(rr, 28)
        _put(ws, rr, 2, f(f"nl{i}"), T.font(9), merge_to=3,
             align=Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1))
        _put(ws, rr, 5, f(f"nv{i}"), T.font(10, bold=True), merge_to=6)
        _put(ws, rr, 8, f(f"nd{i}"), T.font(8, color=T.MUTED), merge_to=15, align=wrap)
    r = r + N_NOTES + 1
    height(r, 8)

    # ---- the legend
    for k in (1, 2, 3):
        height(r + k, 14)
    small = T.font(8, color=T.MUTED)
    _put(ws, r + 1, 2, T.LEGEND + " · a change is green when up, red when down", small, merge_to=15)
    _put(ws, r + 2, 2, "Changes are fixed 30-day and 90-day changes from the stored daily series (pp = percentage "
         "points). A dash means that change cannot be worked out. With neither, the card shows the level only.", small,
         merge_to=15)
    _put(ws, r + 3, 2, "A revenue change compares the last 30 or 90 days with the 30 or 90 before. A yield, dilution "
         "or payout change is the audit's formula now less the same formula 30 or 90 days earlier.", small, merge_to=15)
    r += 1
    # every touched cell without a fill takes the page background (a merged block keeps one colour)
    for row in ws.iter_rows(min_row=1, max_row=r + 3, min_col=1, max_col=16):
        for cell in row:
            if cell.fill is None or cell.fill.fill_type is None:
                cell.fill = T.FILL_BG
    ws.print_area = f"A1:P{r + 3}"
    ws.page_setup.orientation = "portrait"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True


# ====================================================================================================== the hook
def add_project(wb, ctx) -> dict:
    """Add the Project page and its hidden helper sheet to the reader workbook `wb` (reader_layout.apply_layout)."""
    _CACHE.clear()
    frozen = set(getattr(ctx.config, "FROZEN_PROJECTS", {}) or {})
    projects = [p for p in ctx.projects if p["name"] in frozen] or list(ctx.projects)
    level_only, unresolved = [], []
    rows = [_project(ctx, wb, p, level_only, unresolved) for p in projects]
    for n in (SHEET, HELPER):
        if n in wb.sheetnames:
            del wb[n]
    ws = wb.create_sheet(SHEET)
    hws = wb.create_sheet(HELPER)
    hws.sheet_state = "hidden"
    refs = _write_helper(hws, rows)
    default = default_project(rows)
    _write_page(ws, hws, [f["name"] for f in rows], refs, default)
    ratio = {"computed": list(_CACHE.get("computed") or []), "xcheck": list(_CACHE.get("xcheck") or []),
             "statuses": list(_CACHE.get("statuses") or [])}
    _CACHE.clear()
    LAST.clear()
    LAST.update({"default": default, "default_full": _full(next(f for f in rows if f["name"] == default)),
                 "projects": [f["name"] for f in rows], "level_only": level_only, "unresolved": unresolved,
                 "label_source": LABEL_SOURCE, "fields": {fid: refs["sel"][fid] for fid in FIELD_ORDER},
                 "ratio_changes": ratio["computed"], "ratio_xcheck": ratio["xcheck"], "statuses": ratio["statuses"]})
    return dict(LAST)

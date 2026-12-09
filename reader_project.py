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
card shows the level only (the change cell is empty). `LAST["level_only"]` lists each such card with its reason.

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
N_WEEKS = 53                       # weekly revenue bars: a label every 4th week lands on the first and the last
N_NOTES = 6                        # Project notes rows shown
N_WAIT = 7                         # "Waiting on" rows shown
DASH = "—"
LAST: dict = {}                    # the last build: {"projects", "level_only", "unresolved", "label_source"}

# ---- the Data label: lane B-core's reader_labels.data_label, or (until the merge) the temporary fallback below -------
try:                                                       # pragma: no cover - present after the merge
    from reader_labels import data_label as _data_label
    LABEL_SOURCE = "reader_labels.data_label"
except Exception:  # noqa: BLE001 - TEMPORARY: reader_labels is lane B-core's module, not on this branch yet
    _data_label = None
    LABEL_SOURCE = "reader_project._fallback_data_label (TEMPORARY - drop at the merge)"

# ---- TEMPORARY local code-label map (lane B-core owns the real one; replace at the merge) ----------------------------
CODE_WORDS = {"blocked": "waiting on data", "not wired": "not built yet", "not yet split": "not built yet",
              "by design": DASH, "n/a": "not available", "parked": "parked", "unranked": "unranked",
              "secondary": "also has this", "no new supply": "no new supply", "no emissions": "no emissions"}
DESTINATION_WORDS = {"burn": "burned", "hold": "held by the project", "distribute": "paid out to stakers or lockers",
                     "split": "split: part burned, part held or paid out"}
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
         "Programmed or discretionary", "Lock rate", "Unlocks, % of float a year")
CARD_COLS = ((2, 3), (5, 6), (8, 9), (11, 12), (14, 15))     # the five card slots: two columns each, a spacer between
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
    return T.pct(v)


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


def _stock_change(s: pd.Series, days: int) -> tuple[float | None, str]:
    """value on the last day held ÷ value `days` earlier − 1; both days must hold a row (reader.price_change)."""
    import reader                                          # noqa: PLC0415
    if s.empty:
        return None, "no daily series is held"
    return reader.price_change(s, days, s.index.max())


def _flow_changes(ctx, name: str, metric: str | None) -> tuple:
    """((30-day change, why), (90-day change, why)) of a revenue line, from the sums the audit's Data tab holds for the
    line's own series: the last 30 days against the 30 before, and the last 90 days against the 90 before, each per
    covered day (the level is annualised over covered days in the same way). A change is given only when both windows
    are covered and the earlier one is not 0. A monthly series has no 30-day change. Unknown stays unknown."""
    if not metric:
        return (None, "no revenue line is wired"), (None, "no revenue line is wired")
    key = f"{name}|{metric}"

    def num(head):
        v = ctx.A.data_field(key, head)
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None

    basis = str(ctx.A.data_field(key, "Q0 basis (flows): trailing days, or three complete calendar months for a "
                                      "monthly series") or "")
    monthly = "month" in basis.lower()
    now, prior = num("Now (flow: trailing 30d sum · stock: latest)"), num(
        "Prior 30d (flow: 30d ending -30d · stock: value at -30d)")
    dn, dp = num("Now: days of the 30 the series covered"), num("Prior 30d: days covered")
    if monthly:
        c30 = (None, "the series is monthly, so it has no 30-day change")
    elif None in (now, prior, dn, dp) or dn < 30 or dp < 30:
        c30 = (None, f"the last 30 days cover {dn if dn is None else int(dn)} days and the 30 before cover "
                     f"{dp if dp is None else int(dp)}; both must cover 30")
    elif prior == 0:
        c30 = (None, "the 30 days before sum to 0, so there is no rate of change")
    else:
        c30 = (now / prior - 1, "audit Data tab: last 30 days ÷ the 30 days before − 1")
    q0, q1 = num("Q0 (flow: trailing 90d sum, or 3 complete months for a monthly series — see Q0 basis · stock: 90d "
                 "avg)"), num("Q1 (90d ending -90d)")
    d0, d1 = num("Q0: days of the 90 the series existed for"), num("Q1: days of the 90 covered")
    if None in (q0, q1, d0, d1) or d0 <= 0 or d1 < 89:
        c90 = (None, f"the 90 days before cover {d1 if d1 is None else int(d1)} days; they must cover all of them")
    elif q1 == 0:
        c90 = (None, "the 90 days before sum to 0, so there is no rate of change")
    else:
        c90 = ((q0 / d0) / (q1 / d1) - 1, "audit Data tab: last 90 days ÷ the 90 days before − 1, per covered day")
    return c30, c90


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
def _fallback_data_label(ctx, project: str) -> dict:
    """TEMPORARY (drop at the merge: lane B-core's reader_labels.data_label replaces it). Jake's B5 rules on the Summary
    row's headline numbers: a number is sound when its cell is verified, or carries only a shape caveat (lumpy,
    concentrated, one-off), which also gives a tag. Good: all sound, or all but one. OK: more than half. Thin: half or
    fewer, or the category's key number is not a number. Updated: the audit's latest data date of the core series."""
    import reader                                          # noqa: PLC0415
    A = ctx.A
    heads = [reader.SUMMARY_SOURCES[k] for k in ("mcap", "fdv", "rev_q0", "hvy", "dil_mc", "nhy", "nfp", "buy", "dil",
                                                 "payout")]
    sound, total, tags, waiting = 0, 0, [], []
    for sheet, head in heads:
        src = A.cell(sheet, head, project)
        total += 1
        if src is None or src.num is None:
            words, until = _why_text(src)
            if words.startswith("waiting"):
                waiting.append({"what": reader.short_header(head) if hasattr(reader, "short_header") else head,
                                "until": until})
            continue
        t, c = _tint(src), str(src.comment or "")
        shape = [w for k, w in _SHAPE if k in c]
        data_caveat = any(k in c for k, _w in _DATA_CAVEAT)
        if t in ("v", "") or (t == "c" and shape and not data_caveat):
            sound += 1
            tags += shape if t == "c" else []
    key = (ctx.keys or {}).get(project)
    key_ok = bool(key) and key[1] is not None
    label = "Good" if sound >= total - 1 else "OK" if sound * 2 > total else "Thin"
    if not key_ok:
        label = "Thin"
        tags.append("key not formed")
    upd = A.cell(MASTER, "Latest data date (core series)", project)
    try:
        updated = pd.Timestamp(str(upd.text)[:10]).date() if upd is not None and upd.text else None
    except Exception:  # noqa: BLE001
        updated = None
    return {"label": label, "sound": sound, "total": total, "tags": list(dict.fromkeys(tags)), "updated": updated,
            "waiting": waiting}


def data_label(ctx, project: str) -> dict:
    if _data_label is not None:
        return _data_label(ctx, project)
    return _fallback_data_label(ctx, project)


# ====================================================================================================== one project
def _annualised_s13(ctx, name: str, role: str, head: str):
    """(annualised value or None, the audit cell, the series' metric, covered days). The S13 line's last 90 days × 365 ÷
    the days of the 90 its series covers - the Summary's own annualisation, on the S13 line."""
    import build_workbook as bw                            # noqa: PLC0415
    src = ctx.A.cell(CP, head, name)
    metric = bw.s13_metric(name, role)
    days = ctx.A.data_field(f"{name}|{metric}", "Q0: days of the 90 the series existed for") if metric else None
    if src is None or src.num is None or not isinstance(days, (int, float)) or days <= 0:
        return None, src, metric, days
    return src.num * 365 / float(days), src, metric, days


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


def _cards(ctx, name: str, level_only: list) -> dict:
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
    series = {"price": p_s, "fdv": _s(ctx, name, "fdv_usd"), "mcap": _s(ctx, name, "market_cap_usd"), "ffmc": ffmc_s}
    q = _quarters(ctx, name)
    for cid, label, kind in CARDS:
        src, v = srcs[cid], levels[cid]
        c30 = c90 = None
        why30 = why90 = ""
        if v is not None:
            if cid in series:
                c30, why30 = _stock_change(series[cid], 30)
                c90, why90 = _stock_change(series[cid], 90)
            elif cid in ("rev", "hrev"):
                (c30, why30), (c90, why90) = _flow_changes(ctx, name, rev_m if cid == "rev" else hrev_m)
            else:
                why30 = "no daily series of this ratio is stored, and the audit forms it a quarter at a time"
                if cid in ("hvy", "nhy") and cid in q and None not in q[cid]:
                    c90, why90 = (q[cid][0] - q[cid][1]) * 100, "the audit's Trajectory row: latest quarter − the one before"
                elif cid == "dil" and all(k in q and None not in q[k] for k in ("hvy", "nhy")):
                    c90 = ((q["hvy"][0] - q["nhy"][0]) - (q["hvy"][1] - q["nhy"][1])) * 100
                    why90 = "holder value yield − net holder yield, latest quarter − the one before (Trajectory rows)"
                elif cid == "payout":
                    why90 = "no daily series and no quarter history of this ratio is stored"
                else:
                    why90 = "the quarter before is not formed on the audit's Trajectory row"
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
            nd = 1 if cid in PP_CARDS else 3                # one decimal as shown: a change never reads "-0.0"
            out[cid] = {"txt": _level_text(v, kind), "num": float(v),
                        "c30": "" if c30 is None else round(float(c30), nd) + 0.0,
                        "c90": "" if c90 is None else round(float(c90), nd) + 0.0, "note": note,
                        "tint": "" if cid == "ffmc" else _tint(src)}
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
        return T.pct(src.num)
    text = reader.plain(src.text) if src.text else ""
    if src.num is None and (not text or text.lower().startswith("n/a") or reader.code_of(text) != "n/a"
                            or text.lower() == "not sourced yet"):
        if text.lower() == "not sourced yet" or not text:
            return f"{DASH} not sourced yet"
        words, _u = _why_text(src)
        return f"{DASH} {words[len('not available: '):] if words.startswith('not available: ') else words}"
    text = _clean(text)
    if kind == "destination":
        return DESTINATION_WORDS.get(text.strip().lower(), text)
    if kind == "programmed":
        return {"yes": "programmed (contract-enforced)", "no": "discretionary (revisable by governance)"}.get(
            text.strip().lower(), text)
    return text[:140]


def _facts(ctx, name: str) -> list:
    A = ctx.A
    A3, A4 = "A3 Revenue Buyback", "A4 Permanent Burn"
    share = A.cell(A3, "Share applied to this window", name)
    status = A.cell(A3, "Status of that window's split", name)
    if share is not None and share.num is not None:
        st = _fact(status)
        share_text = T.pct(share.num) + (f" · {st}" if st and not st.startswith(DASH) else "")
    elif share is None and A.cell(A4, "Documented share burned", name) is not None:
        b = A.cell(A4, "Documented share burned", name)
        share_text = (T.pct(b.num) + " burned") if b.num is not None else _fact(b)
    else:
        share_text = _fact(share, "pct")
    return [_fact(A.cell(MASTER, "Buyback status", name)),
            _fact(A.cell(MASTER, "Burn status", name)),
            _fact(A.cell(A3, "Buyback destination", name), "destination"),
            share_text,
            _fact(A.cell(A3, "Programmed?", name), "programmed"),
            _fact(A.cell(CP, "Holding demand — lock rate", name), "pct"),
            _fact(A.cell(CP, "Dilution (e) unlocks (annualised) ÷ free float", name), "pct")]


def _fmt_by_format(v, fmt: str) -> str:
    """A reader cell's value as the page shows it: codes in plain words, numbers by the cell's own number format."""
    import reader                                          # noqa: PLC0415
    if v is None or v == "":
        return DASH
    if isinstance(v, str):
        if v.startswith(reader.BLOCKED_UNTIL):
            return f"waiting on data until {_date_words(v[len(reader.BLOCKED_UNTIL):].strip()[:10])}"
        return CODE_WORDS.get(v, v)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return str(v)
    f = str(fmt or "")
    if "pp" in f:
        return f"{v:+.1f} pp"
    if "%" in f:
        return T.pct(v)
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
        definition = str(ws.cell(r, 3).value or "")
        if len(value) > 40:
            value = _NOTE_INTERNAL.sub("", reader.plain(value)).replace("  ", " ")
        definition = _NOTE_INTERNAL.sub("", definition)
        if len(value) > 40:                                # a text note: the text is the row, in the wide column
            value, definition = "note", value
        if len(definition) > 260:
            definition = definition[:257].rstrip() + "…"
        out.append((str(label), value, definition))
    return out


# TEMPORARY (R45 B-project): column headings in plain words for the "Waiting on" list, until B-core's label module
# gives them. Each pair is (pattern, replacement), applied in order.
WAIT_WORDS = (
    (r"Retired ÷ \(emis \+ unlocks\)", "Burn ÷ new supply"),
    (r"Burned ÷ \(emissions \+ unlocks\)", "Burn ÷ new supply"),
    (r"^To holders ÷ new supply", "Paid to holders ÷ new supply"),
    (r"^\$ per token emitted", "Dollars earned per token emitted"),
    (r", −1 qtrs?$", ", one quarter back"),
    (r", −2 qtrs?$", ", two quarters back"),
    (r", −3 qtrs?$", ", three quarters back"),
    (r"^Key: change vs previous quarter$", "Category key, change on the quarter before"),
    (r"^Quarter change: (.+)$", r"\1, change on the quarter before"),
    (r"^Quarter change$", "Change on the quarter before"),
    (r"^Archetype key$", "Category key"),
    (r"^Issuance − burn \(tokens\), change$", "New supply less burn in tokens, change"),
    (r"^Issuance − burn \(\$\)$", "New supply less burn in dollars"),
    (r"^Derived issuance − burn$", "New supply less burn, derived"),
    (r" \(S13 line\)| \(S13\)", ""),
    (r" \(x\)| \(ii\)", ""),
    (r" \(tokens\)", ", in tokens"),
    (r" \(\$\)", ", in dollars"),
    (r"^Network economics: rev ÷ emissions$", "Network economics: revenue ÷ emissions"),
    (r"^NRR\b", "Net revenue retention"),
)


def _wait_words(what: str) -> str:
    import re                                              # noqa: PLC0415
    out = str(what)
    for pat, new in WAIT_WORDS:
        out = re.sub(pat, new, out)
    return out[:1].upper() + out[1:]


def _waiting(ctx, name: str, cards: dict) -> list:
    """Everything blocked on the project's rows of the reader's tables, with the day it clears: [(what, until)]."""
    import reader                                          # noqa: PLC0415
    seen, out = set(), []

    def add(what, until):
        what = _wait_words(what)
        if what not in seen:
            seen.add(what)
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
                add(col.header, _until(v, c.comment.text if c.comment else ""))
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
         "category": getattr(reader, f"A{arch}_TAB", DASH) if arch else DASH,
         "label": lab.get("label") or DASH,
         "label_detail": (f"{lab.get('sound')} of {lab.get('total')} sound"
                          + (" · " + ", ".join(lab["tags"]) if lab.get("tags") else ""))[:40],
         "updated": _date_words(lab["updated"]) if lab.get("updated") else DASH,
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
    f["float_name"] = "Free float" if len(flt) else "Free float (no daily series held)"
    notes_c = []
    if not weekly:
        w, _u = _why_text(ctx.A.cell(CP, "REVENUE Q0 ($) — S13", name))
        notes_c.append(f"Revenue chart: no revenue line series yet ({w}).")
    elif all(v is None for _d, v in weekly):
        notes_c.append(f"Revenue chart: no week of the last {N_WEEKS} holds all 7 days.")
    elif cadence == "monthly":
        notes_c.append("Revenue chart: this series is monthly, so each bar is one month's revenue.")
    elif cadence == "weekly":
        n = sum(v is not None for _d, v in weekly)
        notes_c.append(f"Revenue chart: this series is stored once a week, held for {n} of the last {N_WEEKS} weeks.")
    else:
        n = sum(v is not None for _d, v in weekly)
        if n < N_WEEKS:
            notes_c.append(f"Revenue chart: {n} of {N_WEEKS} weeks hold every day, and only those show a bar.")
    if 0 < len(circ) < 300:
        notes_c.append(f"Supply chart: circulating supply is held for {len(circ)} days of the last 12 months.")
    if not len(flt):
        notes_c.append("Supply chart: no daily free-float series is held, so only circulating supply is drawn.")
    f["chart_note"] = " ".join(notes_c)
    f["_series"] = {"price": price, "circ": circ, "float": flt, "weekly": weekly}
    return f


# ====================================================================================================== the sheets
FIELD_ORDER = (["name", "token", "category", "sub", "label", "label_detail", "updated", "paid", "status", "look1",
                "look2", "look3", "key_name", "kq0", "kq1", "kq2", "kq3"]
               + [f"{cid}_{k}" for cid, _l, _k in CARDS for k in ("txt", "num", "c30", "c90", "note", "tint")]
               + [f"fact{i}" for i in range(1, len(FACTS) + 1)] + [f"wait{i}" for i in range(1, N_WAIT + 1)]
               + [f"n{k}{i}" for i in range(1, N_NOTES + 1) for k in ("l", "v", "d")]
               + ["chart_note", "float_name"])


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

    def block(key: str, npts: int, xy: list, gap_na: bool = False) -> None:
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
            miss = "NA()" if gap_na else '""'
            ws.cell(r, c0 + 1, f'=IF(INDEX({yr},1,$B$1)="",{miss},INDEX({yr},1,$B$1))')
        series[key] = (c0, c0 + 1, top + 2, top + 1 + npts)
        c0 = y0 + n + 1

    import reader                                          # noqa: PLC0415

    def daily(s: pd.Series, end) -> list:
        """The held points, oldest first. The rows after the last held point carry a date and NO value: their y is
        empty here and #N/A in the selected column, so nothing is drawn on a day that holds no value. A date is kept on
        those rows because one text x would make Excel number every point 1, 2, 3."""
        pts = [(reader.excel_serial(d), float(v)) for d, v in s.items()][-N_DAILY:]
        last_x = pts[-1][0] if pts else reader.excel_serial(end)
        return pts + [(last_x, "")] * (N_DAILY - len(pts))

    ends = [next((x.index.max() for x in (f["_series"]["circ"], f["_series"]["price"]) if len(x)),
                 pd.Timestamp("2026-01-01")) for f in rows]
    block("price", N_DAILY, [daily(f["_series"]["price"], ends[i]) for i, f in enumerate(rows)], gap_na=True)
    block("circ", N_DAILY, [daily(f["_series"]["circ"], ends[i]) for i, f in enumerate(rows)], gap_na=True)
    block("float", N_DAILY, [daily(f["_series"]["float"], ends[i]) for i, f in enumerate(rows)], gap_na=True)
    wk = []
    for f in rows:
        wl = f["_series"]["weekly"]
        w = [(f"{d.day} {d:%b %y}", "" if v is None else v)
             for k, (d, v) in enumerate(wl)]
        wk.append(w + [(" ", "")] * (N_WEEKS - len(w)))
    block("weekly", N_WEEKS, wk)
    return {"sel": sel, "series": series}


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
    chart.graphical_properties = GraphicalProperties(solidFill=T.CARD, ln=LineProperties(solidFill=T.CARD_BORDER, w=6350))
    chart.plot_area.graphicalProperties = GraphicalProperties(solidFill=T.CARD, ln=none)
    chart.roundedCorners = False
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
    total = sum(_px(widths[c]) for c in range(2, 16))
    gap = 12
    cw = (total - 2 * gap) // 3
    ch = int(rows_tall * row_pt * 96 / 72)

    def anchor(k: int):
        x = k * (cw + gap)
        col = 2
        while x >= _px(widths[col]):
            x -= _px(widths[col])
            col += 1
        return OneCellAnchor(_from=AnchorMarker(col=col - 1, colOff=pixels_to_EMU(x), row=top_row - 1, rowOff=0),
                             ext=XDRPositiveSize2D(pixels_to_EMU(cw), pixels_to_EMU(ch)))

    def scatter(title: str, keys: list, colours: list, y_format: str, names: list | None = None):
        ch_ = ScatterChart()
        ch_.title = title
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
    bar.title = "Revenue per bar, last 12 months"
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


def _write_page(ws, hws, names: list, refs: dict) -> None:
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
    pick = _put(ws, sr, sc, DEFAULT_PROJECT if DEFAULT_PROJECT in names else names[0], T.font(12, bold=True),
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
    _put(ws, 6, 14, "the oldest last day held", T.font(8, color=T.MUTED), merge_to=15,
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
        unit = '" pp"' if cid in PP_CARDS else "%"
        digits = "0.0" + unit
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
            _put(ws, rr, 2, FACTS[i], T.label_font(), merge_to=3,
                 align=Alignment(horizontal="left", vertical="center", indent=1))
            _put(ws, rr, 5, f(f"fact{i + 1}"), T.font(10), merge_to=9, align=wrap)
        if i < N_WAIT:
            _put(ws, rr, 11, f(f"wait{i + 1}"), T.font(9), merge_to=15,
                 align=Alignment(horizontal="left", vertical="center", indent=1))
    r = r + rows + 1
    height(r, 10)

    # ---- the three charts
    chart_top, chart_rows, row_pt = r + 1, 14, 16
    for rr in range(chart_top, chart_top + chart_rows):
        height(rr, row_pt)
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
        height(rr, 40)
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
         "points). An empty change cannot be worked out, so only the level shows.", small, merge_to=15)
    _put(ws, r + 3, 2, "A revenue change compares the last 30 or 90 days with the 30 or 90 before. A yield's 90-day "
         "change is the latest quarter less the one before.", small, merge_to=15)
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
    _write_page(ws, hws, [f["name"] for f in rows], refs)
    _CACHE.clear()
    LAST.clear()
    LAST.update({"projects": [f["name"] for f in rows], "level_only": level_only, "unresolved": unresolved,
                 "label_source": LABEL_SOURCE, "fields": {fid: refs["sel"][fid] for fid in FIELD_ORDER}})
    return dict(LAST)

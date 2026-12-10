"""reader_labels.py - THE DATA LABEL (R45, Jake 2026-12-09, B5). It replaces "Confidence (share green)" on the front pages.

    data_label(ctx, project) -> {"label": "Good" | "OK" | "Thin", "sound": int, "total": int, "tags": [str],
                                 "updated": date | None, "waiting": [{"what": str, "until": str | None}], ...}
    label_counts(ctx)        -> {"Good": n, "OK": n, "Thin": n}        (the frozen projects)

`ctx` is the reader build's Ctx (reader.Ctx: the audit workbook, the stored series, config). `project` is a project's
name or its config dict. Presentation only: the label is read off the bands and reasons the audit cells already carry.
No value is computed, changed or estimated here.

THE RULE (Jake):
    - Count the row's headline numbers (HEADLINES: the numbers on the project's All projects row that come from an
      audit cell, and its category's key number).
    - A number is SOUND when its audit cell is green, or amber with only a SHAPE caveat (CONCENTRATED, LUMPY, one-off).
      A shape caveat shows the small tag "lumpy". A stitched series whose handover check passed is sound too, with
      no tag (decision 7, Jake 2026-12-10).
    - A number with a DATA caveat (a coverage hole, a stitched series with no passed check, a handover check not
      passed, stale, modelled, flagged), a red cell, or a code in place of the number (n/a, blocked, not wired, not yet split) is NOT sound.
    - A cell the audit file gives NO BAND (dilution as % of market cap, the A2 and A4 keys, a key computed in the
      reader) is classed by its INPUT SERIES (lane A-R's finding 3): the Data-tab row of every series its formula
      names. Every input green: sound. Every caveated input a shape caveat: sound, tagged lumpy. Any input with a data
      caveat or a red band: not sound. No green is assumed: a no-band cell whose inputs cannot be read is not counted.
    - Not counted either way: a number that does not apply to the project ("by design") and a key whose old history
      is still loading.
    - THE DENOMINATOR is the row's headline numbers that apply to the project ("total"). A number that is missing
      (n/a, waiting on data, not built yet, not yet split) is in the denominator and is not sound, so a row cannot
      read Good by having few numbers.
    - Good: every headline number is sound, or all but one. OK: more than half are. Thin: half or fewer, or the
      category's key number is waiting on data (blocked).
    - Updated (R45e, Jake 2026-12-10: "'Updated' respects cadence"): each series behind the row's headline numbers
      (SERIES BEHIND, below) is judged against its own cadence (series_cadence, is_current). Updated is the oldest last
      day held among the series BEHIND their cadence. With none behind it is the as-of date, or "<month>, monthly"
      where the oldest of the series is a current monthly one. "updated_text" carries that text; "updated" stays a
      date (the monthly series' last day held).

HOW A CAVEAT IS CLASSIFIED (classify): build_workbook.confidence_for writes an amber cell's reasons after the line
"AMBER — a real number, qualified:", joined by " | "; a ratio of two series (_weaker_input_band) lists each input's
reasons as "<series>: <reasons>". Each reason is classified by its opening words (SHAPE_MARKS, DATA_MARKS). A reason
that matches neither is recorded in UNCLASSIFIED and counted as a data caveat, so an unknown reason never reads sound.
"""
from __future__ import annotations

import re

GOOD, OK, THIN = "Good", "OK", "Thin"
LUMPY_TAG = "lumpy"
AMBER_MARK = "AMBER — a real number, qualified:"

# a reason's opening words -> its class
SHAPE_MARKS = ("CONCENTRATED", "LUMPY", "ONE-OFF", "One-off", "one-off")
DATA_MARKS = (
    "STITCHED SERIES", "DECLARED HANDOVER", "covers only", "a single observation", "PARTLY MODELLED", "PARTIAL",
    "ESTIMATE", "stale", "STALE", "NOT COMPARABLE", "DESTINATION INDETERMINATE", "THE FLOW RECONCILIATION DID NOT RUN",
    "DOES NOT RECONCILE", "THIS IS THE CAP", "VALIDATION", "flagged to the Review Queue", "FLAGGED", "hand-entered",
    "months NOT FORMED", "MANUAL OVERRIDE", "MODELLED", "organic window", "the burn MECHANISM", "HANDOVER",
    "SERIES BREAK", "RESTATEMENT", "LOCKUP", "not yet checked", "unconfirmed", "Q0 days not held",
    "Q0 COVERS", "SCHEDULE leg", "NOT YET RESTATED",       # a coverage hole, a schedule (modelled) leg, a restatement due
)
# the second and later windows of one concentration note ("CONCENTRATED — Now (…): … | Q0 (…): …")
_SHAPE_CONTINUED = re.compile(r"^(?:Now|Q0|Q-?\d|Prior 30d|Y1)\b.*\bof this window\b")
_WEAKER = "the weaker band of the two series this ratio divides"
_SERIES_PREFIX = re.compile(r"^[a-z][a-z0-9_]*: ")
UNCLASSIFIED: dict = {}          # {reason's opening words: count} — every reason no rule matched, on this process


def _reasons(comment: str) -> list:
    """The reasons an amber cell's comment gives, one string each."""
    text = str(comment or "")
    out = []
    if AMBER_MARK in text:
        paras = [p.strip() for p in text.split(AMBER_MARK, 1)[1].split("\n\n") if p.strip()]
        first = True
        for p in paras:
            if p.startswith(_WEAKER):
                first = False
                continue
            if first or _SERIES_PREFIX.match(p):
                out += [x.strip() for x in _SERIES_PREFIX.sub("", p).split(" | ") if x.strip()]
            first = False
    for p in text.split("\n\n"):
        p = p.strip()
        if p.startswith(("STALE —", "FLAGGED —", "MANUAL OVERRIDE")) or re.match(r"^[a-z][a-z0-9_]*: MANUAL OVERRIDE", p):
            out.append(_SERIES_PREFIX.sub("", p))
    return out


# R45b decision 7 (Jake 2026-12-10): a stitched series counts as sound when its handover check passed. The audit records
# the check on the cell, after the STITCHED SERIES reason, as "DECLARED HANDOVER (<declared>): OVERLAP CHECK PASSED ..."
# or "... REFERENCE CHECK PASSED ..." (build_workbook.handover_overlap / handover_reference_check, written by
# confidence_for). A check NOT PASSED, a seam UNCHECKED, or a stitch with no check recorded stays a data caveat.
STITCH_MARK = "STITCHED SERIES"
_CHECK_PASSED = re.compile(r"^DECLARED HANDOVER\b.*?: (?:OVERLAP|REFERENCE) CHECK PASSED\b")
_CHECK_TAIL = "the same at one block"           # a reference check's second part, after " | "


def classify(comment: str) -> tuple[str, list]:
    """('shape' | 'sound' | 'data', [(class, reason)]) for an amber cell's comment. 'shape' only when every reason is a
    shape caveat or a checked seam, and one is a shape caveat; 'sound' when every reason is a stitch whose handover
    check passed (decision 7); a cell with no reason found is 'data' (an amber with nothing said is not assumed
    harmless)."""
    reasons = _reasons(comment)
    passed = any(_CHECK_PASSED.match(r) for r in reasons)
    kinds, prev = [], None
    for r in reasons:
        if passed and (r.startswith(STITCH_MARK) or _CHECK_PASSED.match(r)
                       or (prev == "seam" and r.startswith(_CHECK_TAIL))):
            k = "seam"
        elif r.startswith(SHAPE_MARKS):
            k = "shape"
        elif r.startswith(DATA_MARKS):
            k = "data"
        elif prev == "shape" and _SHAPE_CONTINUED.match(r):
            k = "shape"
        else:
            k = "unclassified"
            head = re.split(r"[:—(]| - ", r)[0].strip()[:60]
            UNCLASSIFIED[head] = UNCLASSIFIED.get(head, 0) + 1
        kinds.append((k, r))
        prev = k
    if kinds and all(k in ("shape", "seam") for k, _ in kinds):
        return ("shape" if any(k == "shape" for k, _ in kinds) else "sound"), kinds
    return "data", kinds


# ---- the headline numbers --------------------------------------------------------------------------------------------
# (label, audit sheet, header prefix). The category key is added per project (ctx.keys).
HEADLINES = (
    ("Price", "Master", "Price — spot ($)"),
    ("FDV", "Master", "FDV ($)"),
    ("Revenue", "CP Comparability", "REVENUE Q0 ($) — S13"),
    ("Holder revenue", "CP Comparability", "HOLDER REVENUE Q0 ($) — S13"),
    ("Holder value yield", "CP Comparability", "HOLDER VALUE YIELD"),
    ("Dilution % of market cap", "CP Comparability", "DILUTION, % OF MARKET CAP"),
    ("Net holder yield", "CP Comparability", "NET HOLDER YIELD"),
)
KEY_LABEL = "Category key"
_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
_UNTIL = re.compile(r"(?:until|clear(?:s|ed)? by|by|forms on|from the as-of|held from|due)\s+(\d{4}-\d{2}-\d{2})")
_CACHE: dict = {}


def _name(project) -> str:
    return project["name"] if isinstance(project, dict) else str(project)


def _until(text: str):
    m = _UNTIL.search(str(text or ""))
    return m.group(1) if m else None


NOT_A_BAND = ("FFF2CC", "F2F2F2", "F7F8FA")      # the headline-key highlight, the declared-0 grey, the row stripe
_SERIES_IN_FORMULA = re.compile(r'"\|([a-z][a-z0-9_]*)"')
_SAME_ROW_REF = re.compile(r"(?<![A-Za-z!$:])\$?([A-Z]{1,3})\$?(\d+)(?![\d(:])")


def _formula_series(A, sheet: str, coord: str, depth: int = 2) -> set:
    """The series a cell's formula names ("|metric" in a Data lookup), following same-sheet cell references."""
    ws = A.wb[sheet]
    f = ws[coord].value
    if not isinstance(f, str) or not f.startswith("="):
        return set()
    out = set(_SERIES_IN_FORMULA.findall(f))
    if not out and depth > 0:
        bare = re.sub(r"(?:'[^']+'|[A-Za-z_][\w &]*)!\$?[A-Z]{1,3}\$?\d+(?::\$?[A-Z]{1,3}\$?\d+)?", "", f)
        for col, row in set(_SAME_ROW_REF.findall(bare)):
            out |= _formula_series(A, sheet, f"{col}{row}", depth - 1)
    return out


def _inputs_class(A, src, name: str) -> tuple:
    """(state, why) for a numeric audit cell that carries no band, from the bands of the series its formula names."""
    series = sorted(_formula_series(A, src.sheet, src.coord))
    seen, shape, data = 0, [], []
    for m in series:
        conf = str(A.data_field(f"{name}|{m}", "Confidence") or "").strip().upper()
        why = str(A.data_field(f"{name}|{m}", "Why not green") or "")
        if conf == "GREEN":
            seen += 1
        elif conf == "RED":
            if A.data_field(f"{name}|{m}", "Points") not in (None, "", 0, "0"):
                seen += 1
                data.append(f"{m}: not usable")
        elif conf == "AMBER":
            seen += 1
            kind, kinds = classify(AMBER_MARK + " " + why)
            if kind == "sound":
                continue
            (shape if kind == "shape" else data).append(f"{m}: {re.split(r'(?<=[.;])\s', why)[0][:140]}")
    if not seen:
        return "skip", "no band in the audit file, and no input series could be read"
    if data:
        return "unsound", data[0]
    if shape:
        return "lumpy", shape[0]
    return "sound", ""


def _judge(src, label: str, asof, A=None, name: str = "") -> dict:
    """One headline number: {"what", "state": sound | lumpy | unsound | waiting | skip, "why"}."""
    import build_workbook as bw                            # noqa: PLC0415
    import reader                                          # noqa: PLC0415
    out = {"what": label, "state": "skip", "why": "", "until": None}
    if src is None:
        return out
    text = str(src.text or "").strip()
    if src.num is None:
        if not text:
            out["why"] = "does not apply to this project"
            return out
        if text.lower() in (reader.NO_NEW_SUPPLY, reader.NO_EMISSIONS):
            out["state"], out["why"] = "sound", text
            return out
        code = reader.code_of(text)
        reason = f"{text} {src.comment or ''}"
        if code == "by design":
            out["why"] = "does not apply to this project"
        elif reader.history_filling(reason, asof):
            out["why"] = "old history is still loading"
        elif code == "blocked":
            out["state"], out["why"], out["until"] = "waiting", "waiting on data", _until(reason)
        else:
            out["state"], out["why"] = "unsound", {"not wired": "not built yet", "not yet split": "not yet split"}.get(
                code, "no number")
        return out
    rgb = str(src.fill.fgColor.rgb)[-6:] if src.fill is not None else None
    if rgb is None or rgb in NOT_A_BAND:
        state, why = _inputs_class(A, src, name) if A is not None else ("skip", "no band in the audit file")
        out["state"], out["why"] = state, why
        return out
    if rgb == str(bw.FILL_GREEN.fgColor.rgb)[-6:]:
        out["state"] = "sound"
    elif rgb == str(bw.FILL_AMBER.fgColor.rgb)[-6:]:
        kind, kinds = classify(src.comment)
        first = kinds[0][1] if kinds else "a caveat with no reason given"
        out["state"] = {"shape": "lumpy", "sound": "sound"}.get(kind, "unsound")
        out["why"] = re.split(r"(?<=[.;])\s", first)[0][:160]
    elif rgb == str(bw.FILL_RED.fgColor.rgb)[-6:]:
        out["state"], out["why"] = "unsound", "not usable"
    else:
        out["state"], out["why"] = "unsound", "stale, hand-entered, modelled or under review"
    return out


def _series_behind(ctx, name: str) -> list:
    """SERIES BEHIND the row's headline numbers: the price, the circulating supply, the two S13 revenue lines (the
    headline revenue series where the lines are not split) and the series holder value is read from."""
    config, bw = ctx.config, ctx.bw
    out = ["price_usd", "circulating_supply_used"]
    for role in ("revenue", "holder_revenue"):
        m = bw.s13_metric(name, role)
        if m:
            out.append(m)
    if not bw.s13_metric(name, "revenue"):
        out.append(config.revenue_headline_metric(name))
    p = ctx.p(name)
    if "holder_value_revenue_usd" in config.metrics_for_project(p):
        out.append("holder_value_revenue_usd")
    return list(dict.fromkeys(m for m in out if m))


# ---- Updated, by cadence (R45e item 2, Jake 2026-12-10) ---------------------------------------------------------------
# "'Updated' respects cadence. A monthly series whose last complete month is held counts as current. Show it as 'Nov,
# monthly'. Only a series behind its own cadence makes a row look old."
DAILY, WEEKLY, MONTHLY, EPOCH = "daily", "weekly", "monthly", "epoch"


def series_cadence(config, name: str, metric: str, g=None) -> tuple:
    """(cadence, period_days) of one stored series: ("daily", 1), ("weekly", 7), ("epoch", n) or ("monthly", None).

    config.SERIES_CADENCE first, where the build has one (lane F's table; keyed (project, metric) or metric, a value of
    "daily" | "weekly" | "monthly" | "epoch:<n>" or a dict with "cadence" and "days"). Otherwise from what config
    already declares: a voter-epoch S13 read (config.S13_ONCHAIN epoch_days), an epoch series of config.EPOCH_PRIMARY
    (epoch_days), and the granularity every read declares (config.series_granularity, through
    build_workbook._effective_granularity where the build's rows are at hand). Nothing is guessed: a series nothing
    declares is daily, as config.series_granularity says."""
    table = getattr(config, "SERIES_CADENCE", None) or {}
    v = table.get((name, metric), table.get(metric)) if isinstance(table, dict) else None
    if v is not None:
        days = None
        if isinstance(v, dict):
            v, days = v.get("cadence"), v.get("days") or v.get("epoch_days")
        v = str(v or "").strip().lower()
        if v.startswith(EPOCH):
            n = days or (v.split(":", 1)[1] if ":" in v else None)
            return EPOCH, int(n or 7)
        if v in (MONTHLY, WEEKLY, DAILY):
            return v, {MONTHLY: None, WEEKLY: 7, DAILY: 1}[v]
    s13 = (getattr(config, "S13_ONCHAIN", {}) or {}).get(name) or {}
    if s13.get("epoch_days") and (metric in (s13.get("views") or {}).values()
                                  or metric in (s13.get("fees"), s13.get("incentives"), s13.get("issuer_incentives"))):
        return EPOCH, int(s13["epoch_days"])
    ep = (getattr(config, "EPOCH_PRIMARY", {}) or {}).get(name) or {}
    if ep.get("epoch_days") and any(metric == x.get("epoch") for x in (ep.get("series") or {}).values()):
        return EPOCH, int(ep["epoch_days"])
    try:
        import build_workbook as bw                        # noqa: PLC0415
        gran = bw._effective_granularity(name, metric, g)
    except Exception:  # noqa: BLE001 — the declared granularity alone
        gran = config.series_granularity(name, metric)
    return (gran, {MONTHLY: None, WEEKLY: 7}[gran]) if gran in (MONTHLY, WEEKLY) else (DAILY, 1)


def is_current(cadence: tuple, last, asof) -> bool:
    """A series is CURRENT when it holds the latest period its cadence allows by the as-of date: the period after the
    one it holds has not ended before the as-of day. Daily: the as-of day or the day before is held. Weekly or epoch
    (a row dated at its period's start, as config.period_end reads it): the period after the held one ends on or after
    the as-of day. Monthly: the last complete month before the as-of month, or a later one, is held."""
    import pandas as pd                                    # noqa: PLC0415
    kind, n = cadence
    last, asof = pd.Timestamp(last).normalize(), pd.Timestamp(asof).normalize()
    if kind == MONTHLY:
        return last.to_period("M") >= asof.to_period("M") - 1
    n = int(n or 1)
    end = last + pd.Timedelta(days=n - 1)                  # the held period's last day
    return end + pd.Timedelta(days=n) >= asof


def _updated(ctx, name: str) -> tuple:
    """(updated date, {series: last day}, {series: ((cadence, days), current)}, text or None, [series behind]).

    THE RULE: the row's Updated is the oldest last day held among the series that are BEHIND their own cadence. With
    none behind it is the as-of date, except where the oldest series behind the row's numbers is a current MONTHLY
    one: then it reads "<its month>, monthly" (Sky's 30 Nov reads "Nov, monthly"), and the date kept under the text is
    that series' last day held."""
    import pandas as pd                                    # noqa: PLC0415
    days, cad = {}, {}
    groups = getattr(ctx, "groups", None) or {}
    for m in _series_behind(ctx, name):
        v = ctx.A.data_field(f"{name}|{m}", "Latest date")
        try:
            d = pd.Timestamp(v) if v not in (None, "") else None
        except (ValueError, TypeError):
            d = None
        if d is not None and not pd.isna(d):
            days[m] = d.date()
            c = series_cadence(ctx.config, name, m, groups.get((name, m)))
            cad[m] = (c, is_current(c, d, ctx.asof) if ctx.asof is not None else True)
    if not days:
        return None, days, cad, None, []
    behind = sorted((m for m in days if not cad[m][1]), key=lambda m: days[m])
    if behind:
        return days[behind[0]], days, cad, None, behind
    oldest = min(days, key=lambda m: days[m])
    if cad[oldest][0][0] == MONTHLY:
        return days[oldest], days, cad, f"{pd.Timestamp(days[oldest]):%b}, monthly", []
    asof = pd.Timestamp(ctx.asof).date() if ctx.asof is not None else max(days.values())
    return asof, days, cad, None, []


def _blocked_cells(ctx, name: str) -> list:
    """Every cell on the project's reader rows written so far that reads 'blocked', with the day it clears where the
    cell or its reason says one."""
    import reader                                          # noqa: PLC0415
    shown = reader.category_header_labels(ctx.config)      # R45 B7: a category page's key column by the header it shows
    out = []
    for tab, sh in (ctx.sheets or {}).items():
        if tab.startswith("_"):
            continue
        ws = sh.ws
        for r in sh.value_rows:
            if ws.cell(r, 1).value != name:
                continue
            for i, col in enumerate(sh.cols, start=1):
                v = ws.cell(r, i).value
                if isinstance(v, str) and v.startswith("blocked"):
                    until = (_ISO.search(v) or [None])[0] if _ISO.search(v) else None
                    if until is None and ws.cell(r, i).comment is not None:
                        until = _until(ws.cell(r, i).comment.text)
                    out.append({"what": f"{shown.get((tab, col.header), col.header)} ({tab})", "until": until})
    return out


def data_label(ctx, project) -> dict:
    """The Data label of one project (the contract is in the module docstring). Extra keys: "numbers" (each headline
    number's state and reason), "series" ({series: last day held})."""
    name = _name(project)
    key = (id(ctx), name)
    if key not in _CACHE:
        if len(_CACHE) > 400:
            _CACHE.clear()
        numbers = [_judge(ctx.A.cell(sheet, head, name), label, ctx.asof, ctx.A, name)
                   for label, sheet, head in HEADLINES]
        arch, kv, ksrc, kwhy = (ctx.keys or {}).get(name, (0, None, None, ""))
        if ksrc is not None:
            k = _judge(ksrc, KEY_LABEL, ctx.asof, ctx.A, name)
        else:
            import reader                                  # noqa: PLC0415
            k = {"what": KEY_LABEL, "state": "skip", "why": "computed in the reader, no band", "until": None}
            if kv is None and reader.history_filling(kwhy, ctx.asof):
                k["why"] = "old history is still loading"
            elif kv is None:
                blocked = reader.code_of(kwhy) == "blocked"
                k.update(state="waiting" if blocked else "unsound", why="waiting on data" if blocked else "no number",
                         until=_until(kwhy) if blocked else None)
        numbers.append(k)
        counted = [n for n in numbers if n["state"] != "skip"]
        sound = sum(1 for n in counted if n["state"] in ("sound", "lumpy"))
        total = len(counted)
        if total == 0 or k["state"] == "waiting" or sound * 2 <= total:
            label = THIN
        elif sound >= total - 1:
            label = GOOD
        else:
            label = OK
        updated, series, cadence, updated_text, behind = _updated(ctx, name)
        _CACHE[key] = {"label": label, "sound": sound, "total": total,
                       "tags": [LUMPY_TAG] if any(n["state"] == "lumpy" for n in counted) else [],
                       "updated": updated, "updated_text": updated_text, "behind": behind, "cadence": cadence,
                       "numbers": numbers, "series": series,
                       "key_waiting": k["state"] == "waiting"}
    out = dict(_CACHE[key])
    waiting = [{"what": n["what"], "until": n["until"]} for n in out["numbers"] if n["state"] == "waiting"]
    seen = {w["what"] for w in waiting}
    waiting += [w for w in _blocked_cells(ctx, name) if w["what"] not in seen]
    out["waiting"] = waiting
    return out


def label_counts(ctx) -> dict:
    """{"Good": n, "OK": n, "Thin": n} over the frozen projects (every project where none is frozen)."""
    frozen = set(getattr(ctx.config, "FROZEN_PROJECTS", {}) or {})
    names = [p["name"] for p in ctx.projects if p["name"] in frozen] or [p["name"] for p in ctx.projects]
    out = {GOOD: 0, OK: 0, THIN: 0}
    for n in names:
        out[data_label(ctx, n)["label"]] += 1
    return out


def label_note(lab: dict) -> str:
    """The Data cell's hover note, in plain sentences."""
    import reader_words as W                               # noqa: PLC0415
    lead = f"{lab['label']}: {lab['sound']} of {lab['total']} headline numbers on this row are sound."
    if lab.get("key_waiting"):
        lead += " The category's key number is waiting on data, so the row reads Thin."
    why = lambda n: W.humanize(W.scrub(n["why"])).replace(". ", ", ").rstrip(".")[:90]        # noqa: E731
    bad = [f"{n['what']} ({why(n)})" for n in lab["numbers"] if n["state"] in ("unsound", "waiting")]
    lumpy = [n["what"] for n in lab["numbers"] if n["state"] == "lumpy"]
    cav = []
    if bad:
        cav.append("not sound: " + "; ".join(bad))
    if lumpy:
        cav.append("sound but lumpy, a few large payments carry the period: " + ", ".join(lumpy))
    return (lead + ("\n\nCaveat: " + "; ".join(cav) + "." if cav else "")
            + "\n\nWorking: computed here from the bands of the audit cells behind this row.")


def updated_note(lab: dict) -> str:
    """Each series behind the row: its last day held, its cadence, and whether it is behind that cadence."""
    import reader_words as W                               # noqa: PLC0415
    cad = lab.get("cadence") or {}

    def one(m, d):
        if m not in cad:
            return f"{W.plain_name(m)} {d}"
        (kind, n), current = cad[m]
        how = {EPOCH: f"{n}-day epochs"}.get(kind, kind)
        return f"{W.plain_name(m)} {d} ({how}, {'current' if current else 'BEHIND its cadence'})"
    return ", ".join(one(m, d) for m, d in sorted(lab["series"].items(), key=lambda x: x[1])) + "."


UPDATED_RULE = ("Each series behind this row's headline numbers is judged against its own cadence: a daily series is "
                "current when it holds the as-of day or the day before; a weekly or epoch series when it holds the "
                "latest finished week or epoch; a monthly series when it holds the last complete month. Updated is "
                "the oldest last day held among the series behind their cadence. With none behind it is the as-of "
                "date, or the month and 'monthly' where the oldest series is a current monthly one.")

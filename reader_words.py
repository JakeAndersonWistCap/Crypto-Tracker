"""reader_words.py - the reader's plain words (R45, Jake 2026-12-09, B1).

Presentation only. Nothing here reads or changes a number. Three things live here:

    1. THE CODE-LABEL MAP. A reader cell that holds a code instead of a number shows plain words. The map is exact:
       CODE_LABELS (one code, one label), CODE_PREFIX (a code that carries a date keeps the date) and UNRANKED_LABELS
       (the code "unranked" becomes its short reason, chosen by unranked_label from the row's own data).
    2. PLAIN NAMES. A raw config or series name never shows: PLAIN_NAMES gives each a label, and humanize() rewrites
       any other identifier-looking word (lower case with underscores) by one rule.
    3. HOVER NOTES. plain_note() cuts a reader note to two plain sentences, one caveat sentence and the line
       "Full working: audit file, <cell>". Round ids, dates of decisions and rule numbers are dropped from the reader.
       They stay in the audit file, which this module never touches.

The reader is built with its old codes and relabelled once, at the end, by reader_look.apply_look. Code that reads a
finished reader file and needs the old code back calls old_code().
"""
from __future__ import annotations

import re

# ---- 1. the code-label map -------------------------------------------------------------------------------------------
DASH = "—"                                   # "by design": a grey dash, the reason on hover
CODE_LABELS = {
    "by design": DASH,
    "blocked": "waiting on data",
    "not wired": "not built yet",
    "secondary": "also has this",
}
# a code that carries a date or a reason after a fixed opening: the opening is relabelled, the rest is kept as written
CODE_PREFIX = {
    "blocked until ": "waiting on data until ",
    "history filling - forms on ": "history still loading, ready ",
    "interim 6m on 6m: ": "6-month change, interim: ",
}
# codes that are already plain words and stay as they are
CODES_KEPT = ("n/a", "lumpy", "no new supply", "no emissions", "not yet split", "not verified", "parked",
              "not declared",                          # R45b 8b: an undeclared documented share
              "not published")                         # R45l: the project publishes no such figure
# "unranked" becomes one of these, by unranked_label (deterministic, from the programme status and the key cell)
UNRANKED_LABELS = ("buyback paused", "buyback not running", "fee switch off", "nothing reaches holders",
                   "key waiting on data", "key history still loading", "key not built yet", "no key by design",
                   "interim key only", "no key yet", "not ranked")


# a category's old archetype name, where a cell holds it as its whole text: the plain category name
NAME_LABELS = {
    "A1 Infrastructure": "Chains",
    "A2 Coordination": "Networks",
    "A3 Revenue to holders": "Pays holders",
    "A4 Permanent burn": "Burns tokens",
}
# a column header's plain words (the header row of a table, and the Glossary's list of headers)
HEADER_LABELS = {
    "Fees (S13), 90 days": "Fees, 90 days",
    "Revenue (S13), 90 days": "Revenue, 90 days",
    "Holder revenue (S13), 90 days": "Holder revenue, 90 days",
    "Holder share (S13)": "Holder share of revenue",
    "Primary archetype": "Main category",
    "Archetypes": "Categories",
    "Archetype key": "Category key",
    "Rank in archetype": "Rank in category",
    # R45b decision 6 (Jake 2026-12-10): no header over 35 characters. tests/fixtures/r45_rename_r45b_home.json
    "Free-float market cap ÷ holder revenue": "Free-float cap ÷ holder revenue",
    "Buying pressure on float, % a year (moved)": "Buying pressure, % a year (moved)",
    # R45d item 1 (Jake 2026-12-10): the category pages' emissions plus unlocks is not Compare's "Total dilution, % of
    # float" (outflows a to f). tests/fixtures/r45_rename_r45d.json
    "Total dilution, % of float a year": "Emissions and unlocks, % of float",
}
# R45 B7: the name over each closed column group of a category page (the band row), in plain words
BAND_LABELS = {
    "(a) Rank key": "Rank and key",
    "(b) Valuation": "Valuation",
    "(c) Trajectory": "Last four quarters",
    "(d) Drivers": "Drivers",
    "(e) More: capture": "More: value to holders",
    "(e) More: supply and dilution": "More: supply and dilution",
    "(e) More: business": "More: business",
    "(e) More: context": "More: context",
}


def unranked_label(status: str = "", key_text: str = "") -> str:
    """The short reason an unranked project is unranked. `status` is the programme's own label
    (config.archetype_status: 'paused …', 'off', 'not executing …', '… not reaching holders'); `key_text` is what the
    row's key cell reads (its old code, or a number). The first rule that matches wins."""
    s, k = str(status or "").strip().lower(), str(key_text or "").strip().lower()
    if s.startswith("paused") or s.startswith("halted"):
        return "buyback paused"
    if s.startswith("not executing"):
        return "buyback not running"
    if s == "off" or s.startswith("off "):
        return "fee switch off"
    if "not reaching holders" in s:
        return "nothing reaches holders"
    if k.startswith("blocked") or k.startswith("waiting on data"):
        return "key waiting on data"
    if k.startswith("history filling") or k.startswith("history still loading"):
        return "key history still loading"
    if k in ("not wired", "not built yet"):
        return "key not built yet"
    if k in ("by design", DASH):
        return "no key by design"
    if k.startswith("interim") or k.startswith("6-month change, interim"):
        return "interim key only"
    if k == "n/a":
        return "no key yet"
    return "not ranked"


def relabel(text, unranked: str | None = None):
    """The plain label of a code cell's text, or the text unchanged when it is not a code. `unranked` is the reason to
    show for the code 'unranked' (unranked_label); without it the code reads 'not ranked'."""
    if not isinstance(text, str):
        return text
    if text == "unranked":
        return unranked or "not ranked"
    if text in CODE_LABELS:
        return CODE_LABELS[text]
    if text in NAME_LABELS:
        return NAME_LABELS[text]
    for old, new in CODE_PREFIX.items():
        if text.startswith(old):
            return new + text[len(old):]
    return text


def old_code(text):
    """The inverse of relabel: the old code a plain label stands for, or the text unchanged."""
    if not isinstance(text, str):
        return text
    if text in UNRANKED_LABELS:
        return "unranked"
    for old, new in (*CODE_LABELS.items(), *NAME_LABELS.items()):
        if text == new:
            return old
    for old, new in CODE_PREFIX.items():
        if text.startswith(new):
            return old + text[len(new):]
    return text


def is_label(text) -> bool:
    """True where a cell's text is one of the plain labels (or a kept code)."""
    return isinstance(text, str) and text not in NAME_LABELS.values() and (
        text in CODES_KEPT or old_code(text) != text)


# ---- 2. plain names --------------------------------------------------------------------------------------------------
PLAIN_NAMES = {
    # where bought or burned tokens go, and supply states (Jake's list)
    "treasury_redeployable": "held by the treasury, can be spent again",
    "yield_payout": "paid out to stakers",
    "removed_from_float": "taken off the market",
    "removed_from_supply": "removed from supply",
    "locked_supply": "locked supply",
    "gross_issuance": "new tokens issued",
    "pool_release": "released from the pre-minted pool",
    "unlock_release": "released by unlocks",
    "holder_elected": "chosen by each holder",
    # series names a reader meets most often
    "gross_issuance_tokens": "new tokens issued",
    "gross_burn_tokens": "tokens burned",
    "gross_burn_tokens_bigquery": "tokens burned (chain read)",
    "total_burn_tokens": "all tokens burned",
    "pool_release_tokens": "tokens released from the pre-minted pool",
    "unlock_release_tokens": "tokens released by unlocks",
    "one_off_burn_tokens": "one-off burns",
    "buyback_burned_tokens": "bought-back tokens burned",
    "buyback_held_tokens": "bought-back tokens held",
    "buyback_distributed_tokens": "bought-back tokens paid out",
    "retired_buyback_tokens": "bought-back tokens retired",
    "actual_buyback_tokens": "tokens bought back",
    "float_buying_tokens": "tokens bought from the float",
    "emissions_tokens": "tokens emitted",
    "locked_tokens": "staked or locked tokens",
    "free_float_tokens": "free-float tokens",
    "circulating_supply_used": "circulating supply",
    "circulating_supply": "circulating supply",
    "circulating_change_tokens": "change in circulating supply",
    "total_supply": "total supply",
    "max_supply": "maximum supply",
    "price_usd": "price",
    "market_cap_usd": "market cap",
    "fdv_usd": "FDV",
    "fees_usd": "fees",
    "fees_total_usd": "fees, all streams",
    "revenue_usd": "revenue",
    "revenue_total_usd": "revenue, all streams",
    "customer_revenue_usd": "customer revenue",
    "holder_value_revenue_usd": "revenue reaching holders",
    "holder_value_fees_only_usd": "fees reaching holders",
    "holders_revenue_usd": "holder revenue",
    "revenue_to_holders_usd": "revenue sent to holders",
    "net_protocol_surplus_usd": "protocol surplus",
    "tvl_usd": "chain TVL",
    "protocol_tvl_usd": "protocol TVL",
    "stablecoin_supply_usd": "stablecoins on chain",
    "settlement_volume_365d_usd": "settlement volume, 365 days",
    "tx_count": "transactions",
    "supply_units": "supply units",
    "tbill_3m_yield": "3-month T-bill yield",
    "burn_split": "share of fees burned",
    "fee_split": "fee split",
    "fee_base_metric": "the fee series it reads",
    "sky_ssr": "Sky Savings Rate",
    "token_metrics_audit": "audit file",
    # trajectory rows
    "a1_fees_issuance": "fees ÷ issuance",
    "a1_net_issuance": "net issuance after burn",
    "a1_throughput_volume": "trading throughput",
    "a1_nrr_throughput_headroom": "NRR headroom on throughput",
    "a2_rev_per_token": "revenue per token emitted",
    "a2_rev_vs_emissions_value": "revenue ÷ emissions value",
    "a2_free_float": "free float",
    "a3_revenue_vs_new_supply": "revenue to holders ÷ new supply",
    "a3_retire_vs_dilution": "retired ÷ (emissions + unlocks)",
    "a3_fdv_retirement": "FDV ÷ retirement",
    "a3_implied_buyback_pct": "implied buyback share",
    "a3_actual_buyback_pct": "actual buyback share",
    "a3_net_absorption": "net absorption",
    "a3_buyback_locked": "buyback locked",
    "a4_crossover": "burn ÷ issuance",
    "a4_net_change": "issuance − burn",
    "a4_net_change_pct": "issuance − burn, % a year",
}
_IDENT = re.compile(r"(?<![\w/.\-])[a-z][a-z0-9]*(?:_[a-z0-9]+)+(?![\w])")
_FILE_EXT = re.compile(r"\.(?:xlsx|csv|json|db|md|txt|py)\b")
_RUN = re.compile(r"\btoken_metrics\.py run\b")
_SCRIPT = re.compile(r"(?:\bfetch/)?\b([a-z][a-z0-9]*(?:_[a-z0-9]+)+)\.py\b")
_DOTTED = re.compile(r"(?<=[.:\-])[a-z][a-z0-9]*(?:_[a-z0-9]+)+(?![\w.])")
_UNIT_TAIL = (("_usd", " ($)"), ("_tokens", " (tokens)"), ("_pct", " (%)"))
_OUTFLOW = re.compile(r"^outflow_([a-f])_(usd|tokens)(_lagm)?$")
_OUTFLOW_WHAT = {"a": "security emissions", "b": "supply-side incentives", "c": "demand-side incentives",
                 "d": "grants", "e": "unlocks", "f": "other releases"}


def plain_name(ident: str) -> str:
    """One identifier in plain words: its PLAIN_NAMES label, else underscores to spaces with the unit said in brackets."""
    if ident in PLAIN_NAMES:
        return PLAIN_NAMES[ident]
    m = _OUTFLOW.match(ident)
    if m:
        return f"{_OUTFLOW_WHAT[m.group(1)]} ({'$' if m.group(2) == 'usd' else 'tokens'})"
    tail = ""
    base = ident
    for suf, lab in _UNIT_TAIL:
        if base.endswith(suf):
            base, tail = base[: -len(suf)], lab
            break
    return base.replace("_", " ") + tail


def humanize(text):
    """Every identifier-looking word (lower case, joined by underscores) in `text` in plain words. File names and paths
    (a word followed by a dot and an extension, or part of a URL) are left alone."""
    if not isinstance(text, str) or "_" not in text:
        return text

    text = _RUN.sub("daily run", text)
    text = _SCRIPT.sub(lambda m: "the " + m.group(1).replace("_", " ") + " script", text)

    def sub(m):
        end = m.end()
        if _FILE_EXT.match(text, end):                     # a file name: token_metrics.xlsx
            return m.group(0)
        return plain_name(m.group(0))
    text = _IDENT.sub(sub, text)
    return _DOTTED.sub(lambda m: m.group(0).replace("_", " "), text)          # a source's own field: blocks.total_supply


def has_identifier(text) -> bool:
    return isinstance(text, str) and "_" in text and humanize(text) != text


# ---- 3. hover notes --------------------------------------------------------------------------------------------------
_ID = (r"(?:PR?\d+[A-Za-z]?(?:\.[A-Za-z]*\d+[a-z]?)+|PR\d+[A-Z]?|R\d+[a-z]?(?:\.[A-Z]?\d*[a-z]?)?(?: lane [A-Z0-9]+)?|"
       r"P\d[a-z]?-[A-Z]?\d+(?:\.\d+)?[A-Za-z]?(?:\.[A-Z]\d+)?|G\d{1,2}(?: [A-Z]?\d+[a-z]?)?|D\d-\d+[a-z]?)")
_PAREN_TAG = re.compile(r"\s*\((?:[^()]*?(?:\bJake\b|\blead \d{4}|\bRound [A-Z]?\d|\bdecision \d|\bconfig\b|\bitem \d|"
                        rf"\b{_ID}\b)[^()]*)\)")
_BARE_ID = re.compile(rf"(?<![\w.])(?:{_ID})(?![\w-])[:,]?\s*")
_JAKE = re.compile(r"\s*[,;—-]?\s*\bJake(?:'s)?(?: decision| item \d+)?,? ?(?:\d{4}-\d{2}-\d{2})?")
_CONFIG = re.compile(r"\bconfig\.([A-Za-z_]+)(?:\[[^\]]*\])?")
_RULE_NO = re.compile(r"\s*\b(?:rule|decision|item|condition) \d+[a-z]?\b", re.I)
_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\[\"'£$−-])")
_CAVEAT_MARK = ("AMBER —", "RED —", "STALE —", "FLAGGED —", "MODELLED", "ONE-OFF", "CONCENTRATED", "LUMPY", "NOT VERIFIED",
                "STITCHED SERIES", "PARTLY MODELLED", "DECLARED HANDOVER", "INTERIM", "Paused", "Halted", "Ended")
MAX_SENTENCE = 260
FULL_WORKING = "Full working: "


def scrub(text: str) -> str:
    """Round ids, 'Jake <date>', rule numbers and config names out of a note; Q0 in plain words."""
    s = str(text or "")
    for _ in range(3):
        s2 = _PAREN_TAG.sub("", s)
        if s2 == s:
            break
        s = s2
    s = _CONFIG.sub(lambda m: m.group(1).lower(), s)
    s = _JAKE.sub("", s)
    s = _BARE_ID.sub("", s)
    s = _RULE_NO.sub("", s)
    s = re.sub(r"\bQ0\b", "last 90 days", s)
    s = re.sub(r"\bQ-1\b", "the 90 days before", s)
    s = re.sub(r"\(\s*[;,]?\s*\)", "", s)
    s = re.sub(r"[ \t]{2,}", " ", s)
    s = re.sub(r" +([.,;:])", r"\1", s)
    s = re.sub(r"([:;,])\1+", r"\1", s)
    return s.strip()


def _sentences(para: str, n: int) -> list:
    para = re.sub(r"\s*\n\s*", " ", para.strip())
    out = []
    for s in _SENT.split(para):
        s = s.strip()
        if not s:
            continue
        if len(s) > MAX_SENTENCE:
            s = s[:MAX_SENTENCE - 1].rsplit(" ", 1)[0].rstrip(",;:— ") + "…"
        elif s[-1] not in ".!?…":
            s += "."
        out.append(s)
        if len(out) == n:
            break
    return out


DATA_ROW: dict = {}        # this build's audit Data rows: {"fn": key -> row}; set by reader.build_reader
_DATA_KEY = re.compile(r"\bData(?: tab)?,?(?: rows?)? ((?:[A-Z][\w.' -]*?)\|[a-z0-9_]+)"
                       r"((?: and (?:[A-Z][\w.' -]*?)\|[a-z0-9_]+)*)")
_ONE_KEY = re.compile(r"((?:[A-Z][\w.' -]*?)\|[a-z0-9_]+)")


def _data_cell(m) -> str:
    """'Data Sky|revenue_usd' as the audit cell it is: 'Data!A123' (the series' own row), never the raw series name."""
    fn = DATA_ROW.get("fn")
    cells = []
    for key in _ONE_KEY.findall(m.group(0)[4:]):
        row = fn(key.strip()) if fn is not None else None
        cells.append(f"Data!A{row}" if row else "the Data tab")
    return " and ".join(dict.fromkeys(cells))


def _working(paras: list) -> tuple[str, list]:
    """(the 'Full working' line, the paragraphs left). The reference is the note's own 'Working:' or 'Source:' line."""
    rest, ref = [], ""
    for p in paras:
        m = re.match(r"(?:Working|Source|Full working):\s*(.*)", p, re.S)
        if m and not ref:
            ref = re.sub(r"\s*\n\s*", " ", m.group(1)).strip().rstrip(".")
        elif m:
            continue
        else:
            # a paragraph that ends with its own "Working: …" sentence
            m2 = re.search(r"\bWorking:\s*(.*)$", p, re.S)
            if m2 and not ref:
                ref = re.sub(r"\s*\n\s*", " ", m2.group(1)).strip().rstrip(".")
                p = p[:m2.start()].strip()
            if p:
                rest.append(p)
    if not ref:
        return "", rest
    ref = re.sub(r"^audit file,\s*", "", ref)
    ref = _DATA_KEY.sub(_data_cell, ref)
    if ref.lower().startswith(("computed", "its rank")):
        return f"{FULL_WORKING}{ref}.", rest
    return f"{FULL_WORKING}audit file, {ref}.", rest


def plain_note(text: str) -> str:
    """A reader hover note in the house form: two plain sentences at most (what the number is, where it comes from),
    then any caveat in one sentence, then 'Full working: audit file, <cell>'. A note already in that form is returned
    unchanged (the pass is idempotent)."""
    raw = str(text or "").strip()
    if not raw:
        return raw
    paras = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
    working, paras = _working(paras)
    caveat, body = "", []
    for i, p in enumerate(paras):
        mark = p.startswith(_CAVEAT_MARK) or p.startswith("Caveat:")
        if mark and not caveat:
            c = re.sub(r"^Caveat:\s*", "", p)
            c = re.sub(r"^AMBER — a real number, qualified:\s*", "", c)
            if not c and i + 1 < len(paras):               # the marker alone: the reason is the next paragraph
                c = paras[i + 1]
                paras[i + 1] = ""
            caveat = c
        elif p and not mark:
            body.append(p)
    lead = []
    for p in body:
        for s in _sentences(humanize(scrub(p)), 2 - len(lead)):
            lead.append(s)
        if len(lead) >= 2:
            break
    out = [" ".join(lead)] if lead else []
    if caveat:
        cs = _sentences(humanize(scrub(caveat.split(" | ")[0])), 1)
        if cs:
            out.append("Caveat: " + cs[0])
    if working:
        out.append(humanize(working))
    return "\n\n".join(x for x in out if x)


# reader tab words inside notes and text (the old tab names never show)
TAB_WORDS = (("Summary!B2", "Compare!B2"), ("Summary!D2", "Compare!D2"), ("the Summary tab", "the Compare tab"),
             ("Comparison", "Compare"), ("Definitions", "Glossary"), ("Summary", "Compare"),
             ("the About tab", "Start here"), ("A1 Infrastructure", "Chains (A1)"),
             ("A2 Coordination", "Networks (A2)"), ("A3 Revenue Buyback", "Pays holders (A3)"),
             ("A4 Permanent Burn", "Burns tokens (A4)"), ("primary archetype", "main category"),
             ("Primary archetype", "Main category"), ("archetype tab", "category page"),
             ("archetype", "category"), ("Archetype", "Category"))
_KEEP_WORDS = ("the old Summary",)                # a phrase that names the old tab on purpose


def tab_words(text):
    if not isinstance(text, str):
        return text
    for i, keep in enumerate(_KEEP_WORDS):
        text = text.replace(keep, f"\x00{i}\x00")
    for old, new in TAB_WORDS:
        if old in text:
            text = text.replace(old, new)
    for i, keep in enumerate(_KEEP_WORDS):
        text = text.replace(f"\x00{i}\x00", keep)
    return text


# ---- 4. words the front pages share (R45 merge: moved here from reader_home and reader_project) ----------------------
# a code inside a sentence (a hover note, the Project page's "Waiting on" list): a dash cannot stand in a sentence
SENTENCE_WORDS = {"by design": "does not apply to this project", "n/a": "no number", "not yet split": "not built yet",
                  "unranked": "not ranked"}
# where bought tokens go (the audit's Buyback destination cell)
DESTINATION_LABELS = {"burn": "burned", "hold": "held by the project", "distribute": "paid out to stakers or lockers",
                      "split": "split: part burned, part held or paid out"}
# a column heading in plain words where it stands alone in a list. Each pair is (pattern, replacement), in order.
HEADING_WORDS = (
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


def in_words(code) -> str:
    """A code as it reads inside a sentence: its plain label, or words where the label is a dash."""
    t = str(code or "").strip()
    if t in SENTENCE_WORDS:
        return SENTENCE_WORDS[t]
    return relabel(t) or "no number"


def heading_words(header: str) -> str:
    """A column heading in plain words, for a list that names it (the Project page's "Waiting on")."""
    out = str(header)
    for pat, new in HEADING_WORDS:
        out = re.sub(pat, new, out)
    out = HEADER_LABELS.get(out, out)
    return out[:1].upper() + out[1:]


# ---- 5. R45b (Jake 2026-12-10): a buyback or burn status as one short status ------------------------------------------
# The category pages and the Project page show "Buyback status" and "Burn status" as one short status. On a table the
# full sentence opens the cell's hover note after STATUS_LEAD, so the read-only checks and project_freeze still read it
# whole (reader_handover.full_label). The short status is derived by rule from the full sentence, in the order below. A
# paused sentence that names no date takes the date of the project's declared status where that says "paused since
# <date>" (config.archetype_status: the status line the Project page already shows).
STATUS_HEADERS = {"Buyback status": 3, "Burn status": 4}  # the header and the category whose declared status it reads
STATUS_SHORTS = ("active", "off", "none", "unconfirmed", "paused")
STATUS_LEAD = "In full: "
_SINCE = re.compile(r"\b(?:halted|paused) since (\d{4}-\d{2}-\d{2})")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def status_short(text, declared: str = "") -> str | None:
    """The short status of a full buyback or burn status sentence, or None where no rule covers it (the sentence then
    shows as it is). `declared`: the project's declared programme status (config.archetype_status)."""
    t = str(text or "").strip()
    low = t.lower()
    if not t or t == DASH:
        return None
    if low.startswith("n/a"):
        return "none"                                      # no programme declared
    m = _SINCE.search(low)
    if m:                                                  # halted or paused since a stated day
        y, mo, d = m.group(1).split("-")
        return f"paused since {int(d)} {_MONTHS[int(mo) - 1]} {y}"
    if "(declared paused)" in low:
        d = str(declared or "")
        return d if d.startswith("paused since ") else "paused"
    if re.search(r"\bdeclared: 0% of revenue to buyback", low):
        return "off"                                       # a declared share of 0% to the buyback: the switch is off
    if re.search(r"\bdeclared: 0%", low):
        return "none"                                      # a declared 0% burned: no burn programme
    if low.startswith("active") or re.search(r"\b(?:buyback|burn) active\b", low):
        return "active"
    if low.startswith("unconfirmed") or (low.startswith("none measured") and "(declared active)" in low):
        return "unconfirmed"                               # declared, not seen in the data
    if low.startswith("none"):
        return "none"
    return None


def is_status_short(shown) -> bool:
    s = str(shown or "")
    return s in STATUS_SHORTS or s.startswith("paused since ")


# ---- 6. R45d (Jake 2026-12-10): why a cell is under review, in plain words -------------------------------------------
# The reason codes of the audit's Review Queue (build_workbook.write_review_queue, column "Reason") as plain words. The
# hover of a flagged cell opens "under review: <why>" (reader_look._review_notes).
REVIEW_REASON_WORDS = {
    "change_threshold": "it moved more than its change limit in one step",
    "level_break": "its level broke away from its recent median",
    "anchor_unconfirmed": "a scraped figure no second source has confirmed yet",
    "onchain_vs_coingecko": "our on-chain figure and CoinGecko's disagree",
    "supply_partial": "the read covers only part of the supply",
    "out_of_bounds": "the value fell outside its sanity bounds and was rejected",
    "tier_collision": "two sources of different tiers disagreed",
    "address_unverified": "a contract address not yet checked against the project's own docs",
    "flat_supply": "the supply figure has not moved",
    "cg_vs_llama": "CoinGecko's price that day is more than 10% from DefiLlama's",
}


def _review_num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _review_fig(v: float) -> str:
    a = abs(v)
    if a >= 1e9:
        return f"{v / 1e9:,.2f}bn"
    if a >= 1e6:
        return f"{v / 1e6:,.1f}m"
    return f"{v:,.0f}" if a >= 1000 else f"{v:.4g}"


def review_why(rows: list) -> str:
    """'<series>: <reason in plain words> (<the two values and their dates>)' for each open Review Queue row, joined by
    '; '. With no row found: where the reason is kept."""
    parts = []
    for r in rows:
        series = plain_name(str(r.get("Metric"))) if r.get("Metric") else "this series"
        code = str(r.get("Reason") or "")
        words = REVIEW_REASON_WORDS.get(code) or code.replace("_", " ") or "flagged"
        v, pv = _review_num(r.get("Value")), _review_num(r.get("Prior value"))
        d, pd_ = (str(r.get(k) or "") for k in ("Date", "Prior date"))
        d, pd_ = ("" if x.lower() in ("nan", "none", "nat") else x for x in (d, pd_))
        if v is not None and pv is not None and v != pv and code == "onchain_vs_coingecko":
            words += f" (ours {_review_fig(v)}, CoinGecko's {_review_fig(pv)}" + (f", on {d})" if d else ")")
        elif v is not None and pv is not None and v != pv and code != "anchor_unconfirmed":
            words += (f" ({_review_fig(v)}" + (f" on {d}" if d else "") + f" against {_review_fig(pv)}"
                      + (f" on {pd_})" if pd_ else ")"))
        part = f"{series}: {words}"
        if part not in parts:
            parts.append(part)
    if not parts:
        return "flagged to the Review Queue; the reason is on the audit file's Review Queue tab"
    return "; ".join(parts)


# ---- 7. R45d (Jake 2026-12-10): "Small numbers: a percentage under 1% shows two decimals" -------------------------
def pct(v, signed: bool = False) -> str:
    """reader_theme.pct with Jake's small-number rule: a percentage under 1% either way, and not 0, shows two
    decimals (0.03%, not 0.0%). '' for None. The cells follow the same rule through a conditional number format
    (reader_look._small_percent)."""
    if v is None:
        return ""
    x = float(v) * 100
    places = 2 if 0 < abs(x) < 1 else 1
    return f"{x:+.{places}f}%" if signed else f"{x:.{places}f}%"


# ---- 8. R45d (Jake 2026-12-10): "Ethereum's project notes: rewrite the three notes in plain English." -------------
# The Definition column of the Project notes tab, by (project, the column's header). Where a column is listed here the
# tab shows these words, then the tab it was moved from. Every other column keeps the first sentence of its build
# definition (reader._short_definition). The hover on the column's name keeps the full build definition.
NOTE_DEFINITIONS = {
    ("Ethereum", "Consensus part of yield"):
        "Consensus part of yield: the part of a staker's yield that the protocol pays as new ETH for validating. It is "
        "paid on the beacon chain.",
    ("Ethereum", "Execution part of yield"):
        "Execution part of yield: the part of a staker's yield that users pay, as priority fees and MEV, to the "
        "validator that proposes their block.",
    ("Ethereum", "Issuance ÷ protocol maximum"):
        "Issuance ÷ protocol maximum: how close staking rewards are to the most the protocol allows. Below 1 means "
        "some validators missed duties.",
}

"""reader_handover.py - THE R45 PRESENTATION HANDOVER (Jake 2026-12-09), applied when an old reader is compared with a
new one. It is declared once, in config.R45_PRESENTATION_HANDOVER, and its maps are the fixture files
tests/fixtures/r45_rename_*.json (one per lane; a missing file is fine). Each file has this shape:

    {"tabs":    {"<old tab>": "<new tab>"},
     "headers": {"<old tab>|<old header>": "<new tab>|<new header>"},
     "codes":   {"<old code text>": "<new text>"},
     "added":   ["<new tab>|<new header>"],                 optional: columns that are new on a frozen tab
     "waits":   {"<old tab>": "<lane that owns its destination>"}}        optional

WHAT THE HANDOVER SAYS. A reader cell keeps its value. Only where it is read, and the words of a code, change:
    - an old reader key `reader|<old tab>|<old header>` is looked up under its new key (the "headers" entry where one
      exists, else the "tabs" entry with the header unchanged);
    - an old code text equals its new label after the code-label map.
Audit keys are never touched: the handover maps nothing that starts with `audit|`.

VALUE EQUALITY IS EXACT, NEVER FUZZY. judge() passes a value only when one of these holds, and says which:
    equal      the new value is the old value;
    code       the old value is a key of "codes" and the new value is exactly its mapped label;
    dated      the old value starts with a key of "codes" that ends in "*" and the new value is the mapped label with
               the same tail (the date or the figure after the opening words is kept as written);
    unranked   the old value is "unranked" and the new value is exactly the reason reader_words.unranked_label gives
               for the row's own programme status (config.archetype_status) and what its key cell read;
    names      the old value holds a raw series or config name and the new value is exactly
               reader_words.humanize(old value) (the declared plain names, one rule for the rest).
Everything else is a difference, and is listed.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIXTURE_DIR = ROOT / "tests" / "fixtures"
FIXTURE_GLOB = "r45_rename_*.json"
_EMPTY = {"tabs": {}, "headers": {}, "codes": {}, "added": [], "waits": {}, "files": []}
_LOADED: dict = {}


def load(directory: Path | None = None, refresh: bool = False) -> dict:
    """Every r45_rename_*.json merged, files in name order. A later file may not contradict an earlier one."""
    d = Path(directory or FIXTURE_DIR)
    if not refresh and str(d) in _LOADED:
        return _LOADED[str(d)]
    out = {"tabs": {}, "headers": {}, "codes": {}, "added": [], "waits": {}, "files": []}
    for f in sorted(d.glob(FIXTURE_GLOB)):
        part = json.loads(f.read_text(encoding="utf-8"))
        out["files"].append(f.name)
        for k in ("tabs", "headers", "codes", "waits"):
            for a, b in (part.get(k) or {}).items():
                if a in out[k] and out[k][a] != b:
                    raise ValueError(f"{f.name}: {k} entry {a!r} -> {b!r} contradicts {out[k][a]!r}")
                out[k][a] = b
        out["added"] += [x for x in (part.get("added") or []) if x not in out["added"]]
    _LOADED[str(d)] = out
    return out


def _split(key: str):
    """('reader', tab, header, ' [n]' or '') of a frozen reader key; None for any other key."""
    if not key.startswith("reader|"):
        return None
    _, tab, header = key.split("|", 2)
    suffix = ""
    if header.endswith("]") and " [" in header:
        head, _, tail = header.rpartition(" [")
        if tail[:-1].isdigit():
            header, suffix = head, " [" + tail
    return tab, header, suffix


def new_tab(tab: str, h: dict | None = None) -> str:
    return (h or load())["tabs"].get(tab, tab)


def new_place(tab: str, header: str, h: dict | None = None) -> tuple:
    """(new tab, new header) of an old (tab, header)."""
    h = h or load()
    hit = h["headers"].get(f"{tab}|{header}")
    if hit:
        t, _, hd = hit.partition("|")
        return t, hd
    return new_tab(tab, h), header


def new_key(key: str, h: dict | None = None) -> str:
    """An old frozen key as the new reader names it. Audit keys are returned unchanged."""
    parts = _split(key)
    if parts is None:
        return key
    tab, header, suffix = parts
    h = h or load()
    # a header that repeated on its tab was frozen under its column number ("Quarter change [45]"). Where the handover
    # names it with that number, it has its own new header (lane B7 gave each such column its own name).
    hit = h["headers"].get(f"{tab}|{header}{suffix}") if suffix else None
    if hit:
        return "reader|" + hit
    t, hd = new_place(tab, header, h)
    moved = (t, hd) != (new_tab(tab, h), header)
    return f"reader|{t}|{hd}" + ("" if moved else suffix)


def old_key(key: str, h: dict | None = None) -> str:
    """A new reader key as the old reader named it (the inverse of new_key). A declaration made before the handover
    names its cell this way. Audit keys, and keys the handover does not rename, are returned unchanged."""
    parts = _split(key)
    if parts is None:
        return key
    h = h or load()
    tab, header, suffix = parts
    back = {v: k for k, v in h["headers"].items()}
    hit = back.get(f"{tab}|{header}")
    if hit:
        return "reader|" + hit
    old_tab = {v: k for k, v in h["tabs"].items()}.get(tab, tab)
    return f"reader|{old_tab}|{header}{suffix}"


def resolve(tab: str, header: str, have=None, h: dict | None = None) -> tuple:
    """Where a column asked for by an old or a new name is on the new reader: (tab, header). `have(tab, header)` says
    whether the workbook holds that column; the name asked for wins where it exists."""
    h = h or load()
    if have is not None and have(tab, header):
        return tab, header
    old_of = {v: k for k, v in h["tabs"].items()}
    for t in dict.fromkeys((tab, old_of.get(tab, tab))):
        hit = h["headers"].get(f"{t}|{header}")
        if hit:
            nt, _, nh = hit.partition("|")
            return _as_built(nt, nh, header, have)
    return _as_built(new_tab(tab, h), header, header, have)


def _as_built(tab: str, header: str, asked: str, have) -> tuple:
    """R45d (Jake 2026-12-10, the C4 break): the handover names a column by its FINAL words, which the look writes last
    (reader_look._words, reader_words.HEADER_LABELS). A reader still being built, as the Highlights cards read it, holds
    the words as built. Where the final header is not on the tab, the same column under its built words is used: the
    header the look turns into it, or the header asked for. Without `have`, or where none is on the tab, the final
    (tab, header) is returned, so a miss still names the column as the handover does."""
    if have is None or have(tab, header):
        return tab, header
    import reader_words as W                               # noqa: PLC0415
    built = [old for old, new in W.HEADER_LABELS.items() if new == header]
    for hd in dict.fromkeys([*built, asked]):
        if have(tab, hd):
            return tab, hd
    return tab, header


def judge(old, new, *, unranked: str | None = None, h: dict | None = None) -> str:
    """'equal' | 'code' | 'dated' | 'unranked' | 'names' | '' (a difference). `unranked` is the reason the rule gives
    for this row (None where the caller cannot say: an 'unranked' cell then never passes)."""
    import reader_words as W                               # noqa: PLC0415
    h = h or load()
    if old == new:
        return "equal"
    if not isinstance(old, str) or not isinstance(new, str):
        return ""
    if old == "unranked":
        return "unranked" if unranked is not None and new == unranked and new in W.UNRANKED_LABELS else ""
    codes = h["codes"]
    if old in codes:
        return "code" if new == codes[old] else ""
    for a, b in codes.items():
        if a.endswith("*") and b.endswith("*") and old.startswith(a[:-1]):
            return "dated" if new == b[:-1] + old[len(a) - 1:] else ""
    if W.has_identifier(old) and new == W.humanize(old):
        return "names"
    return ""


# the key cell beside each rank column (old names): what the 'unranked' rule reads
RANK_KEY = {
    "Summary|Rank in archetype": "Summary|Archetype key",
    "A1 Infrastructure|Rank in A1": "A1 Infrastructure|Settlement per token, 1-yr change",
    "A2 Coordination|Rank in A2": "A2 Coordination|Network economics: rev ÷ emissions",
    "A3 Revenue Buyback|Rank in A3": "A3 Revenue Buyback|Revenue to holders ÷ new supply (x)",
    "A4 Permanent Burn|Rank in A4": "A4 Permanent Burn|Burn ÷ issuance (x)",
}
_TAB_ARCH = {"A1 Infrastructure": 1, "A2 Coordination": 2, "A3 Revenue Buyback": 3, "A4 Permanent Burn": 4}


def unranked_expected(project: str, old_tab: str, old_header: str, key_text) -> str | None:
    """The label the rule gives an 'unranked' cell of this project in this (old) rank column, or None where the column
    is not a rank column the rule covers."""
    import config                                          # noqa: PLC0415
    import reader_words as W                               # noqa: PLC0415
    if f"{old_tab}|{old_header}" not in RANK_KEY:
        return None
    arch = _TAB_ARCH.get(old_tab)
    if arch is None:
        tags = (config.PROJECT_BY_NAME.get(project) or {}).get("archetypes") or []
        arch = int(tags[0]) if tags else 0
    return W.unranked_label(config.archetype_status(project, arch), key_text if isinstance(key_text, str) else "")


def compare(base: dict, now: dict, project: str, h: dict | None = None) -> dict:
    """One frozen project's baseline against its cells now, through the handover. Returns
    {"pairs": [(old key, new key, old value, new value, how)], "renamed": n, "by": {how: n},
     "differs": [(old key, new key, old, new)], "added": [new key], "undeclared_new": [new key]}.
    Audit keys pass through untouched (how = 'equal' or a difference); the caller's own move rules apply to them."""
    h = h or load()
    out = {"pairs": [], "renamed": 0, "by": {}, "differs": [], "added": [], "undeclared_new": []}
    seen = set()
    for k in sorted(base):
        nk = new_key(k, h)
        seen.add(nk)
        old, new = base[k], now.get(nk, "<absent>")
        unr = None
        parts = _split(k)
        if parts is not None and old == "unranked":
            keyref = RANK_KEY.get(f"{parts[0]}|{parts[1]}")
            unr = unranked_expected(project, parts[0], parts[1], base.get(f"reader|{keyref}") if keyref else None)
        how = judge(old, new, unranked=unr, h=h) if parts is not None else ("equal" if old == new else "")
        if nk != k:
            out["renamed"] += 1
        out["by"][how or "differs"] = out["by"].get(how or "differs", 0) + 1
        out["pairs"].append((k, nk, old, new, how))
        if not how:
            out["differs"].append((k, nk, old, new))
    added = set(h["added"])
    for nk in sorted(set(now) - seen):
        parts = _split(nk)
        if parts is not None and f"{parts[0]}|{parts[1]}" in added:
            out["added"].append(nk)
        else:
            out["undeclared_new"].append(nk)
    return out


AS_BUILT = "_asbuilt"
NO_NOTE = "<no note>"                                      # the cell had no note as built (reader_look writes it)


def as_built(wb) -> int:
    """Put a loaded reader workbook's table cells back as the reader wrote them, IN MEMORY ONLY: the old code text and
    the full note of every cell the look reworded (the hidden sheet `_asbuilt`, written by reader_look). The read-only
    checks call this once after they load the reader, so they judge the codes and the reasons they judged before the
    plain words. Tab names and the places of moved columns are not changed: a check finds those through resolve().
    Returns the number of cells put back (0 for a reader built before R45, which has no such sheet)."""
    from openpyxl.comments import Comment                  # noqa: PLC0415
    if AS_BUILT not in wb.sheetnames:
        return 0
    n = 0
    for tab, coord, code, note in wb[AS_BUILT].iter_rows(min_row=2, max_col=4, values_only=True):
        if tab not in wb.sheetnames or not coord:
            continue
        cell = wb[tab][coord]
        if code is not None:
            cell.value = code
        if note == NO_NOTE:
            cell.comment = None
        elif note is not None:
            cell.comment = Comment(str(note), "token-metrics")
        n += 1
    return n


# the two labels that carry a date, and how the full label goes on (reader_words.CODE_PREFIX)
SHORT_LABELS = {"waiting on data": "waiting on data until ", "history still loading": "history still loading, ready "}


def full_label(shown, cell):
    """The full label of a cell that shows a dated label short. Where a column is too narrow for 'waiting on data
    until 2027-01-31' the cell shows 'waiting on data' and its hover note opens with the full label as a sentence
    (reader_look._short_label). Returns that full label, or `shown` unchanged for any other cell."""
    import reader_words as W                               # noqa: PLC0415
    if cell.comment is not None and W.is_status_short(shown):
        # R45b: a Buyback status or Burn status shown as one short status; the sentence follows STATUS_LEAD
        first = cell.comment.text.split("\n", 1)[0]
        if first.startswith(W.STATUS_LEAD) and first.endswith("."):
            return first[len(W.STATUS_LEAD):-1]
        return shown
    if shown not in SHORT_LABELS or cell.comment is None:
        return shown
    first = cell.comment.text.split("\n", 1)[0].strip()
    if not first.endswith("."):
        return shown
    full = first[:1].lower() + first[1:-1]
    return full if full.startswith(SHORT_LABELS[shown]) and len(full) > len(SHORT_LABELS[shown]) else shown


def find_tab(wb, old_or_new: str) -> str:
    """The name a tab has in this workbook, asked for by its old or its new name."""
    if old_or_new in wb.sheetnames:
        return old_or_new
    h = load()
    if h["tabs"].get(old_or_new) in wb.sheetnames:
        return h["tabs"][old_or_new]
    back = {v: k for k, v in h["tabs"].items()}
    return back.get(old_or_new, old_or_new)

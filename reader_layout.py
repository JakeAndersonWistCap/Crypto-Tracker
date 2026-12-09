"""reader_layout.py - THE READER'S LAYOUT: the Highlights first tab and the look (P2g-3/4; one workbook, P4-Q8).

Every reader build (token_metrics.xlsx) gets, just before it is saved, the Highlights tab added first
(highlights.add_highlights) and the look applied (reader_look.apply_look): one reader file, no second build, no
edition copy. The audit file is written before the reader and is not touched here.

THE CARD FLOOR (P4-Q8): when fewer than MIN_CARDS cards render, the reader is still written; its Highlights tab holds no
cards, only the statement that the floor was not met, how many rendered and each card's unmet condition
(highlights.floor_lines); the run's report says so.

Imported, not an entry point (token_metrics.py is). The hook: reader.build_reader (calls apply_layout just before the
workbook is saved); token_metrics.py prints report_lines at the end of the run.
"""
from __future__ import annotations

MIN_CARDS = 5                       # the production floor; tests on the fixture build lower it (it holds other numbers)
LAST: dict = {}                     # the last reader build: {"cards", "rendered", "omitted", "floor_met", "lines", "look"}


# R45 (Jake 2026-12-09): the front pages. Each sibling lane adds its page here with one line (reader_home.add_home,
# reader_boards.add_leaderboards, reader_project.add_project): (module, function). A module that is not on the branch
# yet is skipped, so the reader builds with or without it. The old Highlights and Leaderboard tabs are no longer built:
# Home and Leaderboards replace them (highlights.py and leaderboard.py stay, their cards are quoted by Home).
PAGE_HOOKS: list = [("reader_home", "add_front"), ("reader_project", "add_project")]


def apply_layout(wb, ctx) -> dict:
    """Add the front pages to the reader workbook `wb` (just before it is saved), then apply the look."""
    import importlib                                       # noqa: PLC0415
    import reader_look                                     # noqa: PLC0415
    pages = {}
    for mod, fn in PAGE_HOOKS:
        try:
            m = importlib.import_module(mod)
        except ModuleNotFoundError:
            continue
        pages[mod] = getattr(m, fn)(wb, ctx)
    res = {"cards": 0, "rendered": [], "omitted": [], "floor_met": True, "lines": []}
    for r in pages.values():                               # a page that renders the Highlights cards reports them
        if isinstance(r, dict) and "rendered" in r:
            res.update({k: r[k] for k in res if k in r})
    out = reader_look.apply_look(wb, ctx)
    look = "reader_look.apply_look applied"
    LAST.clear()
    LAST.update({"cards": res["cards"], "rendered": res["rendered"], "omitted": res["omitted"],
                 "floor_met": res["floor_met"], "lines": res["lines"], "look": look, "pages": sorted(pages),
                 "leaderboard": {"ranked": {}, "provisional": [], "lines": {}}, "look_stats": out})
    return {"cards": res["cards"], "rendered": res["rendered"], "omitted": res["omitted"],
            "floor_met": res["floor_met"], "look": look}


def report_lines(path=None) -> list:
    """The lines to print at the end of the run: the file, the look, the rendered cards with their displayed values -
    or, when the floor was not met, the floor statement."""
    if not LAST:
        return []
    head = [f"READER LAYOUT: {path}" if path else "READER LAYOUT", f"  {LAST['look']}"]
    return head + list(LAST["lines"])


def print_report(path=None) -> None:
    for line in report_lines(path):
        print(line)

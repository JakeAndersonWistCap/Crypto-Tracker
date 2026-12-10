"""R45b lane T (Jake 2026-12-10, decision 4): read the new reader the way the old tests read the old one.

Not a test. The kept tests that check a value read the redesigned reader through the presentation handover:
  open_as_built(path)    the reader with its cells put back as the reader wrote them (the old code text and notes,
                         reader_handover.as_built);
  tab(wb, old)           a tab asked for by its old name ("Summary", "A3 Revenue Buyback", ...);
  place(wb, tab, head)   (sheet, column) of the column the old reader had at (tab, head), also where it moved to
                         another tab (reader_handover.resolve);
  RETIRED                the mark for a test that only pinned the old layout.
"""
from __future__ import annotations

import openpyxl
import pytest

import reader_handover

RETIRED = pytest.mark.skip(reason="R45 retired: pinned the old reader layout (Jake 2026-12-10, decision 4)")


def open_as_built(path, **kw):
    wb = openpyxl.load_workbook(path, **kw)
    reader_handover.as_built(wb)
    return wb


def tab(wb, old: str):
    return wb[reader_handover.find_tab(wb, old)]


def hcol(ws, header):
    return next((c for c in range(1, ws.max_column + 1) if ws.cell(4, c).value == header), None)


def place(wb, old_tab: str, header: str):
    def have(t, h):
        return t in wb.sheetnames and hcol(wb[t], h) is not None
    t, h = reader_handover.resolve(reader_handover.find_tab(wb, old_tab), header, have)
    if not have(t, h) and have(t, header):         # as_built put the old header back on the moved column
        h = header
    return wb[t], hcol(wb[t], h)

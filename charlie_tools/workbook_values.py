"""workbook_values.py: read the stored headline values out of the two workbooks (weekend round, lane 1).

It opens token_metrics.xlsx (the reader file) and token_metrics_audit.xlsx (the audit file) with openpyxl and returns
the value each headline cell holds. It imports no build code. recompute.py never imports this file: the
recomputation reads metrics.db only, and the comparison is a separate step.

    from workbook_values import headline_values
    vals = headline_values(reader_path, audit_path)      # {project: {headline: {"value", "file", "tab", "header"}}}
"""
from __future__ import annotations

import os
import re

READER, AUDIT = "token_metrics.xlsx", "token_metrics_audit.xlsx"

# headline -> (file, tab, the start of the column header)
CELLS = {
    "price": (READER, "All projects", "Price"),
    "market_cap": (READER, "Compare", "Market cap"),
    "fdv": (READER, "All projects", "FDV"),
    "circulating": (AUDIT, "CP Comparability", "Circulating supply (tokens)"),
    "total_supply": (AUDIT, "CP Comparability", "Total supply (tokens)"),
    "max_supply": (AUDIT, "CP Comparability", "Max supply (tokens)"),
    "free_float": (AUDIT, "CP Comparability", "FREE FLOAT (tokens)"),
    "float_staked_locked": (AUDIT, "CP Comparability", "Staked / locked inside circulating (tokens)"),
    "float_issuer_treasury": (AUDIT, "CP Comparability", "Issuer, foundation and treasury holdings inside circulating"),
    "float_held_buybacks": (AUDIT, "CP Comparability", "Held buyback inside circulating (tokens)"),
    "fees_90d": (READER, "Compare", "Fees, 90 days"),
    "revenue_90d": (READER, "Compare", "Revenue, 90 days"),
    "revenue_annualised": (READER, "All projects", "Revenue (annualised)"),
    "holder_revenue_90d": (READER, "Compare", "Holder revenue, 90 days"),
    "holder_revenue_annualised": (READER, "All projects", "Holder revenue (annualised)"),
    "fdv_over_revenue": (READER, "All projects", "FDV ÷ revenue"),
    "ff_cap_over_holder_revenue": (READER, "All projects", "Free-float cap ÷ holder revenue"),
    "holder_value_yield": (READER, "All projects", "Holder value yield"),
    "dilution_pct_market_cap": (READER, "All projects", "Dilution % of market cap"),
    "net_holder_yield": (READER, "All projects", "Net holder yield"),
    "data_label": (READER, "All projects", "Data"),
    "updated": (READER, "All projects", "Updated"),
    "outflow_a_usd_year": (AUDIT, "CP Comparability", "Outflow (a)"),
    "outflow_b_usd_year": (AUDIT, "CP Comparability", "Outflow (b)"),
    "outflow_c_usd_year": (AUDIT, "CP Comparability", "Outflow (c)"),
    "outflow_d_usd_year": (AUDIT, "CP Comparability", "Outflow (d)"),
    "outflow_e_usd_year": (AUDIT, "CP Comparability", "Outflow (e)"),
    "outflow_f_usd_year": (AUDIT, "CP Comparability", "Outflow (f)"),
    "s13_fees_cell": (AUDIT, "CP Comparability", "FEES Q0 ($)"),
    "s13_revenue_cell": (AUDIT, "CP Comparability", "REVENUE Q0 ($)"),
    "s13_holder_revenue_cell": (AUDIT, "CP Comparability", "HOLDER REVENUE Q0 ($)"),
    "holder_value_yield_cell": (AUDIT, "CP Comparability", "HOLDER VALUE YIELD"),
    "market_cap_cell": (AUDIT, "CP Comparability", "Market cap ($)"),
    "market_cap_coingecko": (AUDIT, "Master", "Market cap — CoinGecko"),
    "circulating_coingecko": (AUDIT, "Master", "Circulating supply — CoinGecko"),
    "fdv_cell": (AUDIT, "Master", "FDV ($)"),
    "price_cell": (AUDIT, "Master", "Price — spot ($)"),
}
KEY_RE = re.compile(r'\$A\d+&"\|([^"]+)"')


def is_number(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x


def _load(path: str, formulas: bool = False):
    import openpyxl                                   # noqa: PLC0415  (only this file and its callers need it)
    return openpyxl.load_workbook(path, data_only=not formulas, read_only=True)


def _table(ws) -> tuple[list[str], dict]:
    """(headers, {project: row values}) of a tab whose header row starts with 'Project'."""
    rows = list(ws.iter_rows(values_only=True))
    hr = next(i for i, r in enumerate(rows[:15]) if r and str(r[0] or "").strip() == "Project")
    heads = [str(h).strip() if h is not None else "" for h in rows[hr]]
    out = {}
    for r in rows[hr + 1:]:
        if r and r[0] and r[0] not in out:
            out[r[0]] = list(r)
    return heads, out


def _col(heads: list[str], start: str) -> int | None:
    for i, h in enumerate(heads):
        if h == start:
            return i
    for i, h in enumerate(heads):
        if h.startswith(start):
            return i
    return None


class Workbooks:
    """The stored values of the two files, and (on request) the audit file's formulas and Data tab."""

    def __init__(self, reader_path: str, audit_path: str, formulas: bool = False):
        self.reader_path, self.audit_path = reader_path, audit_path
        rd = _load(reader_path)
        self.tabs = {(READER, t): _table(rd[t]) for t in ("All projects", "Compare")}
        self.reader_tabs = [(ws.title, ws.sheet_state) for ws in rd.worksheets]
        ad = _load(audit_path)
        for t in ("CP Comparability", "Master"):
            self.tabs[(AUDIT, t)] = _table(ad[t])
        drows = list(ad["Data"].iter_rows(values_only=True))
        self.data_heads = [str(h) if h is not None else "" for h in drows[0]]
        self.data = {r[0]: list(r) for r in drows[1:] if r and r[0]}
        self.formulas = {}
        if formulas:
            af = _load(audit_path, formulas=True)
            for t in ("CP Comparability", "Master"):
                self.formulas[(AUDIT, t)] = _table(af[t])

    def cell(self, project: str, headline: str):
        f, tab, start = CELLS[headline]
        heads, rows = self.tabs[(f, tab)]
        i = _col(heads, start)
        if i is None or project not in rows:
            return None, (f, tab, start)
        return rows[project][i], (f, tab, heads[i])

    def formula(self, project: str, headline: str):
        f, tab, start = CELLS[headline]
        if (f, tab) not in self.formulas:
            return None
        heads, rows = self.formulas[(f, tab)]
        i = _col(heads, start)
        return rows[project][i] if i is not None and project in rows else None

    def data_row(self, project: str, metric: str) -> dict | None:
        r = self.data.get(f"{project}|{metric}")
        return dict(zip(self.data_heads, r)) if r else None

    def data_keys(self, project: str, headline: str) -> list[str]:
        """The Data rows (metric names) the audit cell's formula reads."""
        fm = self.formula(project, headline)
        if not isinstance(fm, str) or not fm.startswith("="):
            return []
        seen = []
        for k in KEY_RE.findall(fm):
            if k not in seen:
                seen.append(k)
        return seen


COVER = "Q0: days of the 90 the series existed for"


def headline_values(reader_path: str, audit_path: str, wb: Workbooks | None = None, projects=None) -> dict:
    """{project: {headline: {"value", "file", "tab", "header"}}}. A cell that holds text keeps its text."""
    wb = wb or Workbooks(reader_path, audit_path, formulas=True)
    projects = projects or [p for p in wb.tabs[(READER, "All projects")][1]]
    out = {}
    for p in projects:
        row = {}
        for h in CELLS:
            v, (f, tab, head) = wb.cell(p, h)
            row[h] = {"value": v, "file": f, "tab": tab, "header": head}
        price, ff = row["price"]["value"], row["free_float"]["value"]
        row["free_float_market_cap"] = {
            "value": price * ff if is_number(price) and is_number(ff) else (ff if not is_number(ff) else price),
            "file": AUDIT, "tab": "CP Comparability", "header": "FREE FLOAT (tokens) x reader All projects Price"}
        # fees annualised: the reader shows no such cell; it is the 90-day S13 fees over the days the line covers
        keys = wb.data_keys(p, "s13_fees_cell") if wb.formulas else []
        cov = None
        if keys:
            d = wb.data_row(p, keys[0]) or {}
            cov = d.get(COVER)
        fees = row["fees_90d"]["value"]
        row["fees_annualised"] = {
            "value": fees * 365 / cov if is_number(fees) and is_number(cov) and cov else
            (fees * 365 / 90 if is_number(fees) else fees),
            "file": READER, "tab": "Compare",
            "header": f"Fees, 90 days x 365 / {int(cov) if is_number(cov) else 90} covered days"}
        out[p] = row
    return out


def find_files(folder: str) -> tuple[str, str]:
    return os.path.join(folder, READER), os.path.join(folder, AUDIT)

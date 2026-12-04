"""R42c LANE PH (Jake 2026-12-04, approved): Plume's vault deposits history from Plume's own vault API
(fetch.nest_history.deposits_backfill, archive_backfill.py's pass). No network: a stand-in answers the two GETs."""
import pandas as pd

import config
import store as sm
from fetch import nest_history as nh

P = config.PROJECT_BY_NAME["Plume"]
D = lambda s: int(pd.Timestamp(s).timestamp())                  # noqa: E731
END = pd.Timestamp("2026-10-15")


def _payload(hole=None):
    a = [{"day": D(d), "tvl": 100e6 + i} for i, d in enumerate(("2026-10-10", "2026-10-11", "2026-10-12", "2026-10-13",
                                                                    "2026-10-14", "2026-10-15"))]
    b = [{"day": D(d), "tvl": 50e6} for d in ("2026-10-12", "2026-10-13", "2026-10-14", "2026-10-15") if d != hole]
    small = [{"day": D("2026-10-09"), "tvl": 5e6}]                                  # under the declared 1e7 bound
    return {"data": [{"vaultAddress": "0xa", "history": small + a[::-1]}, {"vaultAddress": "0xb", "history": b}]}


def _run(tmp_path, monkeypatch, payload, live, snapshot=None):
    monkeypatch.setattr(nh, "robots_ok", lambda url: (True, "404"))
    st = sm.Store(str(tmp_path / "m.db"))
    if snapshot:
        st.upsert(pd.DataFrame([{"date": pd.Timestamp(snapshot[0]), "project": "Plume", "metric": "vault_deposits_usd",
                                 "value": snapshot[1], "source": "scrape:api.nest.credit", "tier": 3}]))

    def get(url, params=None):
        return {"data": {"totalTvl": live}} if url.endswith("/stats") else payload
    lines = nh.deposits_backfill(st, P, get=get, end=END)
    rows = st.conn.execute("SELECT substr(date,1,10), value, source FROM metrics WHERE project='Plume' AND "
                           "metric='vault_deposits_usd' ORDER BY date").fetchall()
    st.close()
    return lines, {d: (v, s) for d, v, s in rows}


def test_sums_the_vaults_per_day_writes_only_complete_past_days_and_never_overwrites(tmp_path, monkeypatch):
    lines, rows = _run(tmp_path, monkeypatch, _payload(hole="2026-10-13"), live=150e6 + 5,
                       snapshot=("2026-10-12", 149e6))
    assert rows["2026-10-10"] == (100e6, "scrape:api.nest.credit:archive")       # one vault that day: its own tvl
    assert rows["2026-10-14"] == (150e6 + 4, "scrape:api.nest.credit:archive")   # the two vaults summed
    assert rows["2026-10-12"] == (149e6, "scrape:api.nest.credit")               # the snapshot row stays as read
    assert "2026-10-13" not in rows                    # vault b has no row inside its span: unknown, never a smaller sum
    assert "2026-10-15" not in rows                    # the live day is never stored
    assert "2026-10-09" not in rows                    # outside the declared bound: not written, bound not loosened
    txt = "\n".join(lines)
    assert "overlap 2026-10-12" in txt and "NOT WRITTEN" in txt and "same vault set" in txt


def test_a_different_vault_set_from_stats_writes_nothing(tmp_path, monkeypatch):
    lines, rows = _run(tmp_path, monkeypatch, _payload(), live=200e6)            # stats answers a different total
    assert rows == {}
    assert "not the snapshot's measuring point" in "\n".join(lines)

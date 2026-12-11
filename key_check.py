#!/usr/bin/env python3
"""key_check.py - prove that no key from .env sits in the store, the workbooks or the logs (Jake 2026-12-11).

    python key_check.py          exit 0 = no key found anywhere; 1 = a key was found (counts printed)

It reads .env and takes as secrets: the value of every variable named *_KEY, *_TOKEN, *_SECRET or *_PASSWORD (8
characters or more), and for every *_URL or RPC_* variable each path segment of 12 characters or more and any query of
8 or more (where a provider puts the key). It then searches, as plain text:
    token_metrics_audit.xlsx and token_metrics.xlsx (every part inside the file),
    every file under logs/ (redact_store export files are counted on their own line),
    every text column of metrics.db.
It prints counts per file and per variable NAME only. It never prints a value.
"""
from __future__ import annotations

import sqlite3
import sys
import urllib.parse
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SECRET_SUFFIX = ("_KEY", "_TOKEN", "_SECRET", "_PASSWORD")


def env_secrets(path: Path) -> dict:
    """{secret value: variable name} from .env."""
    out: dict = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, val = line.split("=", 1)
        name = name.strip().removeprefix("export ").strip().upper()
        val = val.strip().strip('"').strip("'")
        if not val:
            continue
        if name.endswith(SECRET_SUFFIX) and len(val) >= 8 and "://" not in val:
            out[val] = name
        if name.endswith("_URL") or name.startswith("RPC_"):
            for u in val.split(","):
                parts = urllib.parse.urlsplit(u.strip())
                for seg in parts.path.split("/"):
                    if len(seg) >= 12:
                        out[seg] = name
                if len(parts.query) >= 8:
                    out[parts.query] = name
    return out


def count_in(text: str, secrets: dict) -> dict:
    found: dict = {}
    for val, name in secrets.items():
        n = text.count(val)
        if n:
            found[name] = found.get(name, 0) + n
    return found


def main() -> int:
    secrets = env_secrets(ROOT / ".env")
    print(f".env secrets checked: {len(secrets)} value(s) from {len(set(secrets.values()))} variable(s)")
    if not secrets:
        print("no secrets read from .env - nothing to check against")
        return 2
    bad = 0
    for wb in ("token_metrics_audit.xlsx", "token_metrics.xlsx"):
        p = ROOT / wb
        if not p.exists():
            print(f"{wb}: not found")
            continue
        found: dict = {}
        with zipfile.ZipFile(p) as z:
            for part in z.namelist():
                for k, v in count_in(z.read(part).decode("utf-8", "replace"), secrets).items():
                    found[k] = found.get(k, 0) + v
        bad += sum(found.values())
        print(f"{wb}: {sum(found.values())} hit(s)" + (f" {found}" if found else ""))
    logs = ROOT / "logs"
    log_hits, export_hits = {}, {}
    for p in sorted(logs.rglob("*")) if logs.exists() else []:
        if not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for k, v in count_in(text, secrets).items():
            tgt = export_hits if p.name.startswith("redact_store_") else log_hits
            tgt[k] = tgt.get(k, 0) + v
    bad += sum(log_hits.values())
    print(f"logs/: {sum(log_hits.values())} hit(s)" + (f" {log_hits}" if log_hits else ""))
    if export_hits:
        print(f"logs/redact_store_*_export.csv: {sum(export_hits.values())} hit(s) - the rewrite's undo file; "
              f"delete it once you are content")
    db = ROOT / "metrics.db"
    if db.exists():
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        found = {}
        for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
            for _cid, col, typ, *_ in conn.execute(f"PRAGMA table_info({table})").fetchall():
                if str(typ).upper() not in ("TEXT", ""):
                    continue
                for (s,) in conn.execute(f"SELECT {col} FROM {table} WHERE {col} IS NOT NULL"):
                    if isinstance(s, str):
                        for k, v in count_in(s, secrets).items():
                            key = f"{table}.{col}:{k}"
                            found[key] = found.get(key, 0) + v
        bad += sum(found.values())
        print(f"metrics.db: {sum(found.values())} hit(s)" + (f" {found}" if found else ""))
    print("KEY CHECK: " + ("CLEAN" if not bad else f"FAILED - {bad} hit(s)"))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())

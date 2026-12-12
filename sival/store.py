"""SQLite time-series store for build events, plus the queries the dashboard
and the MCP server share."""
import json
import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY, ts REAL NOT NULL, kind TEXT NOT NULL,
  change TEXT, patchset INTEGER, job TEXT, build INTEGER, status TEXT,
  duration_s REAL, category TEXT, test TEXT, revision TEXT, passed INTEGER, eid TEXT UNIQUE, body TEXT);
CREATE INDEX IF NOT EXISTS ev_ts ON events(ts);
CREATE INDEX IF NOT EXISTS ev_kind ON events(kind, ts);
"""
COLS = ["ts", "kind", "change", "patchset", "job", "build", "status", "duration_s", "category", "test", "revision", "passed", "eid"]


def open_db(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    return db


def add(db, ev):
    ev = dict(ev)
    ev.setdefault("ts", time.time())
    vals = [ev.get(c) for c in COLS] + [json.dumps(ev, sort_keys=True)]
    cur = db.execute(f"INSERT OR IGNORE INTO events({','.join(COLS)},body) VALUES({','.join('?' * (len(COLS) + 1))})", vals)
    return cur.rowcount


def builds(db, days=30):
    cut = time.time() - days * 86400
    return db.execute("SELECT * FROM events WHERE kind='build' AND ts>=? ORDER BY ts", (cut,)).fetchall()


def pass_rate(db, days=30):
    rows = builds(db, days)
    return (sum(1 for r in rows if r["status"] == "SUCCESS") / len(rows)) if rows else None


def percentile(vals, p):
    if not vals:
        return None
    v = sorted(vals)
    k = (len(v) - 1) * p
    lo = int(k)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def durations(db, days=30):
    d = [r["duration_s"] for r in builds(db, days) if r["duration_s"] is not None]
    return {"n": len(d), "p50": percentile(d, 0.5), "p95": percentile(d, 0.95)}


def failure_categories(db, days=30):
    cut = time.time() - days * 86400
    rows = db.execute("SELECT category, COUNT(*) n FROM events WHERE kind='failure' AND ts>=? GROUP BY category ORDER BY n DESC", (cut,)).fetchall()
    return [(r["category"], r["n"]) for r in rows]


def test_records(db, days=30):
    cut = time.time() - days * 86400
    rows = db.execute("SELECT test, revision, passed FROM events WHERE kind='test' AND ts>=?", (cut,)).fetchall()
    return [dict(r) for r in rows]


def daily(db, days=14):
    out = {}
    for r in builds(db, days):
        day = time.strftime("%Y-%m-%d", time.gmtime(r["ts"]))
        d = out.setdefault(day, [0, 0])
        d[0] += 1
        d[1] += r["status"] == "SUCCESS"
    return [(k, v[0], v[1]) for k, v in sorted(out.items())]


def flaky_list(db, days=30):
    from .classify import flaky
    return flaky(test_records(db, days))

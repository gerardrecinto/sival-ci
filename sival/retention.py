"""Artifact lifecycle planner and capacity forecast.

Works on a directory laid out as <root>/<branch>/<build>/<files>. It plans,
it does not delete, unless --apply is passed. The same rules would be
expressed as Artifactory cleanup policies or Nexus cleanup tasks.
"""
import os
import time


def _size(path):
    total = 0
    for base, _dirs, files in os.walk(path):
        for f in files:
            total += os.path.getsize(os.path.join(base, f))
    return total


def scan(root):
    items = []
    for branch in sorted(os.listdir(root)):
        bdir = os.path.join(root, branch)
        if not os.path.isdir(bdir):
            continue
        for build in os.listdir(bdir):
            p = os.path.join(bdir, build)
            if os.path.isdir(p):
                items.append({"branch": branch, "build": build, "path": p, "mtime": os.path.getmtime(p), "bytes": _size(p)})
    return items


def plan(items, keep_last=5, max_age_days=14, protect=("release", "main"), now=None):
    """Keep the newest N per branch, anything on a protected branch inside 4x
    the age limit, and anything younger than the age limit."""
    now = now or time.time()
    keep, drop = [], []
    by_branch = {}
    for it in items:
        by_branch.setdefault(it["branch"], []).append(it)
    for branch, rows in by_branch.items():
        rows.sort(key=lambda r: r["mtime"], reverse=True)
        for i, it in enumerate(rows):
            age = (now - it["mtime"]) / 86400
            limit = max_age_days * (4 if branch.startswith(protect) else 1)
            why = None
            if i < keep_last:
                why = f"newest {keep_last} on {branch}"
            elif age <= limit:
                why = f"younger than {limit} days"
            (keep if why else drop).append({**it, "why": why or f"older than {limit} days and not in newest {keep_last}"})
    return {"keep": keep, "drop": drop, "freed_bytes": sum(d["bytes"] for d in drop)}


def forecast(samples, capacity_bytes):
    """samples: [(unix_ts, used_bytes)]. Least squares line, days until full."""
    n = len(samples)
    if n < 2:
        return None
    xs = [s[0] / 86400 for s in samples]
    ys = [s[1] for s in samples]
    mx, my = sum(xs) / n, sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return None
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den
    last = ys[-1]
    if slope <= 0:
        return {"bytes_per_day": slope, "days_to_full": None}
    return {"bytes_per_day": slope, "days_to_full": max(0.0, (capacity_bytes - last) / slope)}

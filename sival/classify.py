"""Failure categories for build and regression logs.

First matching rule wins, so order the table from most specific to least.
fingerprint() strips addresses and numbers so the same failure clusters
together across builds.
"""
import re
from collections import Counter

RULES = [
    ("infra.agent_disk", r"No space left on device"),
    ("infra.agent_lost", r"(Agent .* is offline|ChannelClosedException|Cannot contact)"),
    ("infra.network", r"(Connection (refused|reset)|Temporary failure in name resolution)"),
    ("dut.unresponsive", r"DUT \S+ (unresponsive|did not boot)"),
    ("dut.flash", r"flash (verify|write) (failed|mismatch)"),
    ("toolchain.compile", r"(: error:|undefined reference)"),
    ("timeout", r"(timed out after|Timeout)"),
    ("test.assertion", r"(AssertionError|expected .* got)"),
]
_COMPILED = [(name, re.compile(rx)) for name, rx in RULES]
_HEX = re.compile(r"0x[0-9a-fA-F]+")
_NUM = re.compile(r"\d+")


def categorize(text):
    for name, rx in _COMPILED:
        if rx.search(text):
            return name
    return "unknown"


def fingerprint(line):
    return _NUM.sub("N", _HEX.sub("ADDR", line.strip()))[:120]


def summarize(lines):
    """Count categories over failure lines and keep the top fingerprints."""
    cats, prints = Counter(), Counter()
    for line in lines:
        if not line.strip():
            continue
        cats[categorize(line)] += 1
        prints[fingerprint(line)] += 1
    return {"categories": dict(cats), "top_fingerprints": prints.most_common(5)}


def flaky(records):
    """records: dicts with test, revision, passed. A test is flaky when one
    revision has both a pass and a fail, which a real regression cannot do."""
    seen = {}
    for r in records:
        seen.setdefault((r["test"], r["revision"]), set()).add(bool(r["passed"]))
    out = Counter()
    for (test, _rev), outcomes in seen.items():
        if outcomes == {True, False}:
            out[test] += 1
    return out.most_common()

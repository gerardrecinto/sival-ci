"""Event streaming over the Kafka API using only the standard library.

Redpanda ships a Kafka-compatible broker with an HTTP proxy (pandaproxy), so
produce and consume are plain HTTP and need no client package. Any Kafka REST
proxy with the same v2 paths works.
"""
import base64
import json
import urllib.request

CT = "application/vnd.kafka.json.v2+json"


def _call(method, url, body=None, accept="application/vnd.kafka.v2+json", ct="application/vnd.kafka.v2+json"):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": ct, "Accept": accept})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
    return json.loads(raw) if raw else None


def produce(base, topic, events, key_field="change"):
    recs = [{"key": str(e.get(key_field, "")), "value": e} for e in events]
    return _call("POST", f"{base}/topics/{topic}", {"records": recs}, ct=CT)


def consume(base, topic, group, max_records=1000, polls=6):
    """Read from the committed offset, return the events, commit on success."""
    inst = f"{group}-1"
    try:
        _call("POST", f"{base}/consumers/{group}", {"name": inst, "format": "json", "auto.offset.reset": "earliest"})
    except Exception:
        pass
    root = f"{base}/consumers/{group}/instances/{inst}"
    _call("POST", f"{root}/subscription", {"topics": [topic]})
    got, last = [], {}
    for _ in range(polls):
        recs = _call("GET", f"{root}/records?timeout=6000&max_bytes=1000000", accept="application/vnd.kafka.json.v2+json") or []
        got += [r["value"] for r in recs]
        for r in recs:
            last[(r["topic"], r["partition"])] = max(last.get((r["topic"], r["partition"]), -1), r["offset"])
        if len(got) >= max_records or (got and not recs):
            break
    if last:
        parts = [{"topic": t, "partition": p, "offset": o + 1} for (t, p), o in last.items()]
        _call("POST", f"{root}/offsets", {"partitions": parts})
    try:
        _call("DELETE", root)
    except Exception:
        pass
    return got

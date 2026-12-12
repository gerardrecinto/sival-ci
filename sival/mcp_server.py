"""Minimal MCP server over stdio (JSON-RPC 2.0, newline delimited).

Gives an AI assistant read-only tools over the build store: nothing here can
change a build, a change or a vote.
"""
import json
import sys
from . import store, retention
from .classify import flaky

TOOLS = [
    {"name": "build_health", "description": "Pass rate and duration percentiles over N days.",
     "inputSchema": {"type": "object", "properties": {"days": {"type": "integer"}}}},
    {"name": "failure_categories", "description": "Failure counts by category over N days.",
     "inputSchema": {"type": "object", "properties": {"days": {"type": "integer"}}}},
    {"name": "flaky_tests", "description": "Tests that both passed and failed on one revision.",
     "inputSchema": {"type": "object", "properties": {"days": {"type": "integer"}}}},
]


def call(db, name, args):
    days = int(args.get("days", 30))
    if name == "build_health":
        return {"pass_rate": store.pass_rate(db, days), **store.durations(db, days)}
    if name == "failure_categories":
        return store.failure_categories(db, days)
    if name == "flaky_tests":
        return flaky(store.test_records(db, days))
    raise KeyError(name)


def handle(db, msg):
    m, mid = msg.get("method"), msg.get("id")
    if m == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {"protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}}, "serverInfo": {"name": "sival-ci", "version": "0.1.0"}}}
    if m == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if m == "tools/call":
        p = msg.get("params", {})
        try:
            out = call(db, p.get("name"), p.get("arguments") or {})
            return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": json.dumps(out)}]}}
        except KeyError:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool {p.get('name')}"}}
    if mid is None:
        return None
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {m}"}}


def serve(db, stdin=sys.stdin, stdout=sys.stdout):
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        resp = handle(db, json.loads(line))
        if resp:
            stdout.write(json.dumps(resp) + "\n")
            stdout.flush()

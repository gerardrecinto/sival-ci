import io, json, os, sys, tempfile, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from sival import classify, regress, store, retention, mcp_server, dashboard, gerrit, cli


class Classify(unittest.TestCase):
    def test_categories(self):
        self.assertEqual(classify.categorize("x: No space left on device"), "infra.agent_disk")
        self.assertEqual(classify.categorize("DUT board3 unresponsive after 30s"), "dut.unresponsive")
        self.assertEqual(classify.categorize("AssertionError: expected 0x1 got 0x2"), "test.assertion")
        self.assertEqual(classify.categorize("nothing known"), "unknown")

    def test_fingerprint_clusters(self):
        a = classify.fingerprint("DUT board3 unresponsive after 31s at 0xdeadbeef")
        b = classify.fingerprint("DUT board9 unresponsive after 44s at 0x1234")
        self.assertEqual(a, b)

    def test_flaky_needs_both_outcomes_on_one_revision(self):
        recs = [{"test": "a", "revision": "r1", "passed": 0}, {"test": "a", "revision": "r1", "passed": 1},
                {"test": "b", "revision": "r1", "passed": 0}, {"test": "b", "revision": "r2", "passed": 1}]
        self.assertEqual(classify.flaky(recs), [("a", 1)])


class Regress(unittest.TestCase):
    def test_repeatable_and_bad_test_always_fails(self):
        with tempfile.TemporaryDirectory() as d:
            a = regress.run(7, 3, 1, "dma.copy", d + "/a")
            b = regress.run(7, 3, 1, "dma.copy", d + "/b")
            self.assertEqual(a, b)
            self.assertEqual(sorted(a["failed"]), [f"dma.copy@board{i}" for i in range(3)])

    def test_retry_turns_flake_into_pass(self):
        with tempfile.TemporaryDirectory() as d:
            no_retry = regress.run(3, 8, 0, None, d + "/a")
            retry = regress.run(3, 8, 1, None, d + "/b")
            self.assertGreater(len(no_retry["failed"]), len(retry["failed"]))
            self.assertGreater(retry["retried_to_pass"], 0)


class Merge(unittest.TestCase):
    def test_parallel_boards_equal_one_run(self):
        with tempfile.TemporaryDirectory() as d:
            whole = regress.run(5, 4, 1, "dma.sg", d + "/w")
            for b in range(4):
                regress.run(5, 1, 1, "dma.sg", f"{d}/b{b}", first_board=b)
            regress.merge([f"{d}/b{b}" for b in range(4)], d + "/m")
            a = sorted(map(json.dumps, json.load(open(d + "/w/results.json"))))
            m = sorted(map(json.dumps, json.load(open(d + "/m/results.json"))))
            self.assertEqual(a, m)


class Store(unittest.TestCase):
    def make(self):
        db = store.open_db(":memory:")
        now = time.time()
        for i, (st, dur) in enumerate([("SUCCESS", 10), ("SUCCESS", 20), ("FAILURE", 30), ("SUCCESS", 40)]):
            store.add(db, {"kind": "build", "status": st, "duration_s": dur, "ts": now - i * 60})
        store.add(db, {"kind": "failure", "category": "dut.unresponsive"})
        store.add(db, {"kind": "test", "test": "t", "revision": "r", "passed": 0})
        store.add(db, {"kind": "test", "test": "t", "revision": "r", "passed": 1})
        return db

    def test_queries(self):
        db = self.make()
        self.assertEqual(store.pass_rate(db), 0.75)
        self.assertEqual(store.durations(db)["p50"], 25)
        self.assertEqual(store.failure_categories(db), [("dut.unresponsive", 1)])
        self.assertEqual(store.flaky_list(db), [("t", 1)])

    def test_duplicate_event_id_is_ignored(self):
        db = store.open_db(":memory:")
        self.assertEqual(store.add(db, {"kind": "build", "status": "SUCCESS", "eid": "a"}), 1)
        self.assertEqual(store.add(db, {"kind": "build", "status": "SUCCESS", "eid": "a"}), 0)
        self.assertEqual(len(store.builds(db)), 1)

    def test_dashboard_renders(self):
        out = dashboard.render(self.make())
        self.assertIn("75%", out)
        self.assertIn("dut.unresponsive", out)

    def test_mcp_roundtrip(self):
        db = self.make()
        req = "\n".join(json.dumps(m) for m in [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize"},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "flaky_tests", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "nope"}}]) + "\n"
        out = io.StringIO()
        mcp_server.serve(db, io.StringIO(req), out)
        lines = [json.loads(l) for l in out.getvalue().splitlines()]
        self.assertEqual([l["id"] for l in lines], [1, 2, 3, 4])
        self.assertEqual(len(lines[1]["result"]["tools"]), 3)
        self.assertEqual(json.loads(lines[2]["result"]["content"][0]["text"]), [["t", 1]])
        self.assertIn("error", lines[3])


class Retention(unittest.TestCase):
    def test_plan_keeps_newest_and_protects_release(self):
        with tempfile.TemporaryDirectory() as d:
            now = time.time()
            for br, n, age in [("feature", 8, 30), ("release", 3, 30)]:
                for i in range(n):
                    p = os.path.join(d, br, f"b{i}")
                    os.makedirs(p)
                    open(p + "/x.bin", "wb").write(b"x" * 100)
                    t = now - (age + i) * 86400
                    os.utime(p, (t, t))
            plan = retention.plan(retention.scan(d), keep_last=2, max_age_days=14, now=now)
            drops = {x["path"].split(d)[1] for x in plan["drop"]}
            self.assertEqual(len([x for x in plan["drop"] if "/feature/" in x["path"]]), 6)
            self.assertFalse(any("/release/" in x["path"] for x in plan["drop"]))
            self.assertEqual(plan["freed_bytes"], 600)

    def test_forecast(self):
        s = [(i * 86400, 100e9 + i * 5e9) for i in range(10)]
        f = retention.forecast(s, 500e9)
        self.assertAlmostEqual(f["bytes_per_day"], 5e9, delta=1e6)
        self.assertAlmostEqual(f["days_to_full"], (500e9 - 145e9) / 5e9, delta=0.01)
        self.assertIsNone(retention.forecast([(0, 5), (86400, 5)], 10)["days_to_full"])


class GerritStrip(unittest.TestCase):
    def test_xssi_prefix_and_auth_path(self):
        import http.server, threading
        seen = {}
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen["path"] = self.path; seen["auth"] = self.headers.get("Authorization")
                self.send_response(200); self.end_headers(); self.wfile.write(b")]}'\n[{\"_number\": 5}]")
            def log_message(self, *a): pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        g = gerrit.Gerrit(f"http://127.0.0.1:{srv.server_port}", "u", "p")
        self.assertEqual(g.open_changes("proj")[0]["_number"], 5)
        self.assertTrue(seen["path"].startswith("/a/changes/?"))
        self.assertTrue(seen["auth"].startswith("Basic "))
        self.assertIn("-label%3AVerified%3D%2B1", seen["path"])
        srv.shutdown()


class Ingest(unittest.TestCase):
    def test_cli_ingest_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(cli.main(["regress", "--seed", "2", "--out", d + "/o"]), 0)
            self.assertEqual(cli.main(["regress", "--seed", "2", "--bad", "dma.copy", "--out", d + "/bad"]), 1)
            cli.main(["ingest", d + "/bad", "--change", "42", "--patchset", "3", "--build", "9", "--db", d + "/s.db"])
            db = store.open_db(d + "/s.db")
            self.assertEqual(store.pass_rate(db), 0.0)
            self.assertEqual(store.failure_categories(db), [("test.assertion", 4)])


if __name__ == "__main__":
    unittest.main()

import argparse
import json
import os
import sys
import time
import uuid

from . import classify, dashboard, events, gerrit, jenkins, mcp_server, regress, retention, store


def cmd_regress(a):
    s = regress.run(a.seed, a.boards, a.retries, a.bad, a.out, a.first_board)
    print(json.dumps(s))
    return 1 if s["failed"] else 0


def cmd_merge(a):
    print(regress.merge(a.dirs, a.out))
    return 0


def cmd_classify(a):
    lines = [l for l in open(a.log) if l.startswith("FAIL")]
    print(json.dumps(classify.summarize(lines), indent=2))
    return 0


def build_events(a):
    res = json.load(open(os.path.join(a.results, "results.json")))
    rev = f"{a.change}/{a.patchset}"
    evs, final = [], {}
    for r in res:
        evs.append({"kind": "test", "change": a.change, "patchset": a.patchset, "test": r["test"],
                    "revision": f"{rev}:board{r['board']}", "passed": int(r["passed"])})
        final[(r["test"], r["board"])] = r
    for r in final.values():
        if not r["passed"]:
            evs.append({"kind": "failure", "change": a.change, "patchset": a.patchset, "test": r["test"],
                        "category": classify.categorize(r["line"])})
    ok = not any(not r["passed"] for r in final.values())
    evs.append({"kind": "build", "change": a.change, "patchset": a.patchset, "job": a.job, "build": a.build,
                "status": "SUCCESS" if ok else "FAILURE", "duration_s": a.duration})
    for e in evs:
        e.setdefault("ts", time.time())
        e["eid"] = uuid.uuid4().hex
    return evs


def cmd_ingest(a):
    evs = build_events(a)
    if a.kafka:
        events.produce(a.kafka, a.topic, evs)
    if a.db:
        db = store.open_db(a.db)
        for e in evs:
            store.add(db, e)
        db.commit()
    print(json.dumps({"events": len(evs), "kafka": bool(a.kafka), "db": a.db}))
    return 0


def cmd_drain(a):
    got = events.consume(a.kafka, a.topic, a.group)
    db = store.open_db(a.db)
    new = sum(store.add(db, e) for e in got)
    db.commit()
    print(json.dumps({"consumed": len(got), "new": new, "duplicates_ignored": len(got) - new}))
    return 0


def cmd_dashboard(a):
    open(a.out, "w").write(dashboard.render(store.open_db(a.db)))
    print(a.out)
    return 0


def cmd_retention(a):
    p = retention.plan(retention.scan(a.root), a.keep_last, a.max_age_days)
    print(json.dumps({"keep": len(p["keep"]), "drop": len(p["drop"]), "freed_bytes": p["freed_bytes"],
                      "drop_paths": [d["path"] for d in p["drop"]]}, indent=2))
    if a.apply:
        import shutil
        for d in p["drop"]:
            shutil.rmtree(d["path"])
    return 0


def cmd_capacity(a):
    samples = [tuple(map(float, l.split(","))) for l in open(a.csv) if l.strip() and not l.startswith("#")]
    print(json.dumps(retention.forecast(samples, a.capacity_gb * 1e9)))
    return 0


def cmd_gerrit(a):
    g = gerrit.Gerrit(a.url, a.user, a.password)
    if a.action == "watch":
        j = jenkins.Jenkins(a.jenkins, a.jenkins_user, a.jenkins_password)
        done = 0
        while True:
            for c in g.open_changes(a.project) or []:
                rev = c["current_revision"]
                ps = c["revisions"][rev]["_number"]
                ref = c["revisions"][rev]["ref"]
                params = {"CHANGE": c["_number"], "PATCHSET": ps, "REF": ref, "BAD": a.bad if str(c["_number"]) == str(a.bad_change) else ""}
                q = j.trigger(a.job, params)
                r = j.wait(q)
                print(json.dumps({"change": c["_number"], "patchset": ps, **r}))
                done += 1
            if a.once:
                return 0
            time.sleep(a.interval)
    if a.action == "changes":
        for c in g.open_changes(a.project) or []:
            print(c["_number"], c["current_revision"][:8], c["subject"])
    else:
        g.vote(a.change, a.revision, a.score, a.message)
        print("voted", a.score)
    return 0


def cmd_mcp(a):
    mcp_server.serve(store.open_db(a.db))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="sival")
    sp = p.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("regress"); r.set_defaults(f=cmd_regress)
    r.add_argument("--seed", type=int, default=1); r.add_argument("--boards", type=int, default=4)
    r.add_argument("--retries", type=int, default=1); r.add_argument("--bad", default=None, help="test that really fails")
    r.add_argument("--out", default="out"); r.add_argument("--first-board", type=int, default=0)
    mg = sp.add_parser("merge"); mg.set_defaults(f=cmd_merge); mg.add_argument("dirs", nargs="+"); mg.add_argument("--out", required=True)
    c = sp.add_parser("classify"); c.set_defaults(f=cmd_classify); c.add_argument("log")
    i = sp.add_parser("ingest"); i.set_defaults(f=cmd_ingest)
    i.add_argument("results"); i.add_argument("--change", default="0"); i.add_argument("--patchset", type=int, default=1)
    i.add_argument("--job", default="regress"); i.add_argument("--build", type=int, default=1); i.add_argument("--duration", type=float, default=0)
    i.add_argument("--db"); i.add_argument("--kafka"); i.add_argument("--topic", default="sival.builds")
    d = sp.add_parser("drain"); d.set_defaults(f=cmd_drain)
    d.add_argument("--kafka", required=True); d.add_argument("--topic", default="sival.builds")
    d.add_argument("--group", default="sival-store"); d.add_argument("--db", required=True)
    b = sp.add_parser("dashboard"); b.set_defaults(f=cmd_dashboard); b.add_argument("--db", required=True); b.add_argument("--out", default="dashboard.html")
    t = sp.add_parser("retention"); t.set_defaults(f=cmd_retention); t.add_argument("root")
    t.add_argument("--keep-last", type=int, default=5); t.add_argument("--max-age-days", type=int, default=14); t.add_argument("--apply", action="store_true")
    k = sp.add_parser("capacity"); k.set_defaults(f=cmd_capacity); k.add_argument("csv"); k.add_argument("--capacity-gb", type=float, required=True)
    g = sp.add_parser("gerrit"); g.set_defaults(f=cmd_gerrit)
    g.add_argument("action", choices=["changes", "vote", "watch"]); g.add_argument("--url", required=True)
    g.add_argument("--user"); g.add_argument("--password", default=os.environ.get("GERRIT_PASSWORD"))
    g.add_argument("--project"); g.add_argument("--change"); g.add_argument("--revision", default="current")
    g.add_argument("--score", type=int, choices=[-1, 1]); g.add_argument("--message", default="")
    g.add_argument("--jenkins"); g.add_argument("--jenkins-user", default="admin")
    g.add_argument("--jenkins-password", default=os.environ.get("JENKINS_PASSWORD", "admin"))
    g.add_argument("--job", default="regress"); g.add_argument("--once", action="store_true")
    g.add_argument("--interval", type=int, default=15)
    g.add_argument("--bad", default="", help="test to break (demo)"); g.add_argument("--bad-change", default="")
    m = sp.add_parser("mcp"); m.set_defaults(f=cmd_mcp); m.add_argument("--db", required=True)
    a = p.parse_args(argv)
    return a.f(a)

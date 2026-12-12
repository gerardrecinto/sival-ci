"""Turn one demo run into docs/run.json for the site. Reads sival.db, out-watch.json
and the votes straight from Gerrit, so the page shows what the run produced."""
import json, os, sqlite3, sys, urllib.request, base64

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from sival import store
from sival.classify import flaky

G = os.environ.get("GERRIT_URL", "http://localhost:8081")
PW = os.environ.get("GERRIT_PASSWORD", "sival-demo")


def gerrit(path):
    req = urllib.request.Request(G + "/a" + path, headers={"Authorization": "Basic " + base64.b64encode(f"admin:{PW}".encode()).decode()})
    return json.loads(urllib.request.urlopen(req).read().decode().split("\n", 1)[1])


db = store.open_db("sival.db")
watch = [json.loads(l) for l in open("out-watch.json") if l.startswith("{")]
builds = []
for w in watch:
    d = gerrit(f"/changes/{w['change']}/detail")
    vote = d["labels"]["Verified"]["all"][0]["value"]
    row = db.execute("select status, duration_s from events where kind='build' and change=?", (str(w["change"]),)).fetchone()
    builds.append({"change": w["change"], "subject": d["subject"], "jenkins_build": w["number"], "jenkins_result": w["result"],
                   "status": row["status"], "duration_s": round(row["duration_s"], 1), "vote": vote})
tests = [dict(r) for r in db.execute("select test, revision, passed from events where kind='test'")]
out = {
    "builds": builds,
    "categories": store.failure_categories(db),
    "flaky": flaky(tests),
    "events": {"total": db.execute("select count(*) from events").fetchone()[0], "tests": len(tests)},
    "gerrit_version": json.loads(urllib.request.urlopen(G + "/config/server/version").read().decode().split("\n", 1)[1]),
}
json.dump(out, open("docs/run.json", "w"), indent=1)
print(json.dumps(out)[:400])

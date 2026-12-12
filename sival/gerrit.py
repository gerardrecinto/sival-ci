"""Small Gerrit REST client: list open changes, read a patch set, post a vote.

Gerrit prefixes JSON with )]}' to defeat script inclusion, so strip it.
"""
import base64
import json
import urllib.parse
import urllib.request


class Gerrit:
    def __init__(self, base, user=None, password=None):
        self.base = base.rstrip("/")
        self.auth = None
        if user:
            self.auth = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()

    def _req(self, method, path, body=None):
        prefix = "/a" if self.auth else ""
        req = urllib.request.Request(self.base + prefix + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None)
        req.add_header("Content-Type", "application/json")
        if self.auth:
            req.add_header("Authorization", self.auth)
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read().decode()
        if raw.startswith(")]}'"):
            raw = raw[4:]
        return json.loads(raw) if raw.strip() else None

    def open_changes(self, project=None, unverified=True):
        q = "status:open"
        if project:
            q += f" project:{project}"
        if unverified:
            q += " -label:Verified=+1 -label:Verified=-1"
        return self._req("GET", "/changes/?" + urllib.parse.urlencode({"q": q, "o": ["CURRENT_REVISION", "CURRENT_COMMIT"]}, doseq=True))

    def vote(self, change_id, revision, score, message):
        """score is +1 or -1 on the Verified label."""
        return self._req("POST", f"/changes/{urllib.parse.quote(str(change_id), safe='')}/revisions/{revision}/review",
                         {"message": message, "labels": {"Verified": score}})

    def get(self, change_id):
        return self._req("GET", f"/changes/{urllib.parse.quote(str(change_id), safe='')}/detail?o=CURRENT_REVISION")

"""Trigger a parameterized Jenkins job and wait for the result (stdlib only)."""
import base64
import http.cookiejar
import json
import time
import urllib.parse
import urllib.request


class Jenkins:
    def __init__(self, base, user, password):
        self.base = base.rstrip("/")
        self.hdr = {"Authorization": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()}
        # the crumb is tied to the session, so keep cookies between calls
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def _open(self, path, data=None, headers=None):
        req = urllib.request.Request(self.base + path, data=data, headers={**self.hdr, **(headers or {})})
        return self.op.open(req, timeout=30)

    def _crumb(self):
        d = json.load(self._open("/crumbIssuer/api/json"))
        return {d["crumbRequestField"]: d["crumb"]}

    def trigger(self, job, params):
        body = urllib.parse.urlencode(params).encode()
        r = self._open(f"/job/{job}/buildWithParameters", body, self._crumb())
        return r.headers["Location"]

    def wait(self, queue_url, timeout=600):
        end = time.time() + timeout
        url = None
        while time.time() < end:
            if not url:
                q = json.load(self._open(queue_url.replace(self.base, "") + "api/json"))
                if q.get("executable"):
                    url = q["executable"]["url"]
            else:
                b = json.load(self._open(url.replace(self.base, "") + "api/json"))
                if not b["building"]:
                    return {"number": b["number"], "result": b["result"], "url": url}
            time.sleep(2)
        raise TimeoutError("jenkins build did not finish")

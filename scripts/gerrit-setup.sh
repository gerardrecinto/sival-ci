#!/usr/bin/env bash
# Make the demo Gerrit usable: admin account, an HTTP password, a Verified label,
# a project, and one open change for the CI to pick up.
# Usage: scripts/gerrit-setup.sh [gerrit_url] [password]
set -euo pipefail
URL=${1:-http://localhost:8081}
PW=${2:-sival-demo}
JAR=$(mktemp)
AUTH=(-u "admin:$PW")
api() { curl -fsS "${AUTH[@]}" -H 'Content-Type: application/json' "$@"; }

# 1. dev-mode login creates account 1000000 and makes it admin; then set an HTTP password
curl -fsS -c "$JAR" -L -o /dev/null "$URL/login/%23%2F?account_id=1000000"
curl -fsS -b "$JAR" -c "$JAR" -o /dev/null "$URL/"
XSRF=$(awk '/XSRF_TOKEN/{print $7}' "$JAR")
curl -fsS -b "$JAR" -H "X-Gerrit-Auth: $XSRF" -H 'Content-Type: application/json' -X PUT \
  -d "{\"http_password\":\"$PW\"}" "$URL/accounts/self/password.http" >/dev/null

# 2. project
api -X PUT -d '{"create_empty_commit":true,"branches":["main"]}' "$URL/a/projects/firmware" >/dev/null 2>&1 || true

# 3. Verified label and the right to vote on it (REST, no refs/meta/config push needed)
api -X PUT -d '{"commit_message":"Add Verified","function":"MaxWithBlock","values":{"-1":"Fails","0":"No score","+1":"Verified"},"default_value":0}' \
  "$URL/a/projects/All-Projects/labels/Verified" >/dev/null 2>&1 || true
ADMINS=$(api "$URL/a/groups/Administrators" | tail -n +2 | python3 -c "import json,sys;print(json.load(sys.stdin)['id'])")
api -X POST -d "{\"add\":{\"refs/heads/*\":{\"permissions\":{\"label-Verified\":{\"label\":\"Verified\",\"rules\":{\"$ADMINS\":{\"action\":\"ALLOW\",\"min\":-1,\"max\":1}}}}}}}" \
  "$URL/a/projects/All-Projects/access" >/dev/null

G="http://admin:$PW@${URL#http://}/a"
# 4. one change under review
C=$(mktemp -d)
git -C "$C" init -q -b main
git -C "$C" config user.name admin; git -C "$C" config user.email admin@example.com
git -C "$C" fetch -q "$G/firmware" main && git -C "$C" checkout -q -B work FETCH_HEAD
echo "boot_timeout_ms = 3000" > "$C/boot.conf"
git -C "$C" add boot.conf
CID="I$(printf '%s' "$RANDOM$RANDOM$(date +%s)" | shasum | cut -c1-40)"
git -C "$C" commit -qm "Raise boot timeout for rev B silicon

Change-Id: $CID"
git -C "$C" push "$G/firmware" HEAD:refs/for/main 2>&1 | grep -E "remote:|new" || true
echo "gerrit ready at $URL (admin / $PW)"

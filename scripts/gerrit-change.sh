#!/usr/bin/env bash
# Push one new change to the demo Gerrit: scripts/gerrit-change.sh "subject" file "content"
set -euo pipefail
URL=${GERRIT_URL:-http://localhost:8081}; PW=${GERRIT_PASSWORD:-sival-demo}
G="http://admin:$PW@${URL#http://}/a"
C=$(mktemp -d)
git -C "$C" init -q -b main
git -C "$C" config user.name admin; git -C "$C" config user.email admin@example.com
git -C "$C" fetch -q "$G/firmware" main && git -C "$C" checkout -q -B work FETCH_HEAD
printf '%s\n' "$3" > "$C/$2"; git -C "$C" add "$2"
CID="I$(printf '%s' "$RANDOM$RANDOM$(date +%s)$1" | shasum | cut -c1-40)"
git -C "$C" commit -qm "$1

Change-Id: $CID"
git -C "$C" push -q "$G/firmware" HEAD:refs/for/main 2>&1 | grep -E "http://" || true

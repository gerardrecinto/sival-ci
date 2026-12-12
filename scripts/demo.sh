#!/usr/bin/env bash
# One command, whole loop: Gerrit change -> Jenkins scripted pipeline -> Kafka events
# -> store -> dashboard, with a Verified vote written back to Gerrit.
# Needs Docker with about 3 GB free. First run builds the Jenkins image.
set -euo pipefail
cd "$(dirname "$0")/.."
export GERRIT_PASSWORD=${GERRIT_PASSWORD:-sival-demo}
G=http://localhost:8081; J=http://localhost:8080; K=http://localhost:8082
PY="python3 -m sival"

docker compose up -d --build
echo "waiting for services"
for i in $(seq 1 90); do
  curl -fs -o /dev/null $G/config/server/version && curl -fs -o /dev/null -u admin:admin $J/api/json && curl -fs -o /dev/null $K/topics && break
  sleep 4
done
scripts/gerrit-setup.sh $G "$GERRIT_PASSWORD" >/dev/null
scripts/gerrit-change.sh "Skip ECC scrub on warm boot" scrub.conf "scrub_on_warm_boot = false" >/dev/null
sleep 3

echo "open changes without a Verified vote:"
$PY gerrit changes --url $G --user admin --project firmware

# change 2 carries a real failure in dma.copy; change 1 is clean
$PY gerrit watch --url $G --user admin --project firmware --jenkins $J --bad dma.copy --bad-change 2 --once | tee out-watch.json

echo "votes written back to Gerrit:"
for c in 1 2; do
  curl -fs -u admin:$GERRIT_PASSWORD "$G/a/changes/$c/detail" | tail -n +2 | python3 -c "
import json,sys; d=json.load(sys.stdin)
v=d['labels']['Verified'].get('all',[{}])[0].get('value','none')
print('change', d['_number'], d['subject'], '-> Verified', v)"
done

echo "draining Kafka into the store"
rm -f sival.db
$PY drain --kafka $K --db sival.db
$PY drain --kafka $K --db sival.db   # second pass proves the consumer is idempotent
$PY dashboard --db sival.db --out dashboard.html
echo "dashboard.html written; open it in a browser"

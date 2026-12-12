# sival-ci

**Live site: https://gerardrecinto.github.io/sival-ci/**

A Gerrit change goes in and a Verified vote comes back. In between, a Jenkins scripted pipeline built on a shared library runs a regression, results travel as events over a Kafka API, a classifier sorts the failures, and a dashboard written as code shows the health of the system. It is the loop a silicon validation build team lives in, small enough to read in an afternoon.

The silicon is simulated (a seeded regression, no firmware). Everything around it runs for real: Gerrit 3.11, Jenkins LTS with Configuration as Code, and Redpanda for the Kafka API.

## Run it

```
git clone https://github.com/gerardrecinto/sival-ci && cd sival-ci
scripts/demo.sh      # Docker, about 3 GB free; first run builds the Jenkins image
open dashboard.html
```

The script starts the three services, creates a Verified label and a project in Gerrit, pushes two changes (one clean, one that really fails `dma.copy`), lets Jenkins run both, reads the events back out of Kafka into SQLite twice, and prints the votes it wrote to Gerrit. The demo logins (`admin` / `admin` for Jenkins, `admin` / `sival-demo` for Gerrit) are for localhost only. Without Docker, `python3 -m unittest discover -s tests` runs 14 tests on the standard library alone.

## What is in it

| Piece | Where | What it does |
|---|---|---|
| Scripted pipeline and shared library | `jenkins/Jenkinsfile`, `jenkins/vars/*.groovy` | Parallel board branches, timeouts, a failed board marks the build unstable, `finally` always reports |
| Controller as code | `jenkins/casc/jenkins.yaml` | JCasC and Job DSL: users, the library, the job, its parameters |
| Gerrit | `scripts/gerrit-setup.sh`, `sival/gerrit.py` | Adds a Verified label over REST, lists unverified changes, votes |
| Trigger | `sival gerrit watch` | Polls Gerrit, starts a parameterized Jenkins build per patch set, waits |
| Event streaming | `sival/events.py` | Produce and consume over the Kafka REST API with only the standard library; the consumer is idempotent |
| Failure categories and flaky tests | `sival/classify.py` | First match wins on a signature table; flaky means pass and fail on one revision |
| Store and dashboard | `sival/store.py`, `sival/dashboard.py` | SQLite time series; the dashboard is one HTML file with inline SVG |
| Artifact lifecycle and capacity | `sival/retention.py` | Keep newest N per branch, protect release branches, dry run by default, linear forecast to full |
| Configuration management | `salt/jenkins_agent` | A Salt state for a build agent, pillar driven |
| Agent tooling | `sival/mcp_server.py` | A read-only MCP server over the build store |

## Decisions

- **Poll Gerrit instead of the Gerrit Trigger plugin.** Polling is eight lines and keeps the controller free of a plugin. Costs: up to one interval of delay. Flip to stream-events or a webhook when many changes land per minute.
- **At-least-once delivery plus an idempotent store.** Every event carries an id and the store ignores repeats. In the demo the second drain reads all events again and stores none.
- **Redpanda behind its HTTP proxy.** It speaks the Kafka API and needs no client library here. It is not Kafka; the same code works against any Kafka REST proxy.
- **The dashboard has no JavaScript.** It diffs in review and opens anywhere. Costs: no interactivity.

## Not done

No VMware, no OS imaging, no JFrog Artifactory or Nexus server (only the retention rules). Jenkins runs one controller, not a scaled farm. The Salt state is rendered with `salt-call` in CI, not applied to a live minion. The regression is a simulator.

MIT licensed.

"""Simulated firmware regression.

No silicon here. Outcomes are derived from a hash of (seed, test, board,
attempt) so a run is repeatable. It exists so the pipeline around it (retries,
classification, events, votes) has real data to chew on.
"""
import hashlib
import json
import os

TESTS = [
    "boot.cold", "boot.warm", "boot.recovery", "dvfs.ramp", "dvfs.droop",
    "ddr.train", "ddr.stress", "pcie.link", "pcie.hotplug", "usb.enum",
    "thermal.throttle", "thermal.sensor", "fuse.read", "secure.boot",
    "secure.rollback", "dma.copy", "dma.sg", "irq.storm", "timer.drift",
    "uart.log", "flash.write", "flash.verify", "power.sleep", "power.wake",
]
FLAKY = {"pcie.hotplug", "usb.enum", "thermal.sensor"}
INFRA = {"flash.write"}


def _r(*parts):
    h = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(h[:4], "big") / 2**32


def run_one(seed, test, board, attempt, bad):
    """Return (passed, log_line)."""
    if bad and test == bad:
        return False, f"AssertionError: {test} on board{board}: expected 0x1f got 0x{int(_r(seed, test, board) * 255):x}"
    if test in INFRA and _r(seed, "infra", board, attempt) < 0.12:
        return False, f"{test}: write /var/lib/agent/img.bin: No space left on device"
    if test in FLAKY and attempt == 0 and _r(seed, test, board) < 0.45:
        return False, f"DUT board{board} unresponsive after {int(10 + _r(seed, board) * 40)}s during {test}"
    return True, f"{test} board{board} ok"


def run(seed, boards, retries, bad, out, first_board=0):
    os.makedirs(out, exist_ok=True)
    results, log = [], []
    for board in range(first_board, first_board + boards):
        for test in TESTS:
            for attempt in range(retries + 1):
                ok, line = run_one(seed, test, board, attempt, bad)
                results.append({"test": test, "board": board, "attempt": attempt, "passed": ok, "line": line})
                log.append(("PASS " if ok else "FAIL ") + line)
                if ok:
                    break
    with open(os.path.join(out, "results.json"), "w") as f:
        json.dump(results, f)
    with open(os.path.join(out, "regress.log"), "w") as f:
        f.write("\n".join(log) + "\n")
    final = {}
    for r in results:
        final[(r["test"], r["board"])] = r["passed"]
    failed = sorted(f"{t}@board{b}" for (t, b), ok in final.items() if not ok)
    return {"total": len(final), "failed": failed, "retried_to_pass": sum(1 for r in results if r["attempt"] > 0 and r["passed"])}


def merge(dirs, out):
    """Join per-board result files from parallel branches into one run."""
    os.makedirs(out, exist_ok=True)
    res, log = [], []
    for d in dirs:
        res += json.load(open(os.path.join(d, "results.json")))
        log.append(open(os.path.join(d, "regress.log")).read())
    json.dump(res, open(os.path.join(out, "results.json"), "w"))
    open(os.path.join(out, "regress.log"), "w").write("".join(log))
    return len(res)

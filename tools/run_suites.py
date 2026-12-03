"""Run the API and DB suites on both builds, recount every run, write reports and PROOF.json.

    python tools/run_suites.py

The UI suite is not run here; run it on its own with: pytest tests/ui
If reports/rc1-ui.xml or reports/rc2-ui.xml exist, they are recounted and
recorded as they are, with the provenance in reports/ui-run.json. A UI run is
never claimed without its XML file.
"""
import hashlib
import json
import os
import platform
import re
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from recount import check  # noqa: E402
from report import build_html  # noqa: E402

RUNS = [("rc1", "api"), ("rc1", "db"), ("rc2", "api"), ("rc2", "db"), ("rc2", "tools")]
KEY_FILES = sorted(
    [p for p in (ROOT / "app" / "orderdesk").glob("*.py")]
    + [p for p in (ROOT / "tests").rglob("*.py")]
    + [p for p in (ROOT / "qa" / "sessions").glob("*.py")]
    + [ROOT / "tools" / n for n in ("recount.py", "report.py", "run_suites.py")]
    + [ROOT / ".github" / "workflows" / "tests.yml", ROOT / "pytest.ini"])


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(build, suite):
    reports = ROOT / "reports"
    xml, out, html = (reports / f"{build}-{suite}.{ext}" for ext in ("xml", "txt", "html"))
    args = ["-I", "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", f"tests/{suite}",
            f"--junitxml=reports/{xml.name}"]
    env = dict(os.environ, ORDERDESK_BUILD=build)
    started = time.perf_counter()
    proc = subprocess.run([sys.executable, *args], cwd=ROOT, env=env, capture_output=True, text=True)
    wall = time.perf_counter() - started
    out.write_text(proc.stdout + proc.stderr, encoding="utf-8")
    # pytest writes the machine's hostname into the XML; it says nothing about the tests.
    scrub_hostname(xml)
    os.chdir(ROOT)
    xml_rel, out_rel = f"reports/{xml.name}", f"reports/{out.name}"
    result = check(xml_rel, out_rel)
    html.write_text(build_html(xml_rel, f"Order Desk {build}, {suite} suite", out_rel), encoding="utf-8")
    (reports / f"{build}-{suite}-recount.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    c = result["counts"]
    print(f"{build} {suite:5}  passed {c['passed']:3}  failed {c['failed']:3}  skipped {c['skipped']}  "
          f"total {c['total']:3}  recount {'agrees' if result['agrees'] else 'DISAGREES'}  "
          f"pytest exit {proc.returncode}  {wall:.2f}s")
    return {
        "command": f"ORDERDESK_BUILD={build} python {' '.join(args)}",
        "pytest_exit_code": proc.returncode,
        "pytest_summary_line": result["pytest_line"],
        "recount": c, "recount_agrees": result["agrees"], "recount_problems": result["problems"],
        "wall_clock_seconds": round(wall, 2), "pytest_suite_seconds": result["suite_time_s"],
        "failed_tests": result["failed_tests"], "defect_guards": result["defect_guards"],
    }


def scrub_hostname(xml):
    """pytest writes the machine's hostname into the XML; it says nothing about the tests."""
    xml.write_text(re.sub(r' hostname="[^"]*"', "", xml.read_text(encoding="utf-8")), encoding="utf-8")


def recorded_ui(build):
    """Recount a UI run that was made elsewhere. Returns None if there is no XML for it."""
    xml = ROOT / "reports" / f"{build}-ui.xml"
    if not xml.exists():
        return None
    scrub_hostname(xml)
    xml_rel = f"reports/{xml.name}"
    out_rel = f"reports/{build}-ui.txt" if (ROOT / "reports" / f"{build}-ui.txt").exists() else None
    result = check(xml_rel, out_rel)
    (ROOT / "reports" / f"{build}-ui.html").write_text(
        build_html(xml_rel, f"Order Desk {build}, ui suite", out_rel), encoding="utf-8")
    (ROOT / "reports" / f"{build}-ui-recount.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    c = result["counts"]
    print(f"{build} ui     passed {c['passed']:3}  failed {c['failed']:3}  skipped {c['skipped']}  "
          f"total {c['total']:3}  recount {'agrees' if result['agrees'] else 'DISAGREES'}  (recorded run, not run here)")
    return {
        "command": "not run by this script; results read from " + xml_rel,
        "pytest_summary_line": result["pytest_line"],
        "recount": c, "recount_agrees": result["agrees"], "recount_problems": result["problems"],
        "pytest_suite_seconds": result["suite_time_s"],
        "failed_tests": result["failed_tests"], "defect_guards": result["defect_guards"],
    }


def main():
    (ROOT / "reports").mkdir(exist_ok=True)
    results = {f"{b}-{s}": run(b, s) for b, s in RUNS}

    defects = {}
    for build in ("rc1", "rc2"):
        for suite in ("api", "db"):
            for d, entry in results[f"{build}-{suite}"]["defect_guards"].items():
                slot = defects.setdefault(d, {"tests": set(), "rc1_failed": 0, "rc2_failed": 0})
                slot["tests"].update(entry["tests"])
                slot[f"{build}_failed"] += entry["failed"]
    defect_tests = set().union(*(d["tests"] for d in defects.values()))
    rc1_failed = set(results["rc1-api"]["failed_tests"] + results["rc1-db"]["failed_tests"])
    rc2_failed = set(results["rc2-api"]["failed_tests"] + results["rc2-db"]["failed_tests"])
    checks = {
        "every_count_recounted_and_agrees": all(r["recount_agrees"] for r in results.values()),
        "rc2_api_and_db_all_pass": not rc2_failed,
        "rc1_failures_are_exactly_the_defect_guard_tests": rc1_failed == defect_tests,
        "every_defect_caught_on_rc1": sorted(defects) == [f"D{i}" for i in range(1, 7)]
        and all(d["rc1_failed"] > 0 for d in defects.values()),
    }
    ui = {b: recorded_ui(b) for b in ("rc1", "rc2")}
    if any(ui.values()):
        meta_path = ROOT / "reports" / "ui-run.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        ui_suite = {"status": "run", "ran_by": meta.get("ran_by", "not recorded"),
                    "date": meta.get("date", "not recorded"), "browser": meta.get("browser", "not recorded"),
                    "provenance_file": "reports/ui-run.json"}
        for build, r in ui.items():
            if r is None:
                ui_suite[build] = "not run"
                continue
            guard_of = {t: d for d, e in r["defect_guards"].items() for t in e["tests"]}
            ui_suite[build] = dict(r, failures_mapped_to_defects={t: guard_of.get(t, "NOT A DEFECT GUARD")
                                                                 for t in r["failed_tests"]})
        if ui["rc1"]:
            not_guards = [t for t, d in ui_suite["rc1"]["failures_mapped_to_defects"].items()
                          if d == "NOT A DEFECT GUARD"]
            checks["rc1_ui_failures_are_all_defect_guards"] = not not_guards
            caught = set(ui_suite["rc1"]["failures_mapped_to_defects"].values())
            ui_suite["defects_with_no_failing_ui_guard_on_rc1"] = [f"D{i}" for i in range(1, 7)
                                                                   if f"D{i}" not in caught]
        if ui["rc2"]:
            checks["rc2_ui_all_pass"] = ui["rc2"]["recount"]["failed"] == 0
        checks["every_count_recounted_and_agrees"] = checks["every_count_recounted_and_agrees"] and all(
            r["recount_agrees"] for r in ui.values() if r)
    else:
        ui_suite = "written, not run in this environment"
    proof = {
        "project": "Order Desk, a self-initiated QA portfolio project",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "made_by_command": "python tools/run_suites.py",
        "environment": {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
                        "os": f"{platform.system()} {platform.machine()}"},
        "runs": results,
        "defects": {d: {"caught_by": sorted(v["tests"]), "failed_on_rc1": v["rc1_failed"],
                        "failed_on_rc2": v["rc2_failed"]} for d, v in sorted(defects.items())},
        "checks": checks,
        "ui_suite": ui_suite,
        "ui_suite_note": "tests/ui (9 Playwright tests) needs a machine where Chromium can start, so "
                         "tools/run_suites.py never runs it; run with: ORDERDESK_BUILD=rc2 python -m pytest tests/ui",
        "sha256": {str(p.relative_to(ROOT)): sha256(p) for p in KEY_FILES},
    }
    (ROOT / "PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
    for name, ok in checks.items():
        print(f"  {'ok  ' if ok else 'FAIL'} {name}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())

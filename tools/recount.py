"""Recount a pytest run from its JUnit XML instead of trusting the summary line.

    python tools/recount.py reports/rc2-api.xml [--pytest-output reports/rc2-api.txt] [--json]

Every <testcase> is read and classed as passed, failed (a <failure> or <error>)
or skipped. The totals are then compared with two summaries: the counts pytest
wrote in the <testsuite> header, and (if given) the last line pytest printed.

Exit codes: 0 counts agree; 1 counts disagree; 2 zero tests ran or the file is unusable
(not well-formed, or it declares a document type or entities: such a file is refused unread).
A run with failing tests still exits 0 here: this tool checks that the report is
honest, the test run's own exit code says whether the tests passed.
"""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
import xml.parsers.expat


class UnsafeXml(ValueError):
    """The file declares a document type or an entity. It is refused, not parsed."""


def load_xml(xml_path):
    """Return the root element of a report that declares no document type and no entities.

    Those declarations are what an entity bomb or an external-entity read needs, and a JUnit
    report never carries one. The XML parser itself (expat) is told to stop at the first one,
    so nothing is expanded and the check holds in any encoding. Only then is the tree built.
    """
    with open(xml_path, "rb") as handle:
        data = handle.read()

    def refuse(*_args):
        raise UnsafeXml(f"{xml_path}: the file declares a document type or an entity; refused")

    guard = xml.parsers.expat.ParserCreate()
    guard.StartDoctypeDeclHandler = refuse
    guard.EntityDeclHandler = refuse
    guard.UnparsedEntityDeclHandler = refuse
    guard.ExternalEntityRefHandler = refuse
    try:
        guard.Parse(data, True)
    except xml.parsers.expat.ExpatError as err:
        raise ET.ParseError(str(err)) from None
    return ET.fromstring(data)


def recount(xml_path):
    root = load_xml(xml_path)
    suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
    cases, header = [], {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    suite_time = 0.0
    for suite in suites:
        for key in header:
            header[key] += int(suite.get(key, 0))
        suite_time += float(suite.get("time", 0))
        for case in suite.iter("testcase"):
            if case.find("failure") is not None or case.find("error") is not None:
                outcome = "failed"
            elif case.find("skipped") is not None:
                outcome = "skipped"
            else:
                outcome = "passed"
            defects = [p.get("value") for p in case.iter("property") if p.get("name") == "defect"]
            cases.append({"id": f"{case.get('classname')}::{case.get('name')}", "outcome": outcome,
                          "time": float(case.get("time", 0)), "defects": defects})
    counts = {k: sum(1 for c in cases if c["outcome"] == k) for k in ("passed", "failed", "skipped")}
    counts["total"] = len(cases)
    return cases, counts, header, suite_time


def parse_pytest_line(text):
    """Read '15 failed, 60 passed in 0.42s' (the last such line) into numbers."""
    lines = [l for l in text.splitlines() if re.search(r"\b(passed|failed|error|errors|skipped)\b.* in [\d.]+s", l)]
    if not lines:
        return None
    found = dict((word, int(num)) for num, word in re.findall(r"(\d+) (passed|failed|errors?|skipped)", lines[-1]))
    return {"passed": found.get("passed", 0),
            "failed": found.get("failed", 0) + found.get("error", 0) + found.get("errors", 0),
            "skipped": found.get("skipped", 0), "line": lines[-1].strip("= ").strip()}


def check(xml_path, pytest_output=None):
    cases, counts, header, suite_time = recount(xml_path)
    problems = []
    if counts["total"] == 0:
        problems.append("zero tests ran")
    header_view = {"total": header["tests"], "failed": header["failures"] + header["errors"],
                   "skipped": header["skipped"]}
    header_view["passed"] = header_view["total"] - header_view["failed"] - header_view["skipped"]
    for key in ("total", "passed", "failed", "skipped"):
        if header_view[key] != counts[key]:
            problems.append(f"junit header says {key}={header_view[key]}, recount says {counts[key]}")
    line = None
    if pytest_output:
        with open(pytest_output, encoding="utf-8") as fh:
            line = parse_pytest_line(fh.read())
        if line is None:
            problems.append("no pytest summary line found in the output")
        else:
            for key in ("passed", "failed", "skipped"):
                if line[key] != counts[key]:
                    problems.append(f"pytest line says {key}={line[key]}, recount says {counts[key]}")
    defects = {}
    for case in cases:
        for d in case["defects"]:
            entry = defects.setdefault(d, {"tests": [], "passed": 0, "failed": 0, "skipped": 0})
            entry["tests"].append(case["id"])
            entry[case["outcome"]] += 1
    return {"file": xml_path, "counts": counts, "junit_header": header_view,
            "pytest_line": line["line"] if line else None, "suite_time_s": round(suite_time, 3),
            "sum_case_time_s": round(sum(c["time"] for c in cases), 3),
            "defect_guards": dict(sorted(defects.items())),
            "failed_tests": [c["id"] for c in cases if c["outcome"] == "failed"],
            "agrees": not problems, "problems": problems}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("xml")
    ap.add_argument("--pytest-output", help="a file holding what pytest printed")
    ap.add_argument("--json", action="store_true", help="print the result as JSON")
    args = ap.parse_args(argv)
    try:
        result = check(args.xml, args.pytest_output)
    except (OSError, ET.ParseError, UnsafeXml) as err:
        print(f"recount: cannot read {args.xml}: {err}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        c, h = result["counts"], result["junit_header"]
        print(f"recount of {result['file']}")
        print(f"  testcases read : {c['total']}")
        print(f"  passed {c['passed']}, failed {c['failed']}, skipped {c['skipped']}")
        print(f"  junit header   : total {h['total']}, passed {h['passed']}, failed {h['failed']}, skipped {h['skipped']}")
        if result["pytest_line"]:
            print(f"  pytest printed : {result['pytest_line']}")
        for d, e in result["defect_guards"].items():
            print(f"  {d}: {len(e['tests'])} guard test(s), {e['failed']} failed, {e['passed']} passed, {e['skipped']} skipped")
        print("  RESULT: counts agree" if result["agrees"] else "  RESULT: COUNTS DISAGREE")
        for p in result["problems"]:
            print(f"    - {p}")
    if result["counts"]["total"] == 0:
        return 2
    return 0 if result["agrees"] else 1


if __name__ == "__main__":
    sys.exit(main())

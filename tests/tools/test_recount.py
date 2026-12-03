"""The recount must catch a report that lies (TC-43 to TC-45)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import recount  # noqa: E402

CASES = """
  <testcase classname="tests.api.test_a" name="test_ok" time="0.01"/>
  <testcase classname="tests.api.test_a" name="test_bad" time="0.02"><failure message="assert 1 == 2"/></testcase>
  <testcase classname="tests.api.test_a" name="test_skip" time="0"><skipped message="no"/></testcase>
  <testcase classname="tests.api.test_a" name="test_guard" time="0.01">
    <properties><property name="defect" value="D4"/></properties><error message="boom"/></testcase>
"""


def junit(tmp_path, tests, failures, errors, skipped, cases=CASES):
    path = tmp_path / "run.xml"
    path.write_text(f'<?xml version="1.0"?><testsuites><testsuite name="pytest" tests="{tests}" '
                    f'failures="{failures}" errors="{errors}" skipped="{skipped}" time="0.1">'
                    f"{cases}</testsuite></testsuites>")
    return str(path)


def test_honest_report_agrees_and_exits_0(tmp_path):
    """TC-43"""
    path = junit(tmp_path, 4, 1, 1, 1)
    result = recount.check(path)
    assert result["counts"] == {"passed": 1, "failed": 2, "skipped": 1, "total": 4}
    assert result["agrees"] is True
    assert result["defect_guards"]["D4"]["failed"] == 1
    assert recount.main([path]) == 0


def test_header_that_overstates_passes_is_caught(tmp_path):
    """TC-44: the header claims 6 tests and no failures; only 4 cases exist, 2 failed."""
    path = junit(tmp_path, 6, 0, 0, 1)
    result = recount.check(path)
    assert not result["agrees"]
    assert any("total=6" in p for p in result["problems"])
    assert recount.main([path]) == 1


def test_pytest_line_that_disagrees_is_caught(tmp_path):
    """TC-44"""
    path = junit(tmp_path, 4, 1, 1, 1)
    out = tmp_path / "out.txt"
    out.write_text("....\n====== 4 passed in 0.10s ======\n")
    assert recount.main([path, "--pytest-output", str(out)]) == 1
    out.write_text("..\n====== 2 failed, 1 passed, 1 skipped in 0.10s ======\n")
    assert recount.main([path, "--pytest-output", str(out)]) == 0


@pytest.mark.parametrize("body", ["", "<testcase"])
def test_zero_tests_or_broken_file_exits_2(tmp_path, body):
    """TC-45: an empty run is not a green run."""
    path = junit(tmp_path, 0, 0, 0, 0, cases=body)
    assert recount.main([path]) == 2


HOSTILE = ('<?xml version="1.0"?>\n<!DOCTYPE testsuite [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">]>\n'
           '<testsuite tests="1" failures="0" errors="0" skipped="0"><testcase classname="t" name="&b;"/></testsuite>\n')


def test_report_that_declares_a_doctype_or_entities_is_refused(tmp_path):
    """TC-46: a report shaped like an entity bomb or an external-entity read is refused before any of it is expanded."""
    path = tmp_path / "hostile.xml"
    path.write_text(HOSTILE, encoding="utf-8")
    with pytest.raises(recount.UnsafeXml):
        recount.load_xml(str(path))
    assert recount.main([str(path)]) == 2
    import report
    with pytest.raises(recount.UnsafeXml):
        report.build_html(str(path), "hostile report")
    # the same text in UTF-16 is refused too: the check is made by the XML parser, not by searching the bytes
    wide = tmp_path / "hostile-utf16.xml"
    wide.write_bytes(HOSTILE.replace('<?xml version="1.0"?>', '<?xml version="1.0" encoding="UTF-16"?>').encode("utf-16"))
    with pytest.raises(recount.UnsafeXml):
        recount.load_xml(str(wide))

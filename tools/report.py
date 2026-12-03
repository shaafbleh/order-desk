"""Turn a pytest JUnit XML file into one self-contained HTML page.

    python tools/report.py reports/rc2-api.xml reports/rc2-api.html --title "rc2, API suite"

The counts on the page come from tools/recount.py, not from the XML header.
"""
import argparse
import sys
from datetime import datetime, timezone
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from recount import check, load_xml  # noqa: E402

STYLE = """
:root { --bg:#fff; --fg:#1d2733; --muted:#5b6b7c; --line:#d5dde6; --pass:#1f7a3a; --fail:#b3261e; --skip:#8a6d00; }
@media (prefers-color-scheme: dark) { :root { --bg:#14191f; --fg:#e4e9ef; --muted:#9fb0c2; --line:#2c3642;
  --pass:#5cc27a; --fail:#ff8a80; --skip:#e0c050; } }
body { background:var(--bg); color:var(--fg); font:14px/1.45 system-ui, sans-serif; margin:0; padding:1.2rem 1rem; }
main { max-width: 64rem; margin: 0 auto; } h1 { font-size:1.3rem; margin:0 0 .2rem; }
.meta { color:var(--muted); margin-bottom:1rem; }
.tiles { display:flex; flex-wrap:wrap; gap:.8rem; margin-bottom:1rem; }
.tile { border:1px solid var(--line); border-radius:.4rem; padding:.5rem .9rem; min-width:6rem; }
.tile b { display:block; font-size:1.5rem; font-variant-numeric:tabular-nums; }
.passed { color:var(--pass); } .failed { color:var(--fail); } .skipped { color:var(--skip); }
.wrap { overflow-x:auto; } table { border-collapse:collapse; width:100%; }
th, td { text-align:left; padding:.35rem .5rem; border-bottom:1px solid var(--line); vertical-align:top; }
td.num { text-align:right; font-variant-numeric:tabular-nums; } code { font-size:.85em; word-break:break-all; }
pre { white-space:pre-wrap; margin:.3rem 0 0; font-size:.8rem; color:var(--muted); }
"""


def failure_text(case):
    node = case.find("failure")
    if node is None:
        node = case.find("error")
    if node is None:
        return ""
    return (node.get("message") or node.text or "").strip()[:400]


def build_html(xml_path, title, pytest_output=None):
    result = check(xml_path, pytest_output)
    c = result["counts"]
    root = load_xml(xml_path)          # the same guarded reader the recount uses: no document type, no entities
    rows = []
    for case in root.iter("testcase"):
        cid = f"{case.get('classname')}::{case.get('name')}"
        if case.find("failure") is not None or case.find("error") is not None:
            outcome = "failed"
        elif case.find("skipped") is not None:
            outcome = "skipped"
        else:
            outcome = "passed"
        defects = ", ".join(p.get("value") for p in case.iter("property") if p.get("name") == "defect")
        detail = failure_text(case)
        rows.append(
            f"<tr><td class='{outcome}'>{outcome}</td><td><code>{escape(cid)}</code>"
            + (f"<pre>{escape(detail)}</pre>" if detail else "")
            + f"</td><td>{escape(defects)}</td><td class='num'>{float(case.get('time', 0)):.3f}</td></tr>")
    verdict = ("Recount agrees with the JUnit header" + (" and the pytest summary line." if result["pytest_line"] else ".")
               if result["agrees"] else "Recount DISAGREES: " + "; ".join(result["problems"]))
    made = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title><style>{STYLE}</style></head>
<body><main>
<h1>{escape(title)}</h1>
<div class="meta">Source: <code>{escape(Path(xml_path).name)}</code> &middot; report made {made}
 &middot; suite time {result['suite_time_s']:.2f} s</div>
<div class="tiles">
 <div class="tile">tests<b>{c['total']}</b></div>
 <div class="tile passed">passed<b>{c['passed']}</b></div>
 <div class="tile failed">failed<b>{c['failed']}</b></div>
 <div class="tile skipped">skipped<b>{c['skipped']}</b></div>
</div>
<p>{escape(verdict)}</p>
<div class="wrap"><table>
<thead><tr><th>Outcome</th><th>Test</th><th>Guards defect</th><th>Seconds</th></tr></thead>
<tbody>
{chr(10).join(rows)}
</tbody></table></div>
</main></body></html>
"""


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("xml")
    ap.add_argument("html")
    ap.add_argument("--title", default="Test report")
    ap.add_argument("--pytest-output")
    args = ap.parse_args(argv)
    Path(args.html).write_text(build_html(args.xml, args.title, args.pytest_output), encoding="utf-8")
    print(f"wrote {args.html}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

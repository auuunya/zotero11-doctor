#!/usr/bin/env python3
"""Acceptance tests: broken fixture hits known faults, clean fixture has zero
findings, legacy wildcard is critical, .xpi input works, JSON parses."""
import json, subprocess, sys, zipfile
from pathlib import Path
HERE = Path(__file__).parent

def run(target, *args):
    r = subprocess.run([sys.executable, str(HERE/"zotero11_doctor.py"), str(target), *args],
                       capture_output=True, text=True)
    return r.returncode, r.stdout

def rules(target):
    code, out = run(target, "--format", "json")
    return code, [f["rule"] for f in json.loads(out)["findings"]]

fails = []
def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond: fails.append(name)

code, r = rules(HERE/"fixtures/broken-plugin")
check("broken: exit 1", code == 1)
for want in ["ZD001","ZD003","ZD005","ZD006","ZD007","ZD009","ZD010","ZD017"]:
    check(f"broken: hits {want}", want in r)

code, r = rules(HERE/"fixtures/clean-plugin")
check("clean: exit 0", code == 0)
check("clean: zero findings (no false positives)", r == [])

code, r = rules(HERE/"fixtures/legacy-plugin")
check("legacy: wildcard strict_max_version critical", "ZD001" in r)
check("legacy: hits ZD004/ZD011/ZD015/ZD016", all(x in r for x in ["ZD004","ZD011","ZD015","ZD016"]))

xpi = Path("/tmp/zotero11-doctor-test.xpi")
src = HERE/"fixtures/broken-plugin"
with zipfile.ZipFile(xpi, "w") as z:
    for f in src.rglob("*"):
        if f.is_file(): z.write(f, f.relative_to(src))
code, r = rules(xpi)
check("xpi: same faults found inside .xpi", code == 1 and "ZD001" in r and "ZD005" in r)

code, out = run(HERE/"fixtures/broken-plugin")
check("markdown: sorted critical first", out.index("CRITICAL") < out.index("HIGH") < out.index("MEDIUM"))

print(f"\n{len(fails)} failure(s)")
sys.exit(1 if fails else 0)

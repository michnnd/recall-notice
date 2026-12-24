"""Is Meko really the source? Copy the project without any record, and rebuild the recall notice from Meko.

Needs a local Meko that holds the run (python3 -m recall restore third). Run with: python3 tests/check_meko_alone.py [first|third]
The copy has no runs/, no results/ and no page. What it prints must equal the notice computed from the recorded files here.
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from recall.notice import as_text, explain, notice

name = sys.argv[1] if len(sys.argv) > 1 else "third"
with tempfile.TemporaryDirectory() as t:
    copy = Path(t) / "copy"
    shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns("runs", "results", "site", "video", "deck", ".git", "__pycache__"))
    left = [p for p in copy.rglob("*") if p.suffix in (".json", ".jsonl")]
    ask = lambda *a: subprocess.run([sys.executable, "-m", "recall", *a], cwd=copy, capture_output=True, text=True, timeout=300)
    got, one = ask("notice", name), ask("explain", name, "A-503")
d = json.loads((ROOT / f"runs/meko/{name}.json").read_text())
same = got.stdout.strip() == as_text(notice(d["run"], d["audit"])).strip()
lines = lambda s: [x for x in s.strip().splitlines() if "onversation" not in x and "Meko call" not in x]  # ids differ in a restored run
same_one = lines(one.stdout) == lines(explain(d["run"], d["audit"], "A-503"))
print(f"record files in the copy: {len(left)}")
print("notice rebuilt from Meko alone:", "identical" if same else "DIFFERENT")
print("A-503 explained from Meko alone:", "identical" if same_one else "DIFFERENT")
print(got.stderr + one.stderr, end="")
sys.exit(not (same and same_one and not left))

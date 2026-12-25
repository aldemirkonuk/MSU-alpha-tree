#!/usr/bin/env python3
"""Run every vision test in parallel processes; the same tests as `pytest tests/vision`, in less wall time.

  python tools/vision/run_tests.py [--jobs 6] [--tests tests/vision]

Collects the test ids once, deals them out by the time each took in the last run (kept in the system's temporary folder; a
new test counts as one second), longest first to the process with the least work, and checks at the end that the number of tests that reported a result equals the number collected. Any failure, error or missing test exits with 1.
"""
import argparse, json, os, re, subprocess, sys, tempfile, time

ap = argparse.ArgumentParser(); ap.add_argument("--jobs", type=int, default=6); ap.add_argument("--tests", default="tests/vision")
a = ap.parse_args()
env = dict(os.environ, PYTHONPATH="src", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", VECLIB_MAXIMUM_THREADS="1")
t0 = time.time()
col = subprocess.run([sys.executable, "-m", "pytest", a.tests, "--collect-only", "-q"], env=env, capture_output=True, text=True)
ids = [l for l in col.stdout.splitlines() if "::" in l and not l.startswith(("ERROR", "FAILED", " "))]
if col.returncode or not ids:
    sys.exit(col.stdout[-3000:] + col.stderr[-3000:])
cache = os.path.join(tempfile.gettempdir(), "vision_test_seconds.json")
try:
    took = json.load(open(cache))
except (OSError, ValueError):
    took = {}
parts, load = [[] for _ in range(a.jobs)], [0.0] * a.jobs
for i in sorted(ids, key=lambda i: -took.get(i, 1.0)):
    j = load.index(min(load)); parts[j].append(i); load[j] += took.get(i, 1.0)
runs = []
for part in parts:
    if not part:
        continue
    arg = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False); arg.write("\n".join(part)); arg.close()
    out = tempfile.NamedTemporaryFile("w+", suffix=".log", delete=False)
    runs.append((subprocess.Popen([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--durations=0", "-vv", "@" + arg.name], env=env, stdout=out, stderr=subprocess.STDOUT), out, arg.name, len(part)))
bad, seen = 0, 0
for p, out, arg, n in runs:
    p.wait(); out.seek(0); text = out.read(); out.close()
    last = [l for l in text.splitlines() if re.search(r"\d+ (passed|failed|error|skipped)", l)][-1:] or ["no summary line"]
    seen += sum(int(m) for m in re.findall(r"(\d+) (?:passed|failed|skipped|xfailed|xpassed|errors?)", last[0]))
    print(f"part of {n}: {last[0].strip('= ')}")
    now = {}
    for sec, name in re.findall(r"^(\d+\.\d+)s (?:call|setup|teardown)\s+(\S.*)$", text, re.M):
        now[name] = now.get(name, 0.0) + float(sec)
    took.update({i: round(now.get(i, 0.0), 2) for i in ids if i in now})
    if p.returncode:
        bad = 1; print(text[-6000:])
    os.unlink(arg); os.unlink(out.name)
json.dump({i: took[i] for i in ids if i in took}, open(cache, "w"))
print(f"collected {len(ids)}, reported {seen}, {time.time() - t0:.0f} s")
sys.exit(1 if bad or seen != len(ids) else 0)

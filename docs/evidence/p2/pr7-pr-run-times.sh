#!/usr/bin/env bash
# P2-AC-06: median duration of the pull-request pipeline (`pr.yml`), measured from GitHub's run data.
# Run from the repository root in WSL with an authenticated `gh`:
#   bash docs/evidence/p2/pr7-pr-run-times.sh > docs/evidence/p2/pr7-pr-run-times.txt
# Only the fields below are requested, so the output holds no commit author name or email.
set -euo pipefail

FIELDS=databaseId,number,event,status,conclusion,createdAt,startedAt,updatedAt,headBranch,headSha,displayTitle
# Deliberately red drill runs (not pipeline failures): PR #16 Gitleaks drill, PR #17 INC-001 red commit.
DRILL_RUNS="48423321003 48434702978"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

echo "# P2-AC-06: pull-request pipeline duration"
echo "# Captured: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo
echo "## 1. Commands"
echo
echo "gh run list --workflow pr.yml --limit 200 --json $FIELDS"
echo "gh api repos/{owner}/{repo}/actions/runs/<id> --jq '[.id, .run_attempt, .run_started_at, .updated_at] | @tsv'   # per run"
echo "python3 -I (the median script at the end of docs/evidence/p2/pr7-pr-run-times.sh)"
echo
gh run list --workflow pr.yml --limit 200 --json "$FIELDS" > "$tmp/runs.json"

echo "## 2. Raw output of gh run list (every run of pr.yml)"
echo
jq . "$tmp/runs.json"
echo

echo "## 3. Raw output of gh api per run (run id, attempt, run_started_at, updated_at)"
echo
for id in $(jq -r '.[].databaseId' "$tmp/runs.json"); do
  gh api "repos/{owner}/{repo}/actions/runs/$id" \
    --jq '[.id, .run_attempt, .run_started_at, .updated_at] | @tsv'
done | tee "$tmp/attempts.tsv"
echo

echo "## 4. Selection and median (computed by the Python code below, not by hand)"
echo
DRILL_RUNS="$DRILL_RUNS" python3 -I - "$tmp/runs.json" "$tmp/attempts.tsv" <<'PY'
import json, os, statistics, sys
from datetime import datetime

runs = json.load(open(sys.argv[1]))
attempts = {int(l.split("\t")[0]): int(l.split("\t")[1]) for l in open(sys.argv[2]) if l.strip()}
drill = {int(x) for x in os.environ["DRILL_RUNS"].split()}
why_drill = {
    48423321003: "red on purpose: Gitleaks drill, PR #16, fake AWS key (P2-AC-01)",
    48434702978: "red on purpose: INC-001 drill, PR #17, vulnerable base image (P2-AC-02)",
}

def ts(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")

def mmss(sec):
    return f"{int(sec) // 60} min {int(sec) % 60:02d} s"

used, excluded = [], []
for r in sorted(runs, key=lambda r: r["number"]):
    rid = r["databaseId"]
    dur = (ts(r["updatedAt"]) - ts(r["startedAt"])).total_seconds()
    row = (r["number"], rid, r["headBranch"], r["headSha"][:7], r["conclusion"], dur)
    if r["event"] != "pull_request":
        excluded.append(row + (f"event {r['event']}, not pull_request",))
    elif r["status"] != "completed":
        excluded.append(row + ("not completed",))
    elif rid in drill:
        excluded.append(row + (why_drill.get(rid, "red on purpose: drill run"),))
    elif r["conclusion"] == "cancelled":
        excluded.append(row + ("cancelled by a newer push (concurrency, cancel-in-progress)",))
    elif r["conclusion"] != "success":
        excluded.append(row + (f"conclusion {r['conclusion']}",))
    elif attempts.get(rid) != 1:
        excluded.append(row + (f"re-run (attempt {attempts.get(rid)}), start time is the last attempt's",))
    else:
        used.append(row)

print("Duration = updatedAt - startedAt of the run: wall clock from the run's start to its end.")
print("Every run is attempt 1 (section 3), so startedAt is the original start, not a re-run's.")
print()
print("Runs used:")
print(f"{'#':>3}  {'run id':<12} {'branch':<40} {'sha':<8} {'duration':>12}")
for n, rid, br, sha, concl, dur in used:
    print(f"{n:>3}  {rid:<12} {br:<40} {sha:<8} {mmss(dur):>12}")
print()
print("Runs excluded:")
for n, rid, br, sha, concl, dur, why in excluded:
    print(f"{n:>3}  {rid:<12} {br:<40} {sha:<8} {concl:<10} {mmss(dur):>12}  {why}")
print()

def summary(label, rows):
    d = [r[5] for r in rows]
    print(f"{label}: n={len(d)}, median {mmss(statistics.median(d))} ({statistics.median(d):.0f} s), "
          f"min {mmss(min(d))}, max {mmss(max(d))}")

summary("All runs used", used)
# The pipeline grew during Phase 2: PR 1 (runs 1-2) had lint, test and build; PR 2 (runs 3-4) added
# the four scan jobs; from PR 3 (run 5) the build job also scans the images and writes SBOMs.
summary("Current pipeline only (run 5 onwards, image scan and SBOMs in build)", [r for r in used if r[0] >= 5])
target = 600
med = statistics.median(r[5] for r in used)
print()
print(f"Target (spec P2-AC-06): under 10 min. Result: {'PASS' if med < target else 'ABOVE TARGET'} "
      f"(median {mmss(med)}).")
if len(used) < 5:
    print("WARNING: fewer than 5 runs used.")
PY

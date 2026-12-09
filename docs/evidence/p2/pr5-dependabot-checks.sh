#!/usr/bin/env bash
# Phase 2 PR 5: local checks of .github/dependabot.yml (run from WSL, in the repository root).
# What only GitHub can check (the schema, the ecosystems' behaviour) is listed in the PR and in
# ADR 0017. This script checks what can be checked here:
#   1. the file is valid YAML with the expected shape;
#   2. every directory exists and holds the manifest of its ecosystem;
#   3. every manifest in the repository is covered by an entry;
#   4. every ignore rule names a dependency that really appears in that ecosystem's files;
#   5. labels and commit prefixes;
#   6. `make check-pins` accepts an action line in the format Dependabot writes, and still refuses
#      a tag-only pin.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

echo "== 1-5. dependabot.yml structure, directories, coverage, ignore rules, labels"
python3 - <<'PY'
import glob, os, re, sys
import yaml

cfg = yaml.safe_load(open(".github/dependabot.yml"))
fail = []
def check(ok, msg):
    print(("  ok    " if ok else "  FAIL  ") + msg)
    if not ok:
        fail.append(msg)

check(cfg.get("version") == 2, "version: 2")
updates = cfg["updates"]
print(f"  {len(updates)} entries: " + ", ".join(u["package-ecosystem"] for u in updates))

manifests = {
    "uv": ["pyproject.toml", "uv.lock"],
    "npm": ["package.json", "package-lock.json"],
    "docker": ["Dockerfile"],
    "docker-compose": ["docker-compose.yml"],
}
covered = {}
for u in updates:
    eco = u["package-ecosystem"]
    dirs = u.get("directories") or [u["directory"]]
    check(u["schedule"]["interval"] == "weekly", f"{eco}: weekly schedule")
    check(u.get("open-pull-requests-limit", 5) <= 2, f"{eco}: open-pull-requests-limit {u.get('open-pull-requests-limit')}")
    check("groups" in u and all(g.get("patterns") == ["*"] for g in u["groups"].values()),
          f"{eco}: one group with pattern * ({', '.join(u['groups'])})")
    check(u.get("cooldown", {}).get("default-days") == 7, f"{eco}: cooldown 7 days")
    check(u["labels"][0] == "dependencies" and len(u["labels"]) == 2, f"{eco}: labels {u['labels']}")
    prefix = u["commit-message"]["prefix"]
    want = "ci" if eco == "github-actions" else "chore"
    check(prefix == want and u["commit-message"].get("include") == "scope",
          f"{eco}: commit prefix '{prefix}' with scope -> '{prefix}(deps): ...'")
    for d in dirs:
        path = "." + d
        if eco == "github-actions":
            wf = glob.glob(".github/workflows/*.yml")
            check(d == "/" and len(wf) > 0, f"{eco}: directory / has {len(wf)} workflows ({', '.join(sorted(os.path.basename(w) for w in wf))})")
            continue
        for m in manifests[eco]:
            check(os.path.isfile(os.path.join(path, m)), f"{eco}: {d}/{m} exists")
        covered.setdefault(eco, set()).add(os.path.normpath(path))

# 3. every manifest in the repository is covered by some entry
skip = re.compile(r"(^|/)(node_modules|\.git|\.venv|\.next|reports)(/|$)")
for eco, names in manifests.items():
    for name in names[:1]:
        for f in glob.glob(f"**/{name}", recursive=True):
            if skip.search(f):
                continue
            d = os.path.normpath(os.path.dirname(f) or ".")
            check(d in covered.get(eco, set()), f"coverage: {f} is in the {eco} entry")

# 4. ignore rules name real dependencies
def text(*paths):
    return "\n".join(open(p).read() for p in paths)
sources = {
    "uv": text("apps/api/pyproject.toml"),
    "npm": text("apps/web/package.json"),
    "docker": text("apps/api/Dockerfile", "apps/worker/Dockerfile", "apps/web/Dockerfile"),
    "docker-compose": text("deploy/local/docker-compose.yml"),
}
for u in updates:
    eco = u["package-ecosystem"]
    for rule in u.get("ignore", []):
        name = rule["dependency-name"]
        if eco in ("docker", "docker-compose"):
            pat = re.escape(name.lstrip("*")).replace("/", "/")
            found = re.search(rf"(FROM|image:)\s+\S*{pat}:", sources[eco]) is not None
        else:
            found = f'"{name}' in sources[eco]
        check(found, f"{eco}: ignore '{name}' matches a dependency in the repository")

print("  RESULT: " + ("FAILED" if fail else "all checks passed"))
sys.exit(1 if fail else 0)
PY

echo
echo "== 6. make check-pins on a workflow written the way Dependabot updates it"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/.github/scripts" "$tmp/.github/workflows"
cp .github/scripts/check-pins.sh "$tmp/.github/scripts/"
# Dependabot replaces the SHA and the version in the comment and keeps the rest of the line.
# (A made-up SHA: only the format matters to check-pins.)
cat > "$tmp/.github/workflows/after-dependabot.yml" <<'YML'
name: after-dependabot
on: pull_request
permissions:
  contents: read
jobs:
  x:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@0123456789abcdef0123456789abcdef01234567  # v7.0.2
      - uses: actions/cache/restore@89abcdef0123456789abcdef0123456789abcdef  # v6.2.0
YML
echo "-- Dependabot format (SHA + version comment), expected: OK"
bash "$tmp/.github/scripts/check-pins.sh"
echo "-- the same line with a tag instead of a SHA, expected: FAILED"
sed -i 's/@0123456789abcdef0123456789abcdef01234567  # v7.0.2/@v7.0.2/' "$tmp/.github/workflows/after-dependabot.yml"
if bash "$tmp/.github/scripts/check-pins.sh"; then
  echo "UNEXPECTED: a tag-only pin was accepted"; exit 1
else
  echo "-- refused as expected"
fi

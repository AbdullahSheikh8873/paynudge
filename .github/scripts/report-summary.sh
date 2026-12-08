#!/usr/bin/env bash
# Append scan reports to the GitHub Actions job summary (ADR 0015, decision D7).
# Usage: report-summary.sh "<title>" <report.txt>...
# Missing files are noted, not fatal: the scan step's own exit code decides pass or fail.
set -euo pipefail

title="$1"
shift
summary="${GITHUB_STEP_SUMMARY:-/dev/stdout}"

{
  echo "### ${title}"
  for file in "$@"; do
    echo
    echo "**${file}**"
    if [[ -s $file ]]; then
      echo '```text'
      # Keep the summary readable; the full report is in the job's artifact.
      head -n 200 "$file"
      echo '```'
    else
      echo "_No report written (the step failed before the scan, or found nothing to print)._"
    fi
  done
} >>"$summary"

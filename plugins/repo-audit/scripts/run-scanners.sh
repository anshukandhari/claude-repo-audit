#!/usr/bin/env bash
# Runs the non-AI scanners and writes their output to .repo-audit/scans/.
# A tool that is not installed is SKIPPED; a tool that errors is FAILED (see its .log file).
# The script never stops halfway; it exits 2 at the end if any tool FAILED.
# Run from anywhere inside the repo:
#     bash <plugin>/scripts/run-scanners.sh   (from inside the repo or audit worktree)
#
# Install (pick what fits your machine):
#   macOS:  brew install gitleaks osv-scanner semgrep actionlint trivy && pipx install zizmor checkov
#   Linux:  pipx install semgrep zizmor checkov ; gitleaks, osv-scanner, trivy, actionlint from their GitHub releases
#   Scorecard numbers: scc (or cloc) and `pipx install lizard`
#   jscpd:  needs Node.js (runs through npx, nothing to install)
# Semgrep downloads its rules from semgrep.dev, so it needs internet access.

set -u
cd "$(git rev-parse --show-toplevel)" || { echo "Run this inside the git repo"; exit 1; }

OUT=".repo-audit/scans"
mkdir -p "$OUT"
rm -f "$OUT/LAST_RUN"
: > "$OUT/summary.txt"

have() { command -v "$1" >/dev/null 2>&1; }
note() { echo "$1" | tee -a "$OUT/summary.txt"; }

# run NAME OUTPUT_PATH command...   (stdout of the command is discarded; stderr goes to NAME.log)
run() {
  local name="$1" result="$2"; shift 2
  "$@" >/dev/null 2>"$OUT/$name.log"
  if [ -s "$result" ] || [ -d "$result" ]; then note "OK      $name -> $result"
  else note "FAILED  $name (see $OUT/$name.log)"; fi
}
# runout NAME OUTPUT_FILE command...  (stdout of the command IS the report)
runout() {
  local name="$1" result="$2"; shift 2
  "$@" >"$result" 2>"$OUT/$name.log"
  if [ -s "$result" ]; then note "OK      $name -> $result"
  else note "FAILED  $name (see $OUT/$name.log)"; fi
}

# 1. Secrets in the full git history (values are redacted in the report)
if have gitleaks; then
  if gitleaks git --help >/dev/null 2>&1; then
    run gitleaks "$OUT/gitleaks.json" gitleaks git . --redact --report-format json --report-path "$OUT/gitleaks.json"
  else
    run gitleaks "$OUT/gitleaks.json" gitleaks detect --source . --redact --report-format json --report-path "$OUT/gitleaks.json"
  fi
else note "SKIPPED gitleaks (not installed)"; fi

# 2. Known-vulnerable dependencies
if have osv-scanner; then
  if osv-scanner scan --help >/dev/null 2>&1; then
    run osv-scanner "$OUT/osv.json" osv-scanner scan source -r --format json --output "$OUT/osv.json" .
  else
    run osv-scanner "$OUT/osv.json" osv-scanner -r --format json --output "$OUT/osv.json" .
  fi
else note "SKIPPED osv-scanner (not installed)"; fi

# 3. Vulnerabilities, misconfigurations and secrets in files (Dockerfiles, IaC, manifests)
if have trivy; then
  run trivy "$OUT/trivy.json" trivy fs --scanners vuln,misconfig,secret,license --format json --output "$OUT/trivy.json" .
else note "SKIPPED trivy (not installed)"; fi

# 4. Static analysis (security and bug patterns, all common languages)
if have semgrep; then
  run semgrep "$OUT/semgrep.json" semgrep scan --config p/default --metrics off --json --output "$OUT/semgrep.json" .
else note "SKIPPED semgrep (not installed)"; fi

# 5. Copy-paste duplication
if have npx; then
  run jscpd "$OUT/jscpd/jscpd-report.json" npx --yes jscpd . --min-tokens 60 --reporters json --output "$OUT/jscpd" \
    --ignore "**/node_modules/**,**/dist/**,**/build/**,**/.venv/**,**/venv/**,**/vendor/**,**/*.min.js,**/migrations/**,**/.repo-audit/**,**/.claude/**"
else note "SKIPPED jscpd (needs Node.js / npx)"; fi

# 6. GitHub Actions workflows
if [ -d .github/workflows ]; then
  if have actionlint; then
    actionlint > "$OUT/actionlint.txt" 2>"$OUT/actionlint.log"; rc=$?
    # exit 0 = no problems, 1 = problems found (both are a completed run); anything else = it broke
    if [ "$rc" -le 1 ]; then note "OK      actionlint -> $OUT/actionlint.txt (empty file = no problems)"
    else note "FAILED  actionlint (see $OUT/actionlint.log)"; fi
  else note "SKIPPED actionlint (not installed)"; fi
  if have zizmor; then
    runout zizmor "$OUT/zizmor.json" zizmor --offline --format json .github/workflows
  else note "SKIPPED zizmor (not installed)"; fi
fi

# 7. Infrastructure as code (Terraform, Kubernetes, Dockerfiles, CloudFormation)
if have checkov; then
  runout checkov "$OUT/checkov.json" checkov -d . --quiet -o json
else note "SKIPPED checkov (not installed)"; fi

# 8. Size and complexity (numbers for the scorecard)
if have scc; then
  runout scc "$OUT/scc.json" scc --format json --exclude-dir node_modules,dist,build,vendor,.venv,venv,.repo-audit,.claude .
elif have cloc; then
  runout cloc "$OUT/cloc.json" cloc --json --quiet --exclude-dir=node_modules,dist,build,vendor,.venv,venv,.repo-audit,.claude .
else note "SKIPPED scc/cloc (not installed)"; fi
if have lizard; then
  runout lizard "$OUT/lizard.csv" lizard --csv -x "*/node_modules/*" -x "*/dist/*" -x "*/build/*" -x "*/vendor/*" -x "*/.venv/*" -x "*/venv/*" .
else note "SKIPPED lizard (not installed)"; fi
runout git-size "$OUT/git-size.txt" git count-objects -vH

ok=$(grep -c '^OK' "$OUT/summary.txt"); failed=$(grep -c '^FAILED' "$OUT/summary.txt"); skipped=$(grep -c '^SKIPPED' "$OUT/summary.txt")
echo
note "TOTAL   ok=$ok failed=$failed skipped=$skipped"
echo "Summary: $OUT/summary.txt"
echo "Reminder: .repo-audit/ is never committed (scanner output can contain secrets)."
# LAST_RUN is written only when nothing failed, so a broken run is never mistaken for a fresh one.
if [ "$failed" -gt 0 ]; then exit 2; fi
date +%Y-%m-%d > "$OUT/LAST_RUN"

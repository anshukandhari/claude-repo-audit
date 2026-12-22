#!/usr/bin/env bash
# Runs the non-AI scanners and writes their output to .repo-audit/scans/.
# A tool that is not installed is SKIPPED; a tool that errors is FAILED (see its .log file).
# The script never stops halfway; it exits 2 at the end if any tool FAILED.
# Run from anywhere inside the repo:
#     bash <plugin>/scripts/run-scanners.sh [--missing]   (from inside the repo or audit worktree)
# The tools run in parallel (each writes its own status line; the summary is assembled after all have finished).
# --missing: run only the tools that did not end OK in the previous run; earlier good results are kept.
#
# Install (pick what fits your machine):
#   macOS:  brew install gitleaks osv-scanner semgrep actionlint trivy && pipx install zizmor checkov
#   Linux:  pipx install semgrep zizmor checkov ; gitleaks, osv-scanner, trivy, actionlint from their GitHub releases
#   Scorecard numbers: scc (or cloc) and `pipx install lizard`
#   jscpd:  needs Node.js (runs through npx, nothing to install)
# Semgrep downloads its rules from semgrep.dev, so it needs internet access.

set -u
MISSING=0
for a in "$@"; do
  case "$a" in
    --missing) MISSING=1 ;;
    *) echo "Usage: run-scanners.sh [--missing]"; exit 1 ;;
  esac
done
cd "$(git rev-parse --show-toplevel)" || { echo "Run this inside the git repo"; exit 1; }

OUT=".repo-audit/scans"
ST="$OUT/.status"
mkdir -p "$OUT"
OLD=""
if [ "$MISSING" = 1 ] && [ -f "$OUT/summary.txt" ]; then OLD=$(cat "$OUT/summary.txt"); fi
rm -f "$OUT/LAST_RUN"
rm -rf "$ST"; mkdir -p "$ST"

have() { command -v "$1" >/dev/null 2>&1; }
say() { printf '%s\n' "$2" > "$ST/$1"; }            # say TOOL LINE
skip() { say "$1" "SKIPPED $2"; }                   # skip TOOL TEXT

# want TOOL: 0 = run it now. With --missing, a tool that ended OK last time keeps its old line and is not run again.
want() {
  if [ "$MISSING" = 1 ]; then
    local line
    line=$(printf '%s\n' "$OLD" | grep -E "^OK[[:space:]]+$1[[:space:]]" | head -n 1)
    if [ -n "$line" ]; then say "$1" "$line"; return 1; fi
  fi
  return 0
}

# run NAME OUTPUT_PATH command...   (stdout of the command is discarded; stderr goes to NAME.log)
run() {
  local name="$1" result="$2"; shift 2
  rm -rf "$result"
  "$@" >/dev/null 2>"$OUT/$name.log"
  if [ -s "$result" ] || [ -d "$result" ]; then say "$name" "OK      $name -> $result"
  else say "$name" "FAILED  $name (see $OUT/$name.log)"; fi
}
# runout NAME OUTPUT_FILE command...  (stdout of the command IS the report)
runout() {
  local name="$1" result="$2"; shift 2
  rm -f "$result"
  "$@" >"$result" 2>"$OUT/$name.log"
  if [ -s "$result" ]; then say "$name" "OK      $name -> $result"
  else say "$name" "FAILED  $name (see $OUT/$name.log)"; fi
}

# 1. Secrets in the full git history (values are redacted in the report)
t_gitleaks() {
  want gitleaks || return 0
  have gitleaks || { skip gitleaks "gitleaks (not installed)"; return 0; }
  if gitleaks git --help >/dev/null 2>&1; then
    run gitleaks "$OUT/gitleaks.json" gitleaks git . --redact --report-format json --report-path "$OUT/gitleaks.json"
  else
    run gitleaks "$OUT/gitleaks.json" gitleaks detect --source . --redact --report-format json --report-path "$OUT/gitleaks.json"
  fi
}

# 2. Known-vulnerable dependencies
t_osv() {
  want osv-scanner || return 0
  have osv-scanner || { skip osv-scanner "osv-scanner (not installed)"; return 0; }
  if osv-scanner scan --help >/dev/null 2>&1; then
    run osv-scanner "$OUT/osv.json" osv-scanner scan source -r --format json --output "$OUT/osv.json" .
  else
    run osv-scanner "$OUT/osv.json" osv-scanner -r --format json --output "$OUT/osv.json" .
  fi
}

# 3. Vulnerabilities, misconfigurations and secrets in files (Dockerfiles, IaC, manifests)
t_trivy() {
  want trivy || return 0
  have trivy || { skip trivy "trivy (not installed)"; return 0; }
  run trivy "$OUT/trivy.json" trivy fs --scanners vuln,misconfig,secret,license --format json --output "$OUT/trivy.json" .
}

# 4. Static analysis (security and bug patterns, all common languages)
t_semgrep() {
  want semgrep || return 0
  have semgrep || { skip semgrep "semgrep (not installed)"; return 0; }
  run semgrep "$OUT/semgrep.json" semgrep scan --config p/default --metrics off --json --output "$OUT/semgrep.json" .
}

# 5. Copy-paste duplication
t_jscpd() {
  want jscpd || return 0
  have npx || { skip jscpd "jscpd (needs Node.js / npx)"; return 0; }
  run jscpd "$OUT/jscpd/jscpd-report.json" npx --yes jscpd . --min-tokens 60 --reporters json --output "$OUT/jscpd" \
    --ignore "**/node_modules/**,**/dist/**,**/build/**,**/.venv/**,**/venv/**,**/vendor/**,**/*.min.js,**/migrations/**,**/.repo-audit/**,**/.claude/**"
}

# 6. GitHub Actions workflows
t_actionlint() {
  [ -d .github/workflows ] || return 0
  want actionlint || return 0
  have actionlint || { skip actionlint "actionlint (not installed)"; return 0; }
  rm -f "$OUT/actionlint.txt"
  actionlint > "$OUT/actionlint.txt" 2>"$OUT/actionlint.log"; local rc=$?
  # exit 0 = no problems, 1 = problems found (both are a completed run); anything else = it broke
  if [ "$rc" -le 1 ] && [ -e "$OUT/actionlint.txt" ]; then say actionlint "OK      actionlint -> $OUT/actionlint.txt (empty file = no problems)"
  else say actionlint "FAILED  actionlint (see $OUT/actionlint.log)"; fi
}
t_zizmor() {
  [ -d .github/workflows ] || return 0
  want zizmor || return 0
  have zizmor || { skip zizmor "zizmor (not installed)"; return 0; }
  runout zizmor "$OUT/zizmor.json" zizmor --offline --format json .github/workflows
}

# 7. Infrastructure as code (Terraform, Kubernetes, Dockerfiles, CloudFormation)
t_checkov() {
  want checkov || return 0
  have checkov || { skip checkov "checkov (not installed)"; return 0; }
  runout checkov "$OUT/checkov.json" checkov -d . --quiet -o json
}

# 8. Size and complexity (numbers for the scorecard)
t_size() {
  if have scc; then
    want scc || return 0
    runout scc "$OUT/scc.json" scc --format json --exclude-dir node_modules,dist,build,vendor,.venv,venv,.repo-audit,.claude .
  elif have cloc; then
    want cloc || return 0
    runout cloc "$OUT/cloc.json" cloc --json --quiet --exclude-dir=node_modules,dist,build,vendor,.venv,venv,.repo-audit,.claude .
  else
    skip size "scc/cloc (not installed)"
  fi
}
t_lizard() {
  want lizard || return 0
  have lizard || { skip lizard "lizard (not installed)"; return 0; }
  runout lizard "$OUT/lizard.csv" lizard --csv -x "*/node_modules/*" -x "*/dist/*" -x "*/build/*" -x "*/vendor/*" -x "*/.venv/*" -x "*/venv/*" .
}
t_gitsize() {
  want git-size || return 0
  runout git-size "$OUT/git-size.txt" git count-objects -vH
}

t_gitleaks & t_osv & t_trivy & t_semgrep & t_jscpd & t_actionlint & t_zizmor & t_checkov & t_size & t_lizard & t_gitsize &
wait

# assemble the summary in a fixed order
: > "$OUT/summary.txt"
for tool in gitleaks osv-scanner trivy semgrep jscpd actionlint zizmor checkov size scc cloc lizard git-size; do
  if [ -f "$ST/$tool" ]; then
    cat "$ST/$tool" | tee -a "$OUT/summary.txt"
  fi
done
rm -rf "$ST"

ok=$(grep -c '^OK' "$OUT/summary.txt"); failed=$(grep -c '^FAILED' "$OUT/summary.txt"); skipped=$(grep -c '^SKIPPED' "$OUT/summary.txt")
echo
echo "TOTAL   ok=$ok failed=$failed skipped=$skipped" | tee -a "$OUT/summary.txt"
echo "Summary: $OUT/summary.txt"
echo "Reminder: .repo-audit/ is never committed (scanner output can contain secrets)."
# LAST_RUN is written only when nothing failed, so a broken run is never mistaken for a fresh one.
if [ "$failed" -gt 0 ]; then exit 2; fi
date +%Y-%m-%d > "$OUT/LAST_RUN"

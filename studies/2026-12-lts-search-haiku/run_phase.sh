#!/usr/bin/env bash
# Run one paid phase of the study under supervision (RUNBOOK.md; REGISTRATION.md sections 10-11).
# Writes nothing but the run log; the protocol writes the records, the sentinel its own log.
#
# Usage, from anywhere, after the owner approved the phase:
#   APPROVED=<phase> CAP_USD=<approved total so far> HARNESSLAB_LTS_REFS=<merged-proof dir> \
#     studies/2026-12-lts-search-haiku/run_phase.sh smoke|grid|confirm|heldout <log file>
#
# It starts nothing unless: APPROVED names the phase; CAP_USD is a number no larger than the
# spec's $140; the API key is in the environment (tested, never printed); for heldout, the
# commit is on the remote branch; no other supervisor, study command, reference check or
# sentinel runs; and the sentinel passes. Then, in a loop:
#   * the guard runs again (a resume must not start beside another study command);
#   * check processes a stopped run left behind are logged and killed (each runs in a session of
#     its own, so it outlives the runner and its timeout), with their files. The runs and the
#     sentinel get a temporary directory of this supervisor's own; a process counts as a leftover
#     only if its session's leader is a check.sh in that directory, or is gone (an orphan of a
#     dead check). Other checks are logged and left alone. A leftover that survives SIGKILL stops
#     the supervisor;
#   * the sentinel runs (before every run, so a resume finds the same checker);
#   * the phase's command runs; once a minute watch.py looks for a reason to stop (oom, disk,
#     cap, served model, build lap); on the first one the run gets SIGINT, then SIGKILL after
#     120 s, and the loop stops. Served model and build lap look only at records written since
#     this supervisor started: starting it again is the owner's decision to go on. Cells that started and wrote no record are charged their full
#     reservation, as the protocol's budget does: before and after a run all of them
#     (--settled), during a run those left by earlier runs (--base-usd). Three watchdog crashes
#     in a row during a run stop it too; before or after a run one stops the loop;
#   * exit 0: the sentinel runs again and the loop stops (the log says whether the phase is done
#     or the budget stopped it);
#   * exit 3 (a harness error, such as an API outage): resume after 5 minutes, unless the LTS
#     checker is broken (a check could not be stopped: the machine is unfit), the run ended
#     before any cell started (nothing was recorded or reserved: not an outage), a cell has 3
#     harness-error records and no valid one (it is then missing, section 8), or 20 runs;
#   * anything else, or a TERM, HUP or INT to the supervisor: stop. Every stop after a run
#     started stops the run (SIGINT, SIGKILL after 120 s) and kills its leftover checks first,
#     except the guard's stop before a resume, which touches nothing (the run before it ended on
#     its own and cleaned up; the next start cleans what is left). Every stop leaves the
#     decision to the owner.
set -u
PHASE=${1:?phase: smoke, grid, confirm or heldout}
LOG=${2:?log file}
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)
SPEC=$HERE/study.yaml
PY=${PYTHON:-$REPO/.venv/bin/python}
MODEL=$(awk '$1 == "model:" { print $2; exit }' "$SPEC")
export PATH="$HOME/.elan/bin:$PATH"

say() { echo "=== $* ($(date -u +%FT%TZ))" | tee -a "$LOG"; }

case "$PHASE" in
  smoke) CMD=(study search "$SPEC" --stage smoke --yes); RECORDS=smoke ;;
  grid | confirm) CMD=(study search "$SPEC" --stage "$PHASE" --yes); RECORDS=dev ;;
  heldout) CMD=(study heldout "$SPEC" --yes); RECORDS=held_out ;;
  *) echo "unknown phase $PHASE" >&2; exit 2 ;;
esac

# ---- refusals: nothing has run yet
[ "${APPROVED:-}" = "$PHASE" ] || { echo "APPROVED must name the phase ($PHASE): the owner's approval" >&2; exit 2; }
case "${CAP_USD:-}" in '' | *[!0-9.]* | *.*.*) echo "CAP_USD must be a number" >&2; exit 2 ;; esac
awk -v c="$CAP_USD" 'BEGIN { exit !(c > 0 && c <= 140) }' || { echo "CAP_USD must be in (0, 140]" >&2; exit 2; }
[ -n "${HARNESSLAB_ANTHROPIC_API_KEY:-}" ] || { echo "the API key is not in the environment" >&2; exit 2; }
[ -d "${HARNESSLAB_LTS_REFS:-}" ] || { echo "HARNESSLAB_LTS_REFS must name the merged-proof directory" >&2; exit 2; }
HARNESSLAB_LTS_REFS=$(cd "$HARNESSLAB_LTS_REFS" && pwd)  # the sentinel runs in $HERE
export HARNESSLAB_LTS_REFS
[ -n "$MODEL" ] || { echo "no model in $SPEC" >&2; exit 2; }
# the checkout the adapter uses: HARNESSLAB_LTS_FC, else its cache directory (XDG_CACHE_HOME)
FC=${HARNESSLAB_LTS_FC:-$("$PY" -I -c 'from harnesslab.domains.lean_lts.workspace import default_fc_dir; print(default_fc_dir())')}
[ -d "$FC" ] || { echo "no formal-conjectures checkout at $FC" >&2; exit 2; }
FC=$(cd "$FC" && pwd)  # the CLI runs in $REPO and the sentinel in $HERE: same paths for both
export HARNESSLAB_LTS_FC=$FC
if [ -n "${HARNESSLAB_LTS_ROOT:-}" ]; then
  [ -d "$HARNESSLAB_LTS_ROOT" ] || { echo "no LTS checkout at $HARNESSLAB_LTS_ROOT" >&2; exit 2; }
  HARNESSLAB_LTS_ROOT=$(cd "$HARNESSLAB_LTS_ROOT" && pwd)
  export HARNESSLAB_LTS_ROOT
fi
if [ "$PHASE" = heldout ] && [ -z "$(git -C "$REPO" branch -r --contains HEAD 2> /dev/null)" ]; then
  echo "HEAD is not on a remote branch: push the committed freeze first (REGISTRATION.md 7.4)" >&2
  exit 2
fi
# The runs and the sentinel make their check directories here (one per study directory), and the
# cleanup looks only here. The checker refuses paths outside [A-Za-z0-9_./-], so the dots are the
# only regex characters. Normalized as Python's tempfile normalizes it (no // or ..).
OWN_TMP=${TMPDIR:-/tmp}/harnesslab-supervisor-$(printf '%s' "$HERE" | sha256sum | cut -c1-12)
mkdir -p "$OWN_TMP" && OWN_TMP=$(cd "$OWN_TMP" && pwd) || exit 2
case "$OWN_TMP" in *[!A-Za-z0-9_./-]*) echo "TMPDIR has characters the checker refuses" >&2; exit 2 ;; esac
OWN_RE=$(printf '%s' "$OWN_TMP" | sed 's/[.]/[.]/g')
LEFT="$OWN_RE/harnesslab-lts-[^ /]*/tools/check[.]sh"
SUBMISSION='OMASubmission_[0-9]+[.]lean'  # the file check.sh hands to lake build and lean
GUARD='harnesslab([.]cli)? study (search|heldout|freeze)|refcheck[.]py|sentinel[.]py'
exec 9> "$HERE/.supervisor.lock"
flock -n 9 || { echo "another supervisor holds $HERE/.supervisor.lock" >&2; exit 2; }

guard() {
  if pgrep -f "$GUARD" > /dev/null; then
    say "STOPPED: a study command, reference check or sentinel is running"
    return 1
  fi
}
guard || exit 2

MY_SID=$(ps -o sid= -p $$ | tr -d ' ')
is_ours() {  # $1: a pid. Ours: its session's leader is our check.sh, or is gone (an orphan)
  local sid
  sid=$(ps -o sid= -p "$1" 2> /dev/null | tr -d ' ')
  case "$sid" in '' | *[!0-9]*) return 1 ;; esac
  [ "$sid" -gt 1 ] && [ "$sid" != "$MY_SID" ] || return 1
  [ -r "/proc/$sid/cmdline" ] || return 0
  tr '\0' ' ' < "/proc/$sid/cmdline" | grep -Eq "$LEFT"
}
leftovers() {  # our leftover check processes; others are logged once and left alone
  local pid
  for pid in $(pgrep -f "$LEFT|$SUBMISSION"); do
    if is_ours "$pid"; then
      echo "$pid"
    elif [ "${1:-}" = log ]; then
      ps -o pid=,sid=,args= -p "$pid" 2> /dev/null | sed 's/^/--- not ours, left alone: /' >> "$LOG"
    fi
  done
}
kill_leftovers() {  # returns 1 if a leftover check survives
  local pids sid f pid
  # check.sh of our runs, and Lean or Lake processes still working on a submission file
  pids=$(leftovers log)
  if [ -n "$pids" ]; then
    say "check processes left by the last run; killing their sessions"
    for pid in $pids; do
      ps -o pid=,sid=,etimes=,rss=,args= -p "$pid" 2> /dev/null | sed 's/^/--- leftover: /' >> "$LOG"
      sid=$(ps -o sid= -p "$pid" 2> /dev/null | tr -d ' ')
      [ -n "$sid" ] && pkill -KILL -s "$sid"
    done
    sleep 5
    if [ -n "$(leftovers)" ]; then
      say "STOPPED: check processes from the last run survive SIGKILL; the machine needs attention"
      return 1
    fi
  fi
  # files a killed check.sh left: formal-conjectures/OMASubmission_<pid>.*, pid no longer running
  for f in "$FC"/OMASubmission_*; do
    [ -e "$f" ] || continue
    pid=${f##*/OMASubmission_}; pid=${pid%%.*}
    case "$pid" in '' | *[!0-9]*) continue ;; esac
    [ -d "/proc/$pid" ] || { echo "--- removed $f" >> "$LOG"; rm -f -- "$f"; }
  done
  # our runs' temporary directories (no check of ours runs now, so none is in use)
  find "$OWN_TMP" -mindepth 1 -maxdepth 1 -type d -name 'harnesslab-lts-*' \
    -exec echo "--- removed {}" \; -exec rm -rf -- {} + >> "$LOG" 2>&1
  return 0
}

sentinel() {
  say "sentinel"
  (cd "$HERE" && TMPDIR=$OWN_TMP exec "$PY" -I sentinel.py --proofs "$HARNESSLAB_LTS_REFS") 9>&- >> "$LOG" 2>&1
}

strikes() {  # "broken" if the LTS checker broke, else the cells with 3 harness errors, no valid one
  "$PY" -I - "$HERE/$RECORDS/attempts.jsonl" 2>> "$LOG" <<'PY'
import json, sys
from collections import Counter
from pathlib import Path
p = Path(sys.argv[1])
lines = p.read_bytes().split(b"\n") if p.exists() else []
rows = [json.loads(x.decode("utf-8")) for x in lines if x.strip()]
if any("the LTS checker is broken" in str(r.get("harness_error") or "") for r in rows):
    print("broken")
    sys.exit(0)
key = lambda r: (r["task_id"], r["config_hash"], int(r["repetition"]))
valid = {key(r) for r in rows if not r.get("harness_error")}
errors = Counter(key(r) for r in rows if r.get("harness_error"))
print(sum(1 for k, n in errors.items() if n >= 3 and k not in valid))
PY
}

# ---- stopping: every exit after a run started stops the run and kills its leftovers
STARTED=
cpid=
code=
stop_run() {  # SIGINT to the run, SIGKILL after 120 s; sets code
  [ -n "$cpid" ] || return 0
  if kill -0 "$cpid" 2> /dev/null; then
    say "stopping the run: SIGINT"
    kill -INT "$cpid" 2> /dev/null
    for _ in $(seq 24); do kill -0 "$cpid" 2> /dev/null || break; sleep 5; done
    kill -0 "$cpid" 2> /dev/null && { say "still running after 120 s: SIGKILL"; kill -KILL "$cpid"; }
  fi
  wait "$cpid" 2> /dev/null
  code=$?
  cpid=
}
on_exit() {
  local rc=$?
  trap - EXIT
  trap '' TERM HUP INT  # a second signal must not cut the cleanup short
  [ -n "$PAUSE_PID" ] && kill "$PAUSE_PID" 2> /dev/null
  if [ -n "$STARTED" ]; then
    stop_run
    kill_leftovers || rc=1
  fi
  exit "$rc"
}
on_signal() { say "STOPPED: the supervisor got SIG$1; the owner decides"; exit 1; }
trap on_exit EXIT
trap 'on_signal TERM' TERM
trap 'on_signal HUP' HUP
trap 'on_signal INT' INT
PAUSE_PID=
pause() {  # a signal is handled at once, not after the sleep; the sleep does not hold the lock
  sleep "$1" 9>&- &
  PAUSE_PID=$!
  wait "$PAUSE_PID"
  PAUSE_PID=
}

watch() {  # watch.py with this phase's arguments; 0 fine, 10 an objection, else a crash
  "$PY" -I "$HERE/watch.py" --phase "$PHASE" --model "$MODEL" --cap-usd "$CAP_USD" \
    --oom-base "$OOM_BASE" --after "$AFTER" --fc-dir "$FC" "$@"
}
sizes() {  # the phase's record and reservation files' sizes: did a run start any cell?
  local f
  for f in attempts.jsonl reservations.jsonl; do
    stat -c %s "$HERE/$RECORDS/$f" 2> /dev/null || echo 0
  done | tr '\n' ' '
}

OOM_BASE=$("$PY" -I "$HERE/watch.py" --oom-now) || { echo "cannot read the oom counter" >&2; exit 2; }
AFTER=$("$PY" -I "$HERE/watch.py" --count-records "$RECORDS") || { echo "cannot count the records" >&2; exit 2; }
case "$(trap -p INT)" in
  *"''"*) say "note: SIGINT was ignored when the supervisor started (a background start); stop it with TERM" ;;
esac
say "phase $PHASE approved, cap \$$CAP_USD, model $MODEL, commit $(git -C "$REPO" rev-parse HEAD), $AFTER earlier records"
run=0
while true; do
  run=$((run + 1))
  guard || { STARTED=; exit 1; }  # touch nothing while another study command runs
  kill_leftovers || exit 1
  if ! sentinel; then say "STOPPED: the sentinel failed (RUNBOOK.md); nothing was run"; exit 1; fi
  if ! why=$(watch --settled 2>&1); then
    echo "$why" | sed 's/^/--- watchdog: /' >> "$LOG"
    say "STOPPED: the watchdog objects before the run (or crashed)"
    exit 1
  fi
  if ! base=$("$PY" -I "$HERE/watch.py" --dangling-usd 2>> "$LOG"); then
    say "STOPPED: cannot count the dangling reservations"
    exit 1
  fi
  say "run $run start (reservations already charged with no record: \$$base)"
  before=$(sizes)
  STARTED=1
  # env --default-signal: a shell that starts the supervisor in the background ignores SIGINT,
  # and the CLI would inherit that; the watchdog's SIGINT must reach it
  (cd "$REPO" && TMPDIR=$OWN_TMP exec env --default-signal=INT "$PY" -m harnesslab.cli "${CMD[@]}") \
    9>&- >> "$LOG" 2>&1 &
  cpid=$!
  stopped=
  crashes=0
  while kill -0 "$cpid" 2> /dev/null; do
    for _ in 1 2 3 4 5 6 7 8 9 10 11 12; do
      kill -0 "$cpid" 2> /dev/null || break
      pause 5
    done
    kill -0 "$cpid" 2> /dev/null || break
    why=$(watch --base-usd "$base" 2>&1)
    rc=$?
    if [ "$rc" -eq 0 ]; then crashes=0; continue; fi
    echo "$why" | sed 's/^/--- watchdog: /' >> "$LOG"
    if [ "$rc" -ne 10 ]; then
      crashes=$((crashes + 1))
      say "the watchdog crashed (exit $rc, $crashes in a row)"
      [ "$crashes" -lt 3 ] && continue
    fi
    say "watchdog stop"
    stopped=1
    stop_run
    break
  done
  if [ -n "$cpid" ]; then wait "$cpid"; code=$?; cpid=; fi
  say "run $run exit $code"
  if [ -n "$stopped" ]; then
    say "STOPPED by the watchdog; the owner decides"
    exit 1
  fi
  if ! why=$(watch --settled 2>&1); then
    echo "$why" | sed 's/^/--- watchdog: /' >> "$LOG"
    say "STOPPED: the watchdog objects after the run (or crashed); the owner decides"
    exit 1
  fi
  if [ "$code" -eq 0 ]; then
    kill_leftovers || exit 1
    if sentinel; then say "phase $PHASE: the run ended; see the summary line above"; exit 0; fi
    say "STOPPED: the sentinel failed after the run; the records stand, the owner decides"
    exit 1
  fi
  if [ "$code" -ne 3 ]; then
    say "STOPPED: exit $code; needs attention"
    exit 1
  fi
  if [ "$(sizes)" = "$before" ]; then
    say "STOPPED: exit 3 before any cell started (nothing recorded or reserved); needs attention"
    exit 1
  fi
  n=$(strikes)
  if [ "$n" = broken ] || grep -q "the LTS checker is broken" "$LOG"; then
    say "STOPPED: the LTS checker is broken (a check could not be stopped); the machine needs attention"
    exit 1
  fi
  case "$n" in '' | *[!0-9]*) say "STOPPED: the 3-run check failed; needs attention"; exit 1 ;; esac
  if [ "$n" -gt 0 ]; then say "STOPPED: $n cell(s) failed on 3 runs (section 8); the owner decides"; exit 1; fi
  if [ "$run" -ge 20 ]; then say "STOPPED: 20 runs; the owner decides"; exit 1; fi
  say "harness error: resuming in 5 minutes"
  pause 300
done

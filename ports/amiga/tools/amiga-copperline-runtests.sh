#!/usr/bin/env bash
# ports/amiga/tools/amiga-copperline-runtests.sh — headless test runner using
# the Copperline emulator (https://copperline.dev/) instead of Amiberry.
#
# Unlike the Amiberry/TCP-serial-console flow, this is fully unattended: no
# manual keyboard input, no live emulator window. Copperline boots a real
# Kickstart into a scratch volume, runs ports/amiga/tools/amiga-runtests.py
# on-device against the given test directory, and captures the pass/fail
# summary to a host file.
#
# Usage:
#   ports/amiga/tools/amiga-copperline-runtests.sh [test_dir]
#
#   test_dir defaults to "ports/amiga" (i.e. tests/ports/amiga/), and is
#   otherwise a path under tests/, matching amiga-runtests.py's own
#   convention (e.g. "basics", "extmod").
#
# Required environment:
#   AMIGA_COPPERLINE_BOOT_DIR   Path to a baked, bootable AmigaOS 3.1+ volume
#                               (a real Libs:/C:/S: tree, NOT the bare
#                               `copperline --run` staging volume, which lacks
#                               ROM-optional libraries such as
#                               mathieeedoubbas.library and will fail with
#                               "mathieeedoubbas.library failed to load").
#                               One way to produce this is a manifest-driven
#                               builder such as amibake
#                               (https://github.com/sidick/amibake) against a
#                               licensed AmigaOS 3.1.4/3.2.x install; any
#                               equivalent bootable tree works.
#   AMIGA_COPPERLINE_ROM        Kickstart ROM matching that volume.
#
# Optional environment:
#   AMIGA_VARIANT               standard (default) | 68020fpu | 68040
#                                (68020fpu and 68040 need Copperline >= 0.20
#                                for correct memory-source FPU emulation --
#                                see Copperline#45)
#   AMIGA_COPPERLINE_PROFILE    machine profile (default: A1200)
#   AMIGA_COPPERLINE_CPU        CPU model (default: 68020)
#   AMIGA_COPPERLINE_FPU        true|false (default: true)
#   AMIGA_COPPERLINE_Z3         Zorro III fast RAM size (default: 16M)
#   AMIGA_COPPERLINE_BUDGET_SECS  emulated-seconds bound on the whole run
#                                (default: 90; raise for a large test_dir)
#
# Exit status: 0 if the on-device runner completed with 0 failures, 1 if it
# completed with failures, 2 for a setup error, 3 if the run never completed
# (crash/guru/timeout) -- check the printed screenshot in that case.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
TESTS_ROOT="$REPO_ROOT/tests"

TEST_DIR="${1:-ports/amiga}"

AMIGA_VARIANT="${AMIGA_VARIANT:-standard}"
AMIGA_COPPERLINE_PROFILE="${AMIGA_COPPERLINE_PROFILE:-A1200}"
AMIGA_COPPERLINE_CPU="${AMIGA_COPPERLINE_CPU:-68020}"
AMIGA_COPPERLINE_FPU="${AMIGA_COPPERLINE_FPU:-true}"
AMIGA_COPPERLINE_Z3="${AMIGA_COPPERLINE_Z3:-16M}"
AMIGA_COPPERLINE_BUDGET_SECS="${AMIGA_COPPERLINE_BUDGET_SECS:-90}"

if ! command -v copperline >/dev/null 2>&1; then
    echo "amiga-copperline-runtests.sh: 'copperline' not found on PATH" >&2
    echo "  Install from https://copperline.dev/ (or 'brew install copperline')." >&2
    exit 2
fi

if [ -z "${AMIGA_COPPERLINE_BOOT_DIR:-}" ]; then
    echo "amiga-copperline-runtests.sh: AMIGA_COPPERLINE_BOOT_DIR is not set" >&2
    echo "  Point it at a baked AmigaOS 3.1+ volume (real Libs:/C:/S:, not a" >&2
    echo "  bare 'copperline --run' staging volume -- that lacks ROM-optional" >&2
    echo "  libraries like mathieeedoubbas.library). See this script's header" >&2
    echo "  comment for one way to build one." >&2
    exit 2
fi
if [ ! -d "$AMIGA_COPPERLINE_BOOT_DIR" ]; then
    echo "amiga-copperline-runtests.sh: AMIGA_COPPERLINE_BOOT_DIR '$AMIGA_COPPERLINE_BOOT_DIR' does not exist" >&2
    exit 2
fi
if [ ! -e "$AMIGA_COPPERLINE_BOOT_DIR/Libs/mathieeedoubbas.library" ]; then
    echo "amiga-copperline-runtests.sh: warning: no Libs/mathieeedoubbas.library under" >&2
    echo "  AMIGA_COPPERLINE_BOOT_DIR -- this doesn't look like a full AmigaOS install;" >&2
    echo "  the on-device runner will likely fail to launch." >&2
fi

if [ -z "${AMIGA_COPPERLINE_ROM:-}" ]; then
    echo "amiga-copperline-runtests.sh: AMIGA_COPPERLINE_ROM is not set" >&2
    echo "  Point it at the Kickstart ROM matching AMIGA_COPPERLINE_BOOT_DIR." >&2
    exit 2
fi
if [ ! -f "$AMIGA_COPPERLINE_ROM" ]; then
    echo "amiga-copperline-runtests.sh: AMIGA_COPPERLINE_ROM '$AMIGA_COPPERLINE_ROM' does not exist" >&2
    exit 2
fi

BIN="$REPO_ROOT/ports/amiga/build-$AMIGA_VARIANT/micropython"
if [ ! -f "$BIN" ]; then
    echo "amiga-copperline-runtests.sh: no such binary '$BIN'" >&2
    echo "  Build it first: ports/amiga/tools/amiga-build.sh $AMIGA_VARIANT" >&2
    exit 2
fi

HOST_TEST_DIR="$TESTS_ROOT/$TEST_DIR"
if [ ! -d "$HOST_TEST_DIR" ]; then
    echo "amiga-copperline-runtests.sh: no such test directory '$HOST_TEST_DIR'" >&2
    exit 2
fi

WORK="$(mktemp -d "${TMPDIR:-/tmp}/amiga-copperline-runtests.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT

BOOT_COPY="$WORK/boot"
WORK_VOL="$WORK/work"
# "mp:" mirrors the volamos/Amiberry convention: an assign over the whole
# tests/ root, with run-tests.py alongside every test directory (some
# tests check e.g. _amiga.exists("mp:run-tests.py")). The directory
# amiga-runtests.py actually walks is TEST_DIR nested under that root,
# addressed as "mp:$TEST_DIR" -- not "mp:" itself.
MP_ROOT="$WORK_VOL/mp"
mkdir -p "$MP_ROOT/$TEST_DIR"

cp -a "$AMIGA_COPPERLINE_BOOT_DIR" "$BOOT_COPY"
cp "$BIN" "$WORK_VOL/micropython"
cp "$REPO_ROOT/ports/amiga/tools/amiga-runtests.py" "$WORK_VOL/amiga-runtests.py"
cp "$TESTS_ROOT/run-tests.py" "$MP_ROOT/run-tests.py"
cp "$TESTS_ROOT/README.md" "$MP_ROOT/README.md"
cp -a "$HOST_TEST_DIR/." "$MP_ROOT/$TEST_DIR/"

# amiga-runtests.py's directory-walk globs every *.py file, which picks up
# non-test helpers living alongside tests/ports/amiga's test_*.py files.
# amiga_serial.py is the host<->guest TCP-serial bridge script, not a test.
rm -f "$MP_ROOT/$TEST_DIR/amiga_serial.py"

# test_intuition_smoke.py's own header says it only avoids blocking where
# EasyRequest is a no-op stub (a headless host runtime) -- on a real
# intuition.library (which Copperline, like Amiberry, provides) its final
# easy_request() call opens a real modal requester and blocks waiting
# for a click. There's no
# headless input available at that point in the run, so it hangs until
# the budget times out. Verify this one interactively under Amiberry
# instead; skip it here.
rm -f "$MP_ROOT/$TEST_DIR/test_intuition_smoke.py"

# S:User-Startup on the boot volume runs unconditionally at the end of
# Startup-Sequence (see the base image's own Startup-Sequence). Path adds
# Work: to the persistent command search list so "micropython" resolves
# from any cwd -- amiga-runtests.py chdir()s into the test directory before
# spawning each sub-test, well below Work: itself.
cat > "$BOOT_COPY/S/User-Startup" <<EOF
Assign Work: WORK:
Path Work: ADD
Stack 32768
Assign mp: Work:mp
cd Work:
micropython amiga-runtests.py mp:$TEST_DIR T:mp-test-results/ >Work:result.log
Echo "===RUNNER_DONE===" >>Work:result.log
Copy T:mp-test-results Work:mp-test-results ALL QUIET
EOF

CONFIG="$WORK/copperline.toml"
cat > "$CONFIG" <<EOF
rom = "$AMIGA_COPPERLINE_ROM"

[machine]
profile = "$AMIGA_COPPERLINE_PROFILE"

[cpu]
model = "$AMIGA_COPPERLINE_CPU"
fpu = $AMIGA_COPPERLINE_FPU

[memory]
z3 = "$AMIGA_COPPERLINE_Z3"

[[filesys]]
path = "$BOOT_COPY"
volume = "SYS"
bootpri = 6

[[filesys]]
path = "$WORK_VOL"
volume = "WORK"
EOF

SHOT="$WORK/final.png"
echo "amiga-copperline-runtests.sh: booting (variant=$AMIGA_VARIANT, test_dir=$TEST_DIR, budget=${AMIGA_COPPERLINE_BUDGET_SECS}s)..."
COPPERLINE_DBG_CATCHALERT=1 copperline \
    --config "$CONFIG" \
    --noaudio \
    --screenshot-after "$AMIGA_COPPERLINE_BUDGET_SECS" "$SHOT" \
    2>&1 | tee "$WORK/copperline.log" | grep -iE "catchalert|guru|panic" || true

RESULT_LOG="$WORK_VOL/result.log"
if [ ! -f "$RESULT_LOG" ] || ! grep -q "===RUNNER_DONE===" "$RESULT_LOG"; then
    echo "amiga-copperline-runtests.sh: run did not complete within ${AMIGA_COPPERLINE_BUDGET_SECS}s" >&2
    echo "  (no ===RUNNER_DONE=== marker -- likely a crash, guru, or the budget" >&2
    echo "  was too small for this test directory). Final screenshot: $SHOT" >&2
    if [ -f "$RESULT_LOG" ]; then
        echo "--- partial result.log ---" >&2
        cat "$RESULT_LOG" >&2
    fi
    SAVE="/tmp/amiga-copperline-runtests-failure-$(date +%s 2>/dev/null || echo 0).png"
    cp "$SHOT" "$SAVE" 2>/dev/null && echo "  Screenshot saved to $SAVE" >&2
    exit 3
fi

cat "$RESULT_LOG"

if [ -d "$WORK_VOL/mp-test-results" ] && [ -n "$(ls -A "$WORK_VOL/mp-test-results" 2>/dev/null)" ]; then
    SAVE_RESULTS="/tmp/amiga-copperline-runtests-artifacts-$(date +%s 2>/dev/null || echo 0)"
    cp -a "$WORK_VOL/mp-test-results" "$SAVE_RESULTS"
    echo "amiga-copperline-runtests.sh: failure artefacts saved to $SAVE_RESULTS" >&2
fi

if grep -qE "^[0-9]+ passed, 0 failed, [0-9]+ skipped / [0-9]+ total\r?$" "$RESULT_LOG"; then
    exit 0
fi
exit 1

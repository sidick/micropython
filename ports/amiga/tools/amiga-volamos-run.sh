#!/bin/bash
# ports/amiga/tools/amiga-volamos-run.sh — wrapper used as MICROPY_MICROPYTHON.
#
# tests/run-tests.py invokes its target as
#
#     MICROPY_MICROPYTHON [-X opt ...] /abs/path/to/tests/<dir>/<test>.py
#
# with cwd set to /abs/path/to/tests/<dir>. This wrapper mounts the
# repo's tests/ directory as `mp:` inside volamos, sets volamos's cwd to
# the matching mp:<dir>, and replaces any test-script argument with
# its basename. The Amiga binary then sees sys.argv[0] / __file__ as
# just the filename (e.g. "argv.py"), exactly matching what
# ports/amiga/tools/amiga-gen-exp.py records when it runs host CPython with
# cwd=<dirname> and argv=<basename>.
#
# The mount name `mp:` is purely internal -- it doesn't appear in any
# captured test output and isn't something a user has to type.
#
# volamos gives every run its own fresh RAM:/T:/ENV: and prints nothing
# of its own on stdout, so parallel run-tests.py workers don't collide
# and the captured output is just the guest's.
#
# Environment:
#   AMIGA_VARIANT      build to run: standard (default), 68020fpu
#   VOLAMOS            volamos binary (default: volamos on PATH)
#   AMIGA_CPU_ARGS     volamos CPU flags, replacing the variant's own
#   AMIGA_CWD          current directory when not running a test script
#   VOLAMOS_NET=1      enable bsdsocket.library (real host sockets)
#   AMISSL_RUNTIME     directory with AmiSSL's Libs/ and Certs/, for TLS
#                      (see amiga-fetch-amissl-runtime.sh)
#   VOLAMOS_ARGS       extra volamos flags, word-split (e.g. "--snoop")

set -e

REPO_ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
TESTS_DIR="$REPO_ROOT/tests"
VOLAMOS="${VOLAMOS:-volamos}"

# Variant selection: pick the build and the matching emulated CPU/FPU.
# 68020fpu also runs on a 68040. To check that, set
# AMIGA_CPU_ARGS="--cpu 68040 --fpsp=data", which traps on any FPU
# instruction the 68040 lacks.
AMIGA_VARIANT="${AMIGA_VARIANT:-standard}"
case "$AMIGA_VARIANT" in
    standard)  VOLAMOS_CPU_ARGS="--cpu 68020 --no-fpu" ;;
    68020fpu)  VOLAMOS_CPU_ARGS="--cpu 68020 --fpu" ;;
    *)
        echo "amiga-volamos-run.sh: unknown AMIGA_VARIANT='$AMIGA_VARIANT'" >&2
        echo "  Supported: standard, 68020fpu" >&2
        exit 2
        ;;
esac

MPY_BIN="$REPO_ROOT/ports/amiga/build-$AMIGA_VARIANT/micropython"
if [ ! -x "$MPY_BIN" ]; then
    echo "amiga-volamos-run.sh: $MPY_BIN not built." >&2
    echo "  Run: ports/amiga/tools/amiga-build.sh $AMIGA_VARIANT" >&2
    exit 1
fi

amiga_args=()
test_cwd=""
for arg in "$@"; do
    case "$arg" in
        # A test script under tests/: pass just the basename, and
        # remember its directory (relative to tests/) so we can point
        # volamos's cwd at it. With cwd set to the test's directory and
        # the script invoked by basename, sys.argv[0] / __file__ inside
        # the test see just the filename -- matching what
        # ports/amiga/tools/amiga-gen-exp.py records via host CPython.
        "$TESTS_DIR"/*.py)
            rel="${arg#"$TESTS_DIR"/}"
            d="$(dirname "$rel")"
            [ "$d" = "." ] && d=""
            test_cwd="mp:$d"
            amiga_args+=("$(basename "$arg")")
            ;;
        # Anything else (e.g. -X emit=bytecode): pass through.
        *) amiga_args+=("$arg") ;;
    esac
done

# Prefer the test-derived cwd, then AMIGA_CWD; otherwise track whatever cwd
# tests/run-tests.py set on the host before invoking us, so that
# relative paths inside the test (e.g. open("data/file1")) resolve
# the same way as on the host.
if [ -n "$test_cwd" ]; then
    AMIGA_CWD="$test_cwd"
elif [ -z "${AMIGA_CWD:-}" ]; then
    case "$PWD" in
        "$TESTS_DIR")    AMIGA_CWD="mp:" ;;
        "$TESTS_DIR"/*)  AMIGA_CWD="mp:${PWD#"$TESTS_DIR"/}" ;;
        *)               AMIGA_CWD="mp:" ;;
    esac
fi

net_args=""
[ "${VOLAMOS_NET:-0}" = "1" ] && net_args="--net"

amissl_args=()
if [ -n "${AMISSL_RUNTIME:-}" ]; then
    amissl_args=(-V "amissl_rt:$AMISSL_RUNTIME" -a LIBS:amissl_rt:Libs -a AmiSSL:amissl_rt:)
fi

# 32 KiB stack matches a typical "Stack 32768" AmigaDOS environment,
# which is closer to what users run real MicroPython under than
# volamos's 64 KiB default. 16 MiB of address space is volamos's own
# default, spelled out so the heap-growth tests see a fixed ceiling.
# The REPL history goes in RAM:, as S: is kept between runs.
# shellcheck disable=SC2086
exec "$VOLAMOS" ${AMIGA_CPU_ARGS:-$VOLAMOS_CPU_ARGS} --ram 16M --stack 32K $net_args \
    ${VOLAMOS_ARGS:-} "${amissl_args[@]+"${amissl_args[@]}"}" \
    -V "mp:$TESTS_DIR" \
    --var MICROPYHISTORY=RAM:MicroPython.history \
    --cwd "$AMIGA_CWD" \
    "$MPY_BIN" "${amiga_args[@]}"

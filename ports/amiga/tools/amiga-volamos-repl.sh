#!/bin/bash
# ports/amiga/tools/amiga-volamos-repl.sh — launch the Amiga port's REPL under
# volamos from an interactive host terminal.
#
# The Amiga binary asks for raw console input via SetMode(stdin, 1), but
# volamos doesn't translate that into tcsetattr() on the host TTY. The
# result is that on macOS Terminal / iTerm / xterm the TTY stays in
# cooked mode: cursor keys are echoed literally as ^[[D and bytes are
# only delivered to volamos on newline, so readline never gets to do its
# job. (Pipe input is unaffected; only interactive sessions hit this.)
#
# This wrapper flips the host TTY into raw/no-echo before launching
# volamos and restores the original mode on exit, regardless of how the
# REPL was terminated. From the binary's side everything looks the same
# as a real Amiberry/AmigaOS console.
#
# Takes the same AMIGA_VARIANT / VOLAMOS / VOLAMOS_NET / VOLAMOS_ARGS
# environment as amiga-volamos-run.sh.

set -e

if [ ! -t 0 ]; then
    echo "amiga-volamos-repl.sh: stdin is not a tty; use amiga-volamos-run.sh for pipe input." >&2
    exit 2
fi

REPO_ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
VOLAMOS="${VOLAMOS:-volamos}"

# Variant selection — same rules as amiga-volamos-run.sh.
AMIGA_VARIANT="${AMIGA_VARIANT:-standard}"
case "$AMIGA_VARIANT" in
    standard)  VOLAMOS_CPU_ARGS="--cpu 68020 --no-fpu" ;;
    68020fpu)  VOLAMOS_CPU_ARGS="--cpu 68020 --fpu" ;;
    68040)     VOLAMOS_CPU_ARGS="--cpu 68040 --fpsp-emulate" ;;
    *)
        echo "amiga-volamos-repl.sh: unknown AMIGA_VARIANT='$AMIGA_VARIANT'" >&2
        echo "  Supported: standard, 68020fpu, 68040" >&2
        exit 2
        ;;
esac

MPY_BIN="$REPO_ROOT/ports/amiga/build-$AMIGA_VARIANT/micropython"
if [ ! -x "$MPY_BIN" ]; then
    echo "amiga-volamos-repl.sh: $MPY_BIN not built." >&2
    echo "  Run: ports/amiga/tools/amiga-build.sh $AMIGA_VARIANT" >&2
    exit 1
fi

# Snapshot the current TTY mode so we can restore it on exit. Also reset
# the screen line so a partial REPL prompt doesn't get clobbered if the
# user kills the program mid-line.
ORIG_STTY="$(stty -g)"
restore_tty() {
    stty "$ORIG_STTY"
    printf '\r\n'
}
trap restore_tty EXIT INT TERM

# -icanon : deliver bytes as typed (no line buffering)
# -echo   : don't echo; readline does its own echo + redraw
# -isig   : don't translate ^C/^Z into signals — the binary handles ^C
#           itself via mp_interrupt_char, and we want ^Z to be a no-op
#           rather than suspending volamos.
# -ixon   : don't intercept ^S/^Q for flow control.
# min 1 time 0 : read() returns as soon as one byte is available.
stty -icanon -echo -isig -ixon min 1 time 0

net_args=""
[ "${VOLAMOS_NET:-0}" = "1" ] && net_args="--net"

# Not exec'd: the EXIT trap has to run after volamos returns to put the
# TTY back.
# shellcheck disable=SC2086
"$VOLAMOS" $VOLAMOS_CPU_ARGS --ram 16M --stack 32K $net_args \
    ${VOLAMOS_ARGS:-} \
    "$MPY_BIN" "$@"

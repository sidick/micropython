# 68020fpu variant — any 68020+ with an FPU: 68020/68030 with a
# 68881/68882 (A2620/A2630, A3000, accelerated A1200/A2000), or a 68040
# (A3640, A4000/040, Blizzard 1240, CyberStorm Mk-II).
#
# -m68020-40 produces code for all of these: unlike -m68020 it avoids the
# FPU instructions the 68040 lacks (FINTRZ, FMOVECR, ...), so the binary
# doesn't depend on 68040.library to emulate them. -m68881 is still
# required, as -m68020-40 alone means soft-float.
#
# AMIGA_FLOAT_WRAPS is intentionally empty: with -m68881 the compiler emits
# FPU compare and conversion instructions directly, so the libgcc
# soft-float helpers (__eqdf2 etc.) that floatconv.c wraps are never called.
# The libm pow/tgamma wraps in the main Makefile still apply — those are
# math-library bugs unrelated to FPU codegen.
#
# Note: requires the toolchain to have the libm020/libm881 multilib
# (check with m68k-amigaos-gcc -print-multi-lib).

AMIGA_CPU_FLAGS = -m68020-40 -m68881
AMIGA_FLOAT_WRAPS =

# 68040 variant — 68040 CPU with built-in FPU.
# Typical hardware: A3640, A4000/040, Blizzard 1240, CyberStorm Mk-II.
#
# Same float-wrap story as 68020fpu: gcc emits hardware FPU instructions
# directly, so the soft-float helper wraps are unnecessary. The libm
# pow/tgamma wraps in the main Makefile still apply.
#
# -m68881 is required even though the 68040 has its FPU built in: on
# m68k-amigaos-gcc, -m68040 alone means soft-float, both in the generated
# code (calls to __muldf3 etc.) and in the libraries it links.

AMIGA_CPU_FLAGS = -m68040 -m68881
AMIGA_FLOAT_WRAPS =

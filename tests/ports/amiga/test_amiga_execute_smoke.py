# _amiga.execute surface smoke test.
#
# `_amiga.execute(command)` wraps dos.library's SystemTagList(). Under
# a headless host runtime (volamos) there's no real Shell or C: commands
# to spawn, so the actual
# binary launch fails with "failed loading binary" (return code -1
# for non-empty commands; 10 / ERROR for empty input). This test pins
# the surface and the contract that the return value is always an
# AmigaDOS-style integer return code -- the live "actually ran the
# command" path lives on Copperline / real hardware.

import _amiga

# --- module surface ------------------------------------------------------

assert hasattr(_amiga, "execute")

# --- return-type contract -----------------------------------------------

rc = _amiga.execute("")
assert isinstance(rc, int), type(rc)

# A command that fails without printing anything. A real Shell returns 5.
# volamos has no Shell to run it, and returns -1.
rc = _amiga.execute("Quit 5")
assert rc in (5, -1), rc

# --- argument typing ----------------------------------------------------

# A non-string argument should raise.
try:
    _amiga.execute(42)
    assert False, "expected TypeError on non-string command"
except TypeError:
    pass

print("OK")

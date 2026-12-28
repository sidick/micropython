# Check that the GC finds pointers at offsets that aren't a multiple of 4.
#
# m68k structs can hold those, for example the lexer's pointer to its
# indentation table. If the GC misses that one, the table is freed and reused
# while source is still being parsed, and the parser reports bad indentation.

import gc

body = "".join(" " * i + "if x:\n" for i in range(1, 30)) + " " * 30 + "n += 1\n"
source = "n = 0\nx = 1\nif x:\n" + body * 40

# Collect often enough for it to happen many times during the parse.
old = gc.threshold()
gc.threshold(2000)
try:
    ns = {}
    exec(source, ns)
finally:
    gc.threshold(old)
assert ns["n"] == 40, ns["n"]

print("OK")

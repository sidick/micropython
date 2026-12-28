# Check that modules can be imported from a sys.path entry that is a bare
# device or assign name, such as the "PROGDIR:" the port adds by default.
# Joining those with a "/" would name the parent directory instead.

import os
import sys

assert "PROGDIR:" in sys.path

os.mkdir("RAM:zz_pkg")
for name in ("zz_mod.py", "zz_pkg/__init__.py", "zz_pkg/sub.py"):
    with open("RAM:" + name, "w") as f:
        f.write("value = %r\n" % name)

sys.path.append("RAM:")
try:
    import zz_mod
    import zz_pkg.sub

    assert zz_mod.value == "zz_mod.py"
    assert zz_pkg.value == "zz_pkg/__init__.py"
    assert zz_pkg.sub.value == "zz_pkg/sub.py"

    # __file__ has to be a path that open() and os.stat() accept.
    assert zz_mod.__file__ == "RAM:zz_mod.py", zz_mod.__file__
    assert zz_pkg.sub.__file__ == "RAM:zz_pkg/sub.py", zz_pkg.sub.__file__
    os.stat(zz_mod.__file__)
finally:
    sys.path.pop()
    for name in ("zz_mod.py", "zz_pkg/__init__.py", "zz_pkg/sub.py", "zz_pkg"):
        os.remove("RAM:" + name)

print("OK")

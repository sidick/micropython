#!/usr/bin/env python3
"""Run the Amiga port on a real Kickstart, in the Copperline emulator.

Boots AmigaOS with the port's binary on a Work: volume. By default there is
no window, and MicroPython's REPL, on the emulated serial port, is connected
to stdin and stdout, for use with run-tests.py and pyboard.py:

    cd tests
    ./run-tests.py -t "exec:../ports/amiga/tools/amiga-copperline.py" -d float

With --window it opens an emulator window with a Shell instead, for trying
out interactive features. The binary is run as "micropython".

Needs Copperline (https://copperline.dev/) and your own copy of AmigaOS,
given by these environment variables:

    AMIGA_COPPERLINE_BOOT_DIR  directory holding an installed, bootable
                               AmigaOS 3.1 or later (C, Libs, S and so on),
                               such as one made by
                               https://github.com/sidick/amibake
    AMIGA_COPPERLINE_ROM       the Kickstart ROM to go with it

Optional environment variables:

    AMIGA_VARIANT              standard (default) or 68020fpu
    AMISSL_RUNTIME             directory with AmiSSL's Libs/ and Certs/, for
                               TLS (see amiga-fetch-amissl-runtime.sh)
    COPPERLINE                 the emulator to run (default: copperline)
    AMIGA_COPPERLINE_ARGS      extra arguments for it

The boot volume is copied first, so nothing on it is changed.
"""

import argparse
import os
import pathlib
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

from amiga_serial import AmigaSerial, AmigaSerialError

PORT_DIR = pathlib.Path(__file__).resolve().parent.parent
TESTS_DIR = PORT_DIR.parent.parent / "tests"

# Bytes sent to the serial port are lost if the CPU is much slower than this, or
# the serial port much faster. Emulated time passes quickly, so the low rate
# doesn't slow the tests down.
CONFIG = """\
rom = "{rom}"

[machine]
profile = "A1200"

[cpu]
model = "68020"
fpu = true
clock_mhz = 400
jit = true

[memory]
z3 = "32M"

[hostsocket]
net = "host"

[[filesys]]
path = "{boot}"
volume = "System"
bootpri = 6

[[filesys]]
path = "{work}"
volume = "Work"

[[filesys]]
path = "{tests}"
volume = "mp"
readonly = true
"""

STARTUP = """
Path Work: ADD
Stack 32768
{amissl}CD {cwd}
{shell}
"""

# Limit on a run without a window, in emulated time, which is far more than the
# whole test suite needs.
RUN_SECONDS = 1000000


def fail(message):
    sys.exit("amiga-copperline.py: " + message)


def getenv_path(name):
    if name not in os.environ:
        fail(name + " is not set; see the start of this script")
    path = pathlib.Path(os.environ[name]).expanduser().resolve()
    if not path.exists():
        fail(f"{name}: {path} does not exist")
    return path


def make_volumes(tmp, window):
    """Set up the volumes and return the configuration file."""
    rom = getenv_path("AMIGA_COPPERLINE_ROM")
    source = getenv_path("AMIGA_COPPERLINE_BOOT_DIR")
    build = PORT_DIR / ("build-" + os.environ.get("AMIGA_VARIANT", "standard"))
    if not (build / "micropython").exists():
        fail(f"{build.name} has not been built; use amiga-build.sh")

    boot = tmp / "System"
    shutil.copytree(source, boot, symlinks=True)
    drivers = boot / "Devs" / "DOSDrivers"
    drivers.mkdir(exist_ok=True)
    shutil.copy(boot / "Storage" / "DOSDrivers" / "AUX", drivers)

    work = tmp / "Work"
    work.mkdir()
    shutil.copy(build / "micropython", work)
    if (build / "unittest").exists():
        shutil.copytree(build / "unittest", work / "unittest")

    amissl = ""
    if os.environ.get("AMISSL_RUNTIME"):
        shutil.copytree(getenv_path("AMISSL_RUNTIME"), work / "AmiSSL")
        amissl = "Assign AmiSSL: Work:AmiSSL\nAssign LIBS: AmiSSL:Libs ADD\n"

    # The current directory must not be mp:, or "import io" would find mp:io/.
    startup = STARTUP.format(
        amissl=amissl,
        cwd="Work:" if window else "RAM:",
        # Load Workbench first, or its window would hide the Shell's.
        shell="LoadWB\nWait 2\nNewShell CON:0/90/640/150/Shell/CLOSE"
        if window
        else "NewShell AUX:19200/8n1",
    )
    with open(boot / "S" / "User-Startup", "a") as f:
        f.write(startup)

    config = tmp / "copperline.toml"
    config.write_text(CONFIG.format(rom=rom, boot=boot, work=work, tests=TESTS_DIR))
    return config


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--window", action="store_true", help="open an emulator window")
    parser.add_argument(
        "--check", action="store_true", help="only check that everything needed is there"
    )
    args = parser.parse_args()

    emulator_name = os.environ.get("COPPERLINE", "copperline")
    if shutil.which(emulator_name) is None:
        fail(emulator_name + " not found; see https://copperline.dev/")

    # pyboard.py ends the program with SIGTERM; exit normally, to clean up.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))

    with tempfile.TemporaryDirectory(prefix="amiga-copperline.") as tmp:
        tmp = pathlib.Path(tmp).resolve()
        command = [emulator_name]
        # TLS needs the right date.
        command += ["--rtc-time", time.strftime("%Y-%m-%d %H:%M:%S")]
        config = make_volumes(tmp, args.window)
        if args.check:
            return 0
        command += ["--config", str(config)]
        command += shlex.split(os.environ.get("AMIGA_COPPERLINE_ARGS", ""))
        if args.window:
            return subprocess.call(command)

        # The screenshot is never taken; it is what makes the run headless.
        port = free_port()
        command += ["--noaudio", "--serial", "tcp"]
        command += ["--screenshot-after", str(RUN_SECONDS), str(tmp / "never.png")]
        # Left Amiga+B chooses the right-hand button of a system requester, so
        # that none can block the run for long.
        with open(tmp / "input", "w") as f:
            f.writelines(
                f"key-after {t} lami 400\nkey-after {t}.1 b 100\n"
                for t in range(30, RUN_SECONDS, 30)
            )
        command += ["--script", str(tmp / "input")]
        config.write_text(config.read_text() + f'\n[serial]\nlisten = "127.0.0.1:{port}"\n')
        with open(tmp / "copperline.log", "w+") as log:
            emulator = subprocess.Popen(
                command, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT
            )
            try:
                console = AmigaSerial("127.0.0.1", port, char_delay=0)
                console.wait_for_console(poll=1.0)
                console.enter_repl()
                console.bridge()
            except (OSError, AmigaSerialError) as er:
                log.seek(0)
                sys.stderr.write(log.read()[-2000:])
                fail(str(er))
            finally:
                emulator.terminate()
                emulator.wait()


if __name__ == "__main__":
    sys.exit(main())

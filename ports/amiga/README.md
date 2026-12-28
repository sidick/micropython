MicroPython port to AmigaOS 3.x
===============================

This is a port of MicroPython to AmigaOS 3.x running on Motorola 68k
processors (68020 and later). It produces a regular AmigaDOS executable
that runs from the Shell or by double-clicking from the Workbench. The
port targets Kickstart 3.0+ (V37+) and is built with the
m68k-amigaos GCC 16.2 toolchain.

Supported features include:

- REPL with line editing, history (persisted across runs via `ENVARC:`),
  Ctrl+C interrupt handling, and Workbench / Shell launch.
- 68k native code emitter (`@micropython.native`, `@micropython.viper`).
- Frozen modules baked into the binary plus on-disk imports via the
  AmigaDOS Volume:dir/file path convention.
- Dynamic heap growth via `AllocVec` / `FreeVec` against `MEMF_ANY`.
- Pythonic file I/O over AmigaOS `dos.library`, with the standard
  `os` surface (`chdir`, `getcwd`, `listdir`, `mkdir`, `remove`,
  `rename`, `rmdir`, `stat`, `statvfs`) plus port-specific
  `os.chmod` / `os.getprotect` and the `FIBF_*` protection-bit
  constants.
- AmigaOS-aware `os.path` (`join`, `split`, `splitext`, `basename`,
  `dirname`, `isabs`, `abspath`, `normpath`, `exists`, `isfile`,
  `isdir`) honouring `Volume:dir/file` semantics.
- The `amiga` module surfacing direct AmigaOS API access:
  - `amiga.Library` proxy with a `.fd`-driven trampoline that turns
    a library handle into Python-callable methods.
  - `amiga.intuition` — modal requesters (`easy_request`,
    `auto_request`, `message`) wrapping `intuition.library`'s
    `EasyRequestArgs`.
  - `amiga.asl` — file requester wrapping `asl.library`.
  - `amiga.icon` — `.info` file read / write / manipulation via
    `icon.library` (`DiskObject` with tooltype dict).
  - `amiga.catalog` — `locale.library` catalog lookup and the
    system language preference.
  - ARexx integration: inbound via `amiga.rexx_open` / `serve`,
    outbound via `amiga.rexx` / `RexxClient`, plus
    `rexx_exists` / `rexx_list` for introspection.
  - Volume / assign introspection (`amiga.volumes`, `amiga.assigns`)
    and AmigaDOS pattern matching (`amiga.match`).
  - `timer.device`-backed `time.ticks_ms` / `sleep_ms`.
  - Environment-variable integration: `os.getenv` / `putenv` /
    `unsetenv` map to AmigaDOS `GetVar` / `SetVar`, sharing the
    `ENV:` store with the AmigaShell.
- `socket` networking via `bsdsocket.library` (AmiTCP, MiamiDx,
  Roadshow, etc.), including `select.poll()` / `select.select()` over
  sockets (the socket's `MP_STREAM_POLL` ioctl is backed by a
  zero-timeout `WaitSelect()`).
- `asyncio` — the cooperative event loop, driven by `select.poll()`
  over `bsdsocket` and idling in `mp_event_wait` (no OS threads). Tasks,
  `sleep`, `gather`, `Event`/`Lock`, `wait_for`, and `open_connection`
  (plain TCP and TLS via `ssl=True`) all work.
- TLS / SSL via AmiSSL v6 (variant-gated; bundled with the standard
  variant, omitted from the size-optimised variants). Provides the
  upstream `ssl` surface: `ssl.SSLContext`, `ssl.OPENSSL_VERSION`, the
  module-level `ssl.wrap_socket(...)` legacy helper,
  `SSLContext.load_cert_chain`, `load_verify_locations` (file/dir or
  in-memory `cadata`), `verify_mode`, and `server_side` wrapping. Every
  TLS socket -- blocking (`urequests`), non-blocking (`asyncio`), server,
  or fileno-less (`io.BytesIO`) -- is driven through a single AmiSSL
  memory-BIO transport with a non-blocking, poll-aware read/write/ioctl
  state machine, so an `SSLSocket` is `select.poll()`-able. The full
  upstream `extmod/ssl_*` suite passes — `ssl_basic`, `ssl_ioctl`,
  `ssl_keycert`, `ssl_cadata`, `ssl_poll`, `ssl_sslcontext`, and both
  `ssl_sslcontext_verify_mode` tests — with `ssl_keycert_pkcs8` skipping
  (it is mbedTLS-only).
- `urequests` frozen HTTP / HTTPS client.
- `platform` module with CPython-shaped identity (`system`,
  `machine`, `release`, `python_version`, `platform`) plus
  `platform.amiga_info()` for a one-line AmigaOS summary
  (CPU / FPU / chipset / Kickstart / chip / fast memory).
- Arbitrary-precision integers (`mpz`) and double-precision floats, so
  integer maths grows past 64 bits like CPython rather than overflowing.

The port produces two build variants:

| Variant      | Target               | TLS  | Notes |
|--------------|----------------------|------|-------|
| `standard`   | 68020 + soft-float   | yes  | Default. Runs on any 68020+. |
| `68020fpu`   | 68020+ with FPU      | yes  | Hardware float: 68020/68030 with a 68881/68882, or a 68040. |

Building
--------

The MicroPython cross-compiler must be built first; it pre-compiles
the frozen modules to bytecode:

    $ make -C mpy-cross

This is run from the top-level repository directory. All other
commands below run from `ports/amiga/`.

The build requires the `m68k-amigaos-gcc` toolchain, GCC 16.2
([https://github.com/AmigaPorts/m68k-amigaos-gcc](https://github.com/AmigaPorts/m68k-amigaos-gcc)).
`m68k-amigaos-gcc` must be on your `PATH`, or set `CROSS_COMPILE` to its
full prefix.

To build the default `standard` variant:

    $ make

The binary appears as `build-standard/micropython`. Other variants
are selected with `VARIANT=`:

    $ make VARIANT=68020fpu

For a build that mirrors CI exactly, use the
`ports/amiga/tools/amiga-build.sh` Docker wrapper, which is also what CI
runs. It compiles the port with `amigadev/crosstools:m68k-amigaos`, and
`mpy-cross` with `ghcr.io/sidick/amiga-dev:2` because the crosstools
image has no native compiler:

    $ ports/amiga/tools/amiga-build.sh                   # both variants
    $ ports/amiga/tools/amiga-build.sh standard          # just one
    $ ports/amiga/tools/amiga-build.sh clean             # clean all build dirs

The TLS-enabled variants need the AmiSSL v6 SDK headers, fetched
automatically by `ports/amiga/tools/amiga-build.sh`. For a manual build outside
the Docker wrapper, set `AMISSL_SDK_DEV` to point at an extracted v5
SDK (or pass `MICROPY_PY_AMIGA_SSL=0` to disable TLS).

Deploying
---------

Copy the built binary to any AmigaOS volume. The `C:` assign is the
conventional location for command-line tools so they're on the
Shell's path:

    1> copy ports/amiga/build-standard/micropython c:micropython
    1> protect c:micropython rwed

`protect rwed` clears the default deny bits so the file is
readable, writable, executable, and deletable -- AmigaDOS
protection bits are inverted relative to Unix (set bit ⇒ denied).

If you installed into `C:` for Shell use only, you're done -- the
icon is purely a Workbench-launch convenience and isn't needed for
`micropython` invocations from the Shell.

For Workbench launch, a tool icon ships at
`ports/amiga/micropython.info`:

    1> copy ports/amiga/micropython.info c:micropython.info

A companion project icon ships at `ports/amiga/python_script.info`.
Copy it alongside any `.py` file (renamed to match) and
double-clicking from Workbench will launch `micropython` with that
script as the argument:

    1> copy ports/amiga/python_script.info work:my_script.py.info

The project icon's `default_tool` is `micropython`, so the binary
must be on the AmigaShell path (the `c:micropython` install above
satisfies that).

Tooltypes carry the launch-time defaults; the ones shipped are
disabled-by-default templates (wrapped in parentheses, the AmigaOS
convention for "documentation, edit to enable") plus an active
`DONOTWAIT`:

- `SCRIPT=<path>` — Python script to execute on launch.
- `HEAP=<bytes>` — initial garbage-collected heap size.
- `MAXHEAP=<bytes>` — upper bound for dynamic heap growth.
- `CON=<spec>` — override the console window opened on Workbench
  launch. Default is `CON:0/30/640/200/MicroPython/AUTO/CLOSE`;
  replace `AUTO/CLOSE` with `AUTO/CLOSE/WAIT` for one-shot SCRIPT=
  use so the window stays open after the script exits.

`ports/amiga/tools/amiga-make-icon.py` regenerates the icon from
`logo/1bit-logo.png` if you want to tweak the defaults.

The binary handles the AmigaDOS default-4 KiB Shell stack
internally via `StackSwap` to a 64 KiB scratch stack at entry, so
there's no need for a `Stack 65536` directive before invoking it.

Under emulation, mount the source tree (or a copy of the binary)
as a hard drive partition in your emulator's configuration. The
port is tested with AmigaOS 3.2 and AmiSSL in the Copperline
emulator (see [Testing](#testing)).

Running
-------

From the AmigaShell:

    1> micropython
    MicroPython v1.29.0-preview on 2026-05-31; Amiga with 68020
    Type "help()" for more information.
    >>> import platform
    >>> platform.amiga_info()
    'CPU: 68020 | FPU: 68882 | Chipset: AGA | Kickstart: 40.10 | Chip: 2025KB | Fast: 11860KB'
    >>> platform.platform()
    'AmigaOS-40.10-68020-MicroPython_1.29.0'

Pass a script as the first argument to run it directly:

    1> micropython hello.py
    Hello from AmigaOS!

`PROGDIR:` is added to `sys.path` automatically so a script can
`import` modules from the same directory as the executable.

For Workbench launch, set the `SCRIPT=` tooltype on the icon
to the path of the script to run; output and errors are sent to
a `CON:` console that opens automatically.

Testing
-------

The tests run on the host with
[volamos](https://github.com/sidick/volamos), which runs Amiga programs
directly, with no Kickstart ROM or AmigaOS files. With `volamos` on the
`PATH` and the port already built with `amiga-build.sh`:

    $ make -C ports/amiga test
    $ make -C ports/amiga test VARIANT=68020fpu

This runs the standard MicroPython test suite and the port's own tests in
`tests/ports/amiga/`, using `tests/run-tests.py`. Tests that are expected
to fail are excluded in the `Makefile`, with the reasons. Extra arguments
for `run-tests.py` go in `RUN_TESTS_EXTRA`, and `RUN_TESTS_DIRS` selects
which directories to run.

`make test_serial` runs the tests over the raw REPL instead, as they would
run on real hardware over a serial port.

`ports/amiga/tools/amiga-volamos-repl.sh` starts an interactive REPL.

The TLS tests also need AmiSSL, and a volamos newer than 0.28.0:

    $ make -C ports/amiga test \
        AMISSL_RUNTIME=$(ports/amiga/tools/amiga-fetch-amissl-runtime.sh)

Anything that depends on a real Kickstart or Workbench can be tested in
the [Copperline](https://copperline.dev/) emulator, with your own copy of
AmigaOS 3.1 or later. Give it an installed system, in a directory, and the
matching ROM:

    $ export AMIGA_COPPERLINE_BOOT_DIR=/path/to/system
    $ export AMIGA_COPPERLINE_ROM=/path/to/kickstart.rom
    $ make -C ports/amiga test_copperline

This runs the same tests as `make test_serial`, with no emulator window,
and takes the same options, including `AMISSL_RUNTIME`.

To try out interactive features, such as requesters, open a Workbench with
a Shell where `micropython` can be run:

    $ ports/amiga/tools/amiga-copperline.py --window

The [Amiga port testing](https://github.com/sidick/micropython/wiki/Amiga-port-testing)
wiki page has more detail.

Limitations
-----------

- `@micropython.native` and `@micropython.viper` are both fully supported
  (including `try`/`except`/`with`, nested functions, closures, generators,
  and viper integer/pointer ops). Viper holds only one local in a register
  (others spill to the stack — a performance, not correctness, limit), and
  `ptr16`/`ptr32` accesses use the machine's native big-endian byte order.
  See the
  [Amiga port design](https://github.com/sidick/micropython/wiki/Amiga-port-design)
  wiki page.
- TLS / SSL requires the AmiSSL v6 install at runtime (AmigaShell
  `Assign AmiSSL: SYS:AmiSSL` is the standard placement).
- With `ssl.CERT_REQUIRED`, `wrap_socket()` needs `server_hostname`, and
  the server's certificate must list that name (or IP address) as a
  subjectAltName. A certificate with only a common name is rejected.
- The 68000 (with software emulation of multiplication, etc.) is
  not a build target; the port assumes 68020 alignment-safe access
  and at least one MMU-friendly memory window.

Further reading
---------------

- [Amiga port design](https://github.com/sidick/micropython/wiki/Amiga-port-design)
  (wiki) — implementation log, phase history, design notes for
  each subsystem.
- [Amiga port testing](https://github.com/sidick/micropython/wiki/Amiga-port-testing)
  (wiki) — full testing runbook covering volamos, Copperline and
  CI.

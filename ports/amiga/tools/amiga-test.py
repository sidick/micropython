#!/usr/bin/env python3
"""Run the Amiga port's tests on the host, using volamos.

For each variant this runs the upstream test suite (tests/run-tests.py) and
then the port's own smoke tests (tests/ports/amiga/), with networking and TLS
enabled. Upstream failures listed in amiga-known-failures.txt are expected, so
only new ones are reported and make this script fail.

Usage, after building with amiga-build.sh:

    ports/amiga/tools/amiga-test.py                  # both variants
    ports/amiga/tools/amiga-test.py standard         # just one
    ports/amiga/tools/amiga-test.py --dirs float io  # only some directories

TLS needs AmiSSL, which is downloaded once into ~/.cache/amissl-runtime and
unpacked with the cross-compiler's Docker image. It also needs a volamos that
can load AmiSSL (0.28.0 can't). Without either, the tests that need TLS are
skipped, and the summary says so.

Environment: VOLAMOS selects the volamos binary, as for amiga-volamos-run.sh.
AMISSL_RUNTIME_DIR overrides the AmiSSL directory (containing Libs/ and
Certs/). AMIGA_CPU_ARGS and VOLAMOS_ARGS are passed on.
"""

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parents[2]
TESTS = ROOT / "tests"
WRAPPER = TOOLS / "amiga-volamos-run.sh"
KNOWN_FAILURES = TOOLS / "amiga-known-failures.txt"

VARIANTS = ("standard", "68020fpu")
DIRS = ("basics", "extmod", "float", "import", "io", "micropython", "misc", "stress", "unicode")

# Tests for features the port doesn't have, which don't skip themselves.
EXCLUDE = ("inlineasm", "machine_", "thread", "fun_code_lnotab", "native_marshal")

# Smoke tests take a second or two each; extreme_exc.py takes over 30.
SMOKE_TIMEOUT = 120
UPSTREAM_TIMEOUT = "180"

DOCKER_IMAGE = os.environ.get("AMIGA_DOCKER_IMAGE", "amigadev/crosstools:m68k-amigaos")
AMISSL_VERSION = "6.2"
AMISSL_SHA256 = "fc233211f4c47f8624eec6641297001fb5022da5563024a41059697de20215c3"
AMISSL_URL = (
    "https://github.com/jens-maus/amissl/releases/download/"
    f"{AMISSL_VERSION}/AmiSSL-{AMISSL_VERSION}-OS3.lha"
)


def fetch_amissl():
    """Return the directory holding AmiSSL's Libs/ and Certs/."""
    override = os.environ.get("AMISSL_RUNTIME_DIR")
    if override:
        return Path(override).resolve()
    dest = Path.home() / ".cache" / "amissl-runtime" / AMISSL_VERSION
    if dest.is_dir():
        return dest
    print(f"Fetching AmiSSL {AMISSL_VERSION}", flush=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        tmp = Path(tmp)
        with urllib.request.urlopen(AMISSL_URL, timeout=60) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != AMISSL_SHA256:
            raise RuntimeError("AmiSSL download has the wrong checksum")
        (tmp / "amissl.lha").write_bytes(data)
        cmd = ["docker", "run", "--rm", "--user", f"{os.getuid()}:{os.getgid()}"]
        cmd += ["-v", f"{tmp}:/w", "-w", "/w", DOCKER_IMAGE, "lha", "xq", "amissl.lha"]
        subprocess.run(cmd, check=True)
        libs = tmp / "AmiSSL" / "Libs" / "AmigaOS3"
        out = tmp / "out"
        shutil.copytree(libs / "AmiSSL" / "68020-40", out / "Libs" / "AmiSSL")
        shutil.copy(libs / "amisslmaster.library", out / "Libs")
        shutil.copytree(tmp / "AmiSSL" / "Certs", out / "Certs")
        out.rename(dest)
    return dest


def amiga_env(variant, amissl):
    env = dict(os.environ, AMIGA_VARIANT=variant, VOLAMOS_NET="1")
    env["MICROPY_MICROPYTHON"] = str(WRAPPER)
    env["MICROPY_TEST_TIMEOUT"] = UPSTREAM_TIMEOUT
    if amissl:
        # volamos splits VOLAMOS_ARGS on spaces, so the path can't have any.
        args = f"-V amissl_rt:{amissl} -a LIBS:amissl_rt:Libs -a AmiSSL:amissl_rt:"
        env["VOLAMOS_ARGS"] = f"{env.get('VOLAMOS_ARGS', '')} {args}".strip()
    return env


def run_script(path, env, timeout):
    """Run one script and return (exit code, output)."""
    try:
        p = subprocess.run(
            [WRAPPER, path],
            check=False,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as e:
        return None, (e.stdout or b"").decode(errors="replace") + "\nTIMEOUT"
    return p.returncode, p.stdout.decode(errors="replace")


def find_amissl(variant):
    """Return (AmiSSL directory, None), or (None, reason) if TLS can't work."""
    try:
        amissl = fetch_amissl()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as e:
        return None, f"couldn't get AmiSSL: {e}"
    if " " in str(amissl):
        return None, f"path contains a space: {amissl}"
    code, out = run_script(
        TESTS / "extmod" / "ssl_sslcontext.py", amiga_env(variant, amissl), SMOKE_TIMEOUT
    )
    if code == 0:
        return amissl, None
    return None, "AmiSSL doesn't load: " + (out.strip().splitlines() or ["no output"])[0][:200]


def load_known_failures(variant):
    known = {}
    for line in KNOWN_FAILURES.read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            test, which, reason = line.split(None, 2)
            if which in ("all", variant):
                known[test] = reason
    return known


def unittest_tests(dirs):
    """Tests needing the unittest module, which make run-tests.py abort."""
    pattern = re.compile(r"^\s*(import unittest|from unittest)", re.MULTILINE)
    for d in dirs:
        for path in sorted((TESTS / d).glob("*.py")):
            if pattern.search(path.read_text(errors="replace")):
                yield f"{d}/{path.name}"


def run_upstream(variant, dirs, amissl, jobs, result_dir):
    """Run the upstream suite. Return True if there were no surprises."""
    exclude = list(EXCLUDE) + [re.escape(t) for t in unittest_tests(dirs)]
    if not amissl:
        exclude.append("extmod/(ssl|tls)_")
    cmd = [sys.executable, "run-tests.py", f"-j{jobs}", "--result-dir", str(result_dir)]
    cmd += ["-e", "|".join(exclude), "-d", *dirs]
    log = result_dir / "run-tests.log"
    with log.open("wb") as f:
        subprocess.run(
            cmd,
            check=False,
            cwd=TESTS,
            env=amiga_env(variant, amissl),
            stdout=f,
            stderr=subprocess.STDOUT,
        )
    results_file = result_dir / "_results.json"
    if not results_file.exists():
        print("  upstream: run-tests.py did not finish:")
        for line in log.read_text(errors="replace").splitlines()[-5:]:
            print("    " + line)
        return False

    status = {r[0]: r[1] for r in json.loads(results_file.read_text())["results"]}
    failed = {t for t, s in status.items() if s == "fail"}
    passed = {t for t, s in status.items() if s == "pass"}
    known = load_known_failures(variant)
    new = sorted(failed - known.keys())
    print(
        f"  upstream: {len(passed)} passed, {len(failed) - len(new)} known failures, "
        f"{len(new)} new failures, {sum(s == 'skip' for s in status.values())} skipped"
    )
    for test in new:
        print(f"    FAIL {test}")
    for test in sorted(passed & known.keys()):
        print(f"    now passes, remove from {KNOWN_FAILURES.name}: {test}")
    return bool(passed) and not new


def run_smoke(variant, amissl, jobs):
    """Run the port's smoke tests. Return True if they all passed."""
    env = amiga_env(variant, amissl)
    tests = sorted((TESTS / "ports" / "amiga").glob("test_*.py"))
    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        results = list(pool.map(lambda t: run_script(t, env, SMOKE_TIMEOUT), tests))
    failed = 0
    for test, (code, out) in zip(tests, results):
        lines = out.split("\n")
        lines = [line.strip() for line in lines if line.strip()] or ["no output"]
        if code != 0 or lines[-1] != "OK":
            failed += 1
            print(f"    FAIL {test.name}: {lines[-1][:200]}")
    print(f"  smoke: {len(tests) - failed} passed, {failed} failed")
    return not failed


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("variants", nargs="*", metavar="variant", help="default: all")
    parser.add_argument("--dirs", nargs="+", default=DIRS, help="upstream test directories")
    parser.add_argument("--no-tls", action="store_true", help="don't fetch or use AmiSSL")
    parser.add_argument("-j", "--jobs", type=int, default=min(8, os.cpu_count() or 1))
    args = parser.parse_args()
    variants = args.variants or VARIANTS
    for v in variants:
        if v not in VARIANTS:
            parser.error(f"unknown variant '{v}' (known: {', '.join(VARIANTS)})")
        if not (ROOT / "ports" / "amiga" / f"build-{v}" / "micropython").exists():
            parser.error(f"{v} is not built; run ports/amiga/tools/amiga-build.sh {v}")
    for d in args.dirs:
        if not (TESTS / d).is_dir():
            parser.error(f"no such directory: tests/{d}")

    amissl, no_tls = (None, "--no-tls") if args.no_tls else find_amissl(variants[0])
    if no_tls:
        print(f"TLS tests will be skipped ({no_tls})", flush=True)

    results = Path(tempfile.mkdtemp(prefix="amiga-test-"))
    ok = True
    for v in variants:
        print(f"{v}:", flush=True)
        (results / v).mkdir()
        ok &= run_upstream(v, args.dirs, amissl, args.jobs, results / v)
        sys.stdout.flush()
        ok &= run_smoke(v, amissl, args.jobs)
        sys.stdout.flush()

    if ok:
        shutil.rmtree(results)
        print("PASSED" + (" (TLS not tested)" if no_tls else ""))
    else:
        print(f"FAILED: logs and output are in {results}")
    sys.exit(not ok)


if __name__ == "__main__":
    main()

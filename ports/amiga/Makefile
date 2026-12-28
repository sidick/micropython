# Select the variant to build for.
ifdef VARIANT_DIR
VARIANT ?= $(notdir $(VARIANT_DIR:/=))
else
VARIANT ?= standard
VARIANT_DIR ?= variants/$(VARIANT)
endif

ifeq ($(wildcard $(VARIANT_DIR)/.),)
$(error Invalid VARIANT specified: $(VARIANT_DIR))
endif

# Build directory tracks the variant name unless overridden.
BUILD ?= build-$(VARIANT)
PROG  = micropython

include ../../py/mkenv.mk

# Cross-compile with m68k-amigaos GCC 16.2
# (https://github.com/AmigaPorts/m68k-amigaos-gcc).
CROSS_COMPILE ?= m68k-amigaos-

# qstr definitions (must come before including py.mk)
QSTR_DEFS = qstrdefsport.h
QSTR_GLOBAL_DEPENDENCIES += $(VARIANT_DIR)/mpconfigvariant.h

# Frozen Python modules: ports/amiga/modules/amiga.py wraps the
# C-side _amiga module and exposes the Library proxy on top of
# the .fd-derived signature table in modules/_amiga_fd.py.
FROZEN_MANIFEST ?= manifest.py
# Frozen integer literals (e.g. the 0x8000_0000-class AmigaOS tags in
# modules/_amiga_tags.py) must be encoded in the same long-int format as
# MICROPY_LONGINT_IMPL or frozen_content.c's #error trips. This port uses
# mpz; changing either side needs a clean build so frozen_content.c is
# regenerated.
MPY_TOOL_FLAGS ?= -mlongint-impl=mpz

# Variant-supplied knobs. Each variant's mpconfigvariant.mk defines:
#   AMIGA_CPU_FLAGS    — CPU/FPU selection, e.g. '-m68020 -msoft-float'
#   AMIGA_FLOAT_WRAPS  — soft-float libgcc wraps (empty for FPU variants)
# The libm wraps below apply unconditionally — those are clib2/libnix
# math-lib bugs that aren't FPU-related.
include $(VARIANT_DIR)/mpconfigvariant.mk

# Phase 39 step 4: Berkeley DB btree. This is a make variable (not just
# a C macro) because extmod.mk gates the lib/berkeley-db-1.xx source
# list and -I include path on it. Must be set before extmod.mk below.
MICROPY_PY_BTREE = 1

# The cross-compiler image has no native g++ to build py/gccplugin.mk's plugin.
MICROPY_USE_COMPILER_PLUGIN ?= none

# include py core make definitions
include $(TOP)/py/py.mk
include $(TOP)/extmod/extmod.mk

GIT_SUBMODULES += lib/axtls lib/berkeley-db-1.xx

# Note: bebbo gcc 6.5 ICEs on -malign-int (its global 32-bit alignment
# flag), so struct alignment for mp_obj_t (which requires 4-byte alignment
# for the tagged-pointer encoding) is enforced via MICROPY_OBJ_BASE_ALIGNMENT
# in mpconfigport.h.

INC += -I.
INC += -I$(TOP)
INC += -I$(BUILD)
INC += -I$(VARIANT_DIR)
# axtls crypto headers for the upstream modhashlib.c MD5/SHA1 path.
# We only compile lib/axtls/crypto/{md5,sha1}.c -- the rest of axtls
# stays out of the build because MICROPY_PY_SSL=0 in this port.
# axtls-include comes first so our minimal axtls_os_port.h shim shadows
# the upstream one (whose arpa/inet.h pull collides with AmigaOS
# exec/types.h BYTE/WORD); we still want extmod/axtls-include's config.h.
INC += -I./axtls-include
INC += -I$(TOP)/lib/axtls/ssl
INC += -I$(TOP)/lib/axtls/crypto
INC += -I$(TOP)/extmod/axtls-include

CFLAGS += $(INC) $(AMIGA_CPU_FLAGS) -Wall -Wextra -Wno-unused-parameter -std=gnu99

CFLAGS += -g
ifeq ($(DEBUG), 1)
CFLAGS += -O0
else
CFLAGS += -Os -DNDEBUG -fdata-sections -ffunction-sections
endif

LDFLAGS += $(AMIGA_CPU_FLAGS) -lm

# clib2's __eqdf2.o packs every double-comparison helper together with
# __muldf3 / __floatsidf / etc, so we can't simply redefine the broken
# comparison functions in floatconv.c (multi-def at link time when
# clib2 pulls in __eqdf2.o for __muldf3). --wrap diverts the calls to
# our amiga_dbl_* implementations without us having to take over the
# rest of the object. See ports/amiga/floatconv.c for the why.
# FPU variants skip this (gcc emits FPU compare instructions directly).
LDFLAGS += $(AMIGA_FLOAT_WRAPS)
# libnix pow(-1, NaN) returns 1.0 (CPython expects NaN) and tgamma(-inf)
# returns +inf (CPython raises ValueError). See floatconv.c. These are
# math-library bugs, not soft-float bugs — applies to all variants.
LDFLAGS += -Wl,--wrap=pow,--wrap=tgamma

# AmiSSL v6 TLS (Phase 28). Every variant inherits the default and
# links -lamisslstubs. The SDK headers and the libamisslstubs.a archive
# come from the host cache populated by ports/amiga/tools/amiga-fetch-amissl-sdk.sh
# and bind-mounted into the container at /amissl-cache. Override
# AMISSL_SDK_DEV when building natively against a different install.
MICROPY_PY_AMIGA_SSL ?= 1
ifneq ($(MAKECMDGOALS),)
ifeq ($(filter-out test test_serial test_copperline,$(MAKECMDGOALS)),)
# These only run a binary that is already built, so they don't need the SDK.
MICROPY_PY_AMIGA_SSL = 0
endif
endif
AMISSL_SDK_DEV ?= /amissl-cache/latest/AmiSSL/Developer

ifeq ($(MICROPY_PY_AMIGA_SSL),1)
ifeq ($(wildcard $(AMISSL_SDK_DEV)/include/openssl/ssl.h),)
$(error MICROPY_PY_AMIGA_SSL=1 but AmiSSL SDK not found at \
  $(AMISSL_SDK_DEV)/include/openssl/ssl.h. Run ports/amiga/tools/amiga-fetch-amissl-sdk.sh \
  first, override AMISSL_SDK_DEV, or pass MICROPY_PY_AMIGA_SSL=0)
endif
CFLAGS += -I$(AMISSL_SDK_DEV)/include -DMICROPY_PY_AMIGA_SSL=1
LDFLAGS += -L$(AMISSL_SDK_DEV)/lib/AmigaOS3 -lamisslstubs
else
CFLAGS += -DMICROPY_PY_AMIGA_SSL=0
endif

# Allow callers (CI, manual invocations) to inject extra include /
# library paths without editing the Makefile. Mirrors the convention
# in ports/unix.
CFLAGS  += $(CFLAGS_EXTRA)
LDFLAGS += $(LDFLAGS_EXTRA)

# shared/libc/printf.c uses __attribute__((alias)) which bebbo GCC doesn't
# support on AmigaOS. clib2 provides vsnprintf natively so drop this file.
SRC_EXTMOD_C := $(filter-out shared/libc/printf.c, $(SRC_EXTMOD_C))

SRC_C = \
	main.c \
	mphalport.c \
	amiga_history.c \
	amiga_timer.c \
	modamiga.c \
	modintuition.c \
	modasl.c \
	modicon.c \
	modcatalog.c \
	modosamiga.c \
	vfs_amiga.c \
	modsocket.c \
	sysstdio.c \
	floatconv.c \
	lib/axtls/crypto/md5.c \
	lib/axtls/crypto/sha1.c \
	shared/readline/readline.c \
	shared/runtime/pyexec.c \
	shared/runtime/stdout_helpers.c \
	shared/runtime/interrupt_char.c \
	shared/timeutils/timeutils.c \

ifeq ($(MICROPY_PY_AMIGA_SSL),1)
SRC_C += amiga_ssl.c modssl.c
endif

SRC_QSTR += shared/readline/readline.c shared/runtime/pyexec.c vfs_amiga.c modamiga.c modintuition.c modasl.c modicon.c modcatalog.c modosamiga.c modsocket.c sysstdio.c modtime.c
ifeq ($(MICROPY_PY_AMIGA_SSL),1)
SRC_QSTR += modssl.c
endif

SRC_S = \
	amiga_lib_call.S \

OBJ = $(PY_O)
OBJ += $(addprefix $(BUILD)/, $(SRC_C:.c=.o))
OBJ += $(addprefix $(BUILD)/, $(SRC_S:.S=.o))

# axtls's MD5/SHA1 sources are older C with style choices our -Wall -Wextra
# build flags would otherwise reject. Mirrors extmod.mk's per-file rule.
$(BUILD)/lib/axtls/%.o: CFLAGS += -Wno-all -Wno-unused-parameter -Wno-uninitialized -Wno-sign-compare -Wno-old-style-definition

# Correct the paths of imported files, see amiga_import_path() in vfs_amiga.c.
$(BUILD)/py/builtinimport.o: CFLAGS += -Dqstr_from_str=amiga_import_qstr_from_str

all: $(BUILD)/$(PROG)

$(BUILD)/$(PROG): $(OBJ)
	$(ECHO) "LINK $@"
	$(Q)$(CC) $(LDFLAGS) -o $@ $^
	$(Q)$(SIZE) $@

include $(TOP)/py/mkrules.mk

################################################################################
# Testing, on the host with volamos (https://github.com/sidick/volamos), or on a
# real Kickstart with Copperline (https://copperline.dev/).
#
# The targets run the binary for VARIANT, which must already have been built
# with tools/amiga-build.sh:
#   make test             run each test as a script, in parallel
#   make test_serial      run the tests over the raw REPL, as on real hardware
#   make test_copperline  the same, but in Copperline; this needs a copy of
#                         AmigaOS, see tools/amiga-copperline.py
#
# AMISSL_RUNTIME       AmiSSL's files, to include the TLS tests; get them with
#                      tools/amiga-fetch-amissl-runtime.sh. Needs a volamos
#                      newer than 0.28.0.
# RUN_TESTS_DIRS       test directories to run; "." is run-tests.py's default set
#                      for the target, which includes ports/amiga
# RUN_TESTS_EXTRA      extra arguments for run-tests.py

.PHONY: test test_serial test_copperline

VOLAMOS_RUN = $(abspath tools/amiga-volamos-run.sh)
RUN_TESTS_ENV = AMIGA_VARIANT=$(VARIANT) VOLAMOS_NET=1 AMISSL_RUNTIME="$(AMISSL_RUNTIME)"
RUN_TESTS_ENV += MICROPY_TEST_TIMEOUT=$(or $(MICROPY_TEST_TIMEOUT),180)

# m68k aligns ints in structs to 2 bytes, not 4.
RUN_TESTS_SKIP += -e basics/struct1.py
# repr() is not exact, and the float parser can be 1 ulp low.
RUN_TESTS_SKIP += -e float/float_format_accuracy.py -e 'float/float_parse(_doubleprec)?.py'
ifeq ($(VARIANT),standard)
RUN_TESTS_SKIP += -e float/complex1.py -e micropython/const_float.py
endif
# ptr16 and ptr32 are big-endian.
RUN_TESTS_SKIP += -e 'micropython/viper_ptr(16_load|(16|32)_(load|store)_boundary).py'
# These compare paths, which the volamos wrapper changes.
RUN_TESTS_SKIP += -e basics/sys_path.py -e import/import_file.py -e io/argv.py
# CPython 3.15 changed the behaviour that this test compares against.
ifeq ($(shell $(or $(MICROPY_CPYTHON3),python3) -c 'import sys; print(sys.version_info >= (3, 15))'),True)
RUN_TESTS_SKIP += -e basics/string_format_modulo.py
endif
ifeq ($(AMISSL_RUNTIME),)
RUN_TESTS_SKIP += -e extmod/ssl_
endif

test: RUN_TESTS_DIRS ?= . import io
test: $(BUILD)/unittest/__init__.py
	cd $(TOP)/tests && $(RUN_TESTS_ENV) MICROPY_MICROPYTHON=$(VOLAMOS_RUN) \
		./run-tests.py -d $(RUN_TESTS_DIRS) $(RUN_TESTS_SKIP) $(RUN_TESTS_EXTRA)

# volamos only sends an incomplete line, such as the raw REPL's prompt, to a
# pipe straight away if --timeout is given. The current directory must not be
# tests/, or "import io" would find tests/io/. The import and io tests are left
# out because they need their data files on the target.
test_serial test_copperline: RUN_TESTS_DIRS ?= .
# sys.atexit() handlers run after the raw REPL has returned the test's output.
test_serial test_copperline: RUN_TESTS_SKIP += -e misc/sys_atexit.py
test_serial: $(BUILD)/unittest/__init__.py
	cd $(TOP)/tests && $(RUN_TESTS_ENV) AMIGA_CWD=RAM: VOLAMOS_ARGS="$(VOLAMOS_ARGS) --timeout 7200" \
		./run-tests.py -t "exec:$(VOLAMOS_RUN)" -d $(RUN_TESTS_DIRS) $(RUN_TESTS_SKIP) $(RUN_TESTS_EXTRA)

# The system time only advances every 20 ms on a real Kickstart.
test_copperline: RUN_TESTS_SKIP += -e extmod/time_time_ns.py
# Printing to the serial port takes longer than the delays in these tests.
test_copperline: RUN_TESTS_SKIP += -e 'extmod/asyncio_(gather_notimpl|wait_for).py'
# Check the setup first, as run-tests.py waits forever if the program can't start.
COPPERLINE_RUN = $(abspath tools/amiga-copperline.py)
test_copperline: $(BUILD)/unittest/__init__.py
	$(RUN_TESTS_ENV) $(COPPERLINE_RUN) --check
	cd $(TOP)/tests && $(RUN_TESTS_ENV) \
		./run-tests.py -t "exec:$(COPPERLINE_RUN)" -d $(RUN_TESTS_DIRS) $(RUN_TESTS_SKIP) $(RUN_TESTS_EXTRA)

# Some tests import unittest, which is found here through PROGDIR:.
$(BUILD)/unittest/__init__.py: $(TOP)/lib/micropython-lib/python-stdlib/unittest/unittest/__init__.py
	$(Q)$(MKDIR) -p $(dir $@)
	$(Q)$(CP) $< $@

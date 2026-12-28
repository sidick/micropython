#!/usr/bin/env bash
# ports/amiga/tools/amiga-build.sh — build the Amiga port inside the same Docker
# container CI uses, so local and CI binaries are identical.
#
# Usage:
#   ports/amiga/tools/amiga-build.sh                       # build all three variants
#   ports/amiga/tools/amiga-build.sh standard              # build one
#   ports/amiga/tools/amiga-build.sh standard 68040        # build several
#   ports/amiga/tools/amiga-build.sh clean                 # clean all variant build dirs
#
# Environment:
#   AMIGA_DOCKER_IMAGE   cross-compiler image (default: amigadev/crosstools:m68k-amigaos)
#   HOST_DOCKER_IMAGE    image with a native gcc, used only to build mpy-cross
#                        (default: ghcr.io/sidick/amiga-dev:2). Needed because
#                        'gcc' in the crosstools image is the cross-compiler.
#                        mpy-cross then runs inside the crosstools image, so
#                        this image's glibc must not be newer than that one's.
#
# Output goes to the standard ports/amiga/build-<variant>/ paths, so
# ports/amiga/tools/amiga-volamos-run.sh and friends find the binaries unchanged.
#
# Files created inside the container are owned by the host user (via
# --user), so no root-owned artifacts end up in the working tree.
#
# The image is multi-arch and runs natively on both amd64 and arm64 hosts.
# make can't tell that existing objects came from a different compiler or
# host architecture, so each build directory records the toolchain that
# filled it (.toolchain) and is cleaned first when that has changed. This
# includes mpy-cross/build/, which holds Linux ELF binaries: a native macOS
# build puts Mach-O there without a stamp, so run
# 'ports/amiga/tools/amiga-build.sh clean' when switching to or from one.
#
# The AmiSSL v5 SDK is fetched into a host-side cache (default
# $HOME/.cache/amissl-sdk, override with AMISSL_CACHE_DIR) on each
# build. The cache is bind-mounted into the container at
# /amissl-cache; ports/amiga/tools/amiga-fetch-amissl-sdk.sh runs first thing
# inside the container and short-circuits in ~0.25 s once cached.
# Phase 28 build rules pick up the SDK paths from there; today's
# variants don't consume the SDK but the fetcher still runs so the
# cache is warm by the time Phase 28 code lands.

set -euo pipefail

IMAGE="${AMIGA_DOCKER_IMAGE:-amigadev/crosstools:m68k-amigaos}"
HOST_IMAGE="${HOST_DOCKER_IMAGE:-ghcr.io/sidick/amiga-dev:2}"
REPO_DIR=$(cd "$(dirname "$0")/../../.." && pwd)
AMISSL_CACHE_DIR="${AMISSL_CACHE_DIR:-$HOME/.cache/amissl-sdk}"
mkdir -p "$AMISSL_CACHE_DIR"
ALL_VARIANTS=(standard 68020fpu 68040)

# run_in_container <image> <script>
run_in_container() {
    docker run --rm \
        --user "$(id -u):$(id -g)" \
        -e HOME=/tmp \
        -e AMISSL_CACHE_DIR=/amissl-cache \
        -v "$REPO_DIR":/workspace -w /workspace \
        -v "$AMISSL_CACHE_DIR":/amissl-cache \
        "$1" \
        bash -c "$2"
}

if [ $# -ge 1 ] && [ "$1" = "clean" ]; then
    cmds='git config --global --add safe.directory /workspace; '
    cmds+='make -C mpy-cross clean; '
    for v in "${ALL_VARIANTS[@]}"; do
        cmds+="make -C ports/amiga VARIANT=$v clean; "
    done
    run_in_container "$IMAGE" "$cmds"
    exit 0
fi

if [ $# -eq 0 ]; then
    variants=("${ALL_VARIANTS[@]}")
else
    variants=("$@")
fi

# Validate variant names before launching the container.
for v in "${variants[@]}"; do
    case " ${ALL_VARIANTS[*]} " in
        *" $v "*) ;;
        *)
            echo "amiga-build.sh: unknown variant '$v' (known: ${ALL_VARIANTS[*]})" >&2
            exit 2
            ;;
    esac
done

# check_stamp <compiler> <build dir> <make args for clean...>
stamp_fn='
    set -e
    git config --global --add safe.directory /workspace
    check_stamp() {
        toolchain="$(uname -m) $("$1" --version | head -n 1)"; dir=$2; shift 2
        if [ -d "$dir" ] && [ "$(cat "$dir/.toolchain" 2>/dev/null)" != "$toolchain" ]; then
            echo "=== Toolchain changed, cleaning $dir ==="
            make "$@" clean
        fi
        mkdir -p "$dir"
        echo "$toolchain" > "$dir/.toolchain"
    }
'

run_in_container "$HOST_IMAGE" "$stamp_fn"'
    check_stamp gcc mpy-cross/build -C mpy-cross
    make -C mpy-cross -j$(nproc)
'

build_script="$stamp_fn"'
    ports/amiga/tools/amiga-fetch-amissl-sdk.sh >/dev/null
    make -C ports/amiga submodules
'
for v in "${variants[@]}"; do
    build_script+="
    echo '=== Building $v ==='
    check_stamp m68k-amigaos-gcc ports/amiga/build-$v -C ports/amiga VARIANT=$v
    make -C ports/amiga VARIANT=$v -j\$(nproc)
"
done

run_in_container "$IMAGE" "$build_script"

#!/usr/bin/env bash
# ports/amiga/tools/amiga-fetch-amissl-runtime.sh — fetch the AmiSSL v6
# libraries and CA certificates, for running the TLS tests under volamos.
#
# Prints the directory to pass as AMISSL_RUNTIME, which holds Libs/ and
# Certs/. It is downloaded once, and unpacked with the lha in the
# cross-compiler image, so only curl and docker are needed on the host.
#
#   make -C ports/amiga test AMISSL_RUNTIME=$(ports/amiga/tools/amiga-fetch-amissl-runtime.sh)
#
# Environment:
#   AMISSL_RUNTIME_CACHE   cache root (default $HOME/.cache/amissl-runtime)
#   AMIGA_DOCKER_IMAGE     image to unpack with (default: amigadev/crosstools:m68k-amigaos)

set -euo pipefail

VERSION=6.2
SHA256=fc233211f4c47f8624eec6641297001fb5022da5563024a41059697de20215c3
IMAGE="${AMIGA_DOCKER_IMAGE:-amigadev/crosstools:m68k-amigaos}"
CACHE="${AMISSL_RUNTIME_CACHE:-$HOME/.cache/amissl-runtime}"

if [ ! -d "$CACHE/$VERSION" ]; then
    mkdir -p "$CACHE"
    tmp="$(mktemp -d "$CACHE/tmp.XXXXXX")"
    trap 'rm -rf "$tmp"' EXIT
    curl -fsSL --retry 3 -o "$tmp/amissl.lha" \
        "https://github.com/jens-maus/amissl/releases/download/$VERSION/AmiSSL-$VERSION-OS3.lha"
    if command -v sha256sum >/dev/null 2>&1; then
        got="$(sha256sum "$tmp/amissl.lha")"
    else
        got="$(shasum -a 256 "$tmp/amissl.lha")"
    fi
    if [ "${got%% *}" != "$SHA256" ]; then
        echo "amiga-fetch-amissl-runtime.sh: checksum mismatch" >&2
        exit 1
    fi
    docker run --rm --user "$(id -u):$(id -g)" -v "$tmp":/work -w /work "$IMAGE" \
        lha xq amissl.lha >&2
    mkdir -p "$tmp/out/Libs"
    cp -R "$tmp/AmiSSL/Libs/AmigaOS3/AmiSSL/68020-40" "$tmp/out/Libs/AmiSSL"
    cp "$tmp/AmiSSL/Libs/AmigaOS3/amisslmaster.library" "$tmp/out/Libs/"
    cp -R "$tmp/AmiSSL/Certs" "$tmp/out/Certs"
    mv "$tmp/out" "$CACHE/$VERSION"
fi

echo "$CACHE/$VERSION"

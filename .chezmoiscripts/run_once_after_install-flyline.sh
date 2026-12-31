#!/bin/bash
# Bootstrap HalFrgrd/flyline (libflyline.so) without touching ~/.bashrc.
# Failure leaves this run-once script eligible to retry on the next apply.
set -eu

INSTALL_DIR="${FLYLINE_INSTALL_DIR:-$HOME/.local/lib}"

case "$(uname -s)" in
    Linux)
        LIB_NAME="libflyline.so"
        if ldd --version 2>&1 | grep -qi musl; then
            LIBC="musl"
        else
            LIBC="gnu"
        fi
        ;;
    Darwin)
        LIB_NAME="libflyline.dylib"
        LIBC=""
        ;;
    *)
        printf 'flyline: unsupported OS: %s\n' "$(uname -s)" >&2
        exit 1
        ;;
esac

case "$(uname -m)" in
    x86_64|amd64) ARCH="x86_64" ;;
    aarch64|arm64) ARCH="aarch64" ;;
    *)
        printf 'flyline: unsupported architecture: %s\n' "$(uname -m)" >&2
        exit 1
        ;;
esac

if [ -n "$LIBC" ]; then
    TARGET="${ARCH}-unknown-linux-${LIBC}"
else
    TARGET="${ARCH}-apple-darwin"
fi

# Fast path when a loadable flyline library is already installed.
if [ -r "$INSTALL_DIR/$LIB_NAME" ] \
    && bash --noprofile --norc -ic 'enable -f "$1" flyline' _ "$INSTALL_DIR/$LIB_NAME" >/dev/null 2>&1; then
    exit 0
fi

command -v curl >/dev/null 2>&1 || {
    printf 'flyline: curl is required to download release artifacts\n' >&2
    exit 1
}

if [ -n "${FLYLINE_INSTALL_VERSION:-}" ]; then
    VERSION="$FLYLINE_INSTALL_VERSION"
else
    VERSION=""
    if command -v gh >/dev/null 2>&1; then
        VERSION="$(gh release view -R HalFrgrd/flyline --json tagName --jq .tagName 2>/dev/null || true)"
    fi
    if [ -z "$VERSION" ]; then
        VERSION="$(curl -fsSL https://api.github.com/repos/HalFrgrd/flyline/releases/latest \
            | python3 -c 'import json, sys; print(json.load(sys.stdin)["tag_name"])')"
    fi
fi

if [ -z "$VERSION" ]; then
    printf 'flyline: failed to resolve release version\n' >&2
    exit 1
fi

ARCHIVE="libflyline-${VERSION}-${TARGET}.tar.gz"
ARCHIVE_SHA256="${ARCHIVE}.sha256"
BASE_URL="https://github.com/HalFrgrd/flyline/releases/download/${VERSION}"

tmp_dir="$(mktemp -d)"
cleanup() {
    [ -n "${tmp_dir:-}" ] && rm -rf "${tmp_dir:?}"
}
trap cleanup EXIT

curl -fsSL "${BASE_URL}/${ARCHIVE}" -o "$tmp_dir/$ARCHIVE"
curl -fsSL "${BASE_URL}/${ARCHIVE_SHA256}" -o "$tmp_dir/$ARCHIVE_SHA256"

if command -v sha256sum >/dev/null 2>&1; then
    (cd "$tmp_dir" && sha256sum -c "$ARCHIVE_SHA256" >/dev/null)
elif command -v shasum >/dev/null 2>&1; then
    (cd "$tmp_dir" && shasum -a 256 -c "$ARCHIVE_SHA256" >/dev/null)
else
    printf 'flyline: sha256sum or shasum is required to verify checksum\n' >&2
    exit 1
fi

mkdir -p "$INSTALL_DIR"
tar xzf "$tmp_dir/$ARCHIVE" -C "$INSTALL_DIR"

version_no_v="${VERSION#v}"
lib_versioned="${LIB_NAME}.${version_no_v}"
if [ -f "$INSTALL_DIR/$lib_versioned" ]; then
    ln -sfn "$lib_versioned" "$INSTALL_DIR/$LIB_NAME"
elif [ ! -f "$INSTALL_DIR/$LIB_NAME" ]; then
    printf 'flyline: expected %s or %s in %s after extraction\n' "$lib_versioned" "$LIB_NAME" "$INSTALL_DIR" >&2
    exit 1
fi

if ! load_err="$(bash --noprofile --norc -ic 'enable -f "$1" flyline' _ "$INSTALL_DIR/$LIB_NAME" 2>&1)"; then
    printf 'flyline: failed to load %s via enable -f:\n%s\n' "$INSTALL_DIR/$LIB_NAME" "$load_err" >&2
    exit 1
fi

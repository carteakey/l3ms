#!/usr/bin/env bash
# check-engine-updates.sh
# -----------------------
# Read-only upstream check across active vendor/ engine checkouts in L3MS.
# Fetches git remotes (unless --no-fetch is passed) so L3MS Overview's `+N`
# upstream distance indicators stay current without modifying working trees
# or restarting live servers.
#
# Usage:
#   maintenance/check-engine-updates.sh [--no-fetch]

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DO_FETCH=1

for arg in "$@"; do
    case "$arg" in
        --no-fetch) DO_FETCH=0 ;;
        --help|-h)
            sed -n '2,10p' "$0" | sed 's/^# \?//'
            exit 0
            ;;
        *)
            echo "ERROR: unknown option: $arg" >&2
            exit 1
            ;;
    esac
done

echo "=== L3MS Engine Upstream Audit ($(date '+%Y-%m-%d %H:%M:%S')) ==="

check_git_dir() {
    local dir="$1"
    local name
    name="$(basename "$dir")"
    if [ ! -d "$dir/.git" ]; then
        return 0
    fi
    if [ "$DO_FETCH" = "1" ]; then
        git -C "$dir" fetch --quiet --all --prune 2>/dev/null || echo "WARN: fetch failed for $name" >&2
    fi
    local head desc upstream behind dirty
    head="$(git -C "$dir" rev-parse --short HEAD 2>/dev/null || echo '?')"
    desc="$(git -C "$dir" describe --tags --always 2>/dev/null || echo "$head")"
    dirty=""
    if [ -n "$(git -C "$dir" status --porcelain 2>/dev/null)" ]; then
        dirty=" [dirty]"
    fi
    upstream=""
    for ref in upstream/main origin/master origin/main; do
        if git -C "$dir" rev-parse --verify -q "$ref" >/dev/null 2>&1; then
            upstream="$ref"
            break
        fi
    done
    if [ -n "$upstream" ]; then
        behind="$(git -C "$dir" rev-list --count "HEAD..$upstream" 2>/dev/null || echo '?')"
        printf "  %-26s %-28s behind %-15s +%s%s\n" "$name" "$desc" "$upstream" "$behind" "$dirty"
    else
        printf "  %-26s %-28s (no tracked upstream)%s\n" "$name" "$desc" "$dirty"
    fi
}

check_bundle_dir() {
    local dir="$1"
    local name
    name="$(basename "$dir")"
    if [ -f "$dir/BUILD.json" ]; then
        local ver
        ver="$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d.get("version","?"))' "$dir/BUILD.json" 2>/dev/null || echo '?')"
        printf "  %-26s bundle %-21s (updates via strata update)\n" "$name" "$ver"
    fi
}

# audio.cpp is an unpacked release named after its version, with no git history.
check_audio_release() {
    local dir="$1"
    local name have latest
    name="$(basename "$dir")"
    have="${name#audio.cpp-}"
    latest="?"
    if [ "$DO_FETCH" = "1" ]; then
        latest="$(timeout 20 git ls-remote --tags --refs https://github.com/0xShug0/audio.cpp 'v*' 2>/dev/null \
            | sed 's#.*/##' | sort -V | tail -n 1 || true)"
    fi
    printf "  %-26s release %-20s latest %s\n" "$name" "$have" "${latest:-?}"
}

if [ ! -d "$ROOT/vendor" ]; then
    echo "No vendor/ directory found at $ROOT/vendor"
    exit 0
fi

for entry in "$ROOT"/vendor/*; do
    [ -d "$entry" ] || continue
    [ -L "$entry" ] && continue
    if [ -d "$entry/.git" ]; then
        check_git_dir "$entry"
    elif [ -f "$entry/BUILD.json" ]; then
        check_bundle_dir "$entry"
    elif [[ "$(basename "$entry")" == audio.cpp-v* ]]; then
        check_audio_release "$entry"
    fi
done

echo "Done."

#!/usr/bin/env bash
# Ahill Codex Creative Toolkit installer for macOS and Linux.
# Mirrors setup.ps1: no downloads, and rerunning with the same options updates
# only files this toolkit installed. See docs/QUICKSTART.md.
set -euo pipefail

usage() {
    cat <<'USAGE'
Usage: ./setup.sh [options]

  --profile core|research|adobe|design|full   skills to install (default: core)
  --target DIR                                installation directory
  --skills-home DIR                           directory that receives the skills
  --dry-run                                   print the plan without writing
  --help                                      show this message

Examples:
  ./setup.sh --profile full
  ./setup.sh --profile adobe --target "$HOME/.codex/tooling/ahill-toolkit" --dry-run
USAGE
}

die() {
    printf '%s\n' "$*" >&2
    exit 2
}

PROFILE="core"
TARGET=""
SKILLS_HOME=""
DRY_RUN=0

while [ "$#" -gt 0 ]; do
    case "$1" in
        --profile|-p)
            [ "$#" -ge 2 ] || die "--profile needs a value"
            PROFILE="$2"
            shift 2
            ;;
        --profile=*) PROFILE="${1#*=}"; shift ;;
        --target|-t)
            [ "$#" -ge 2 ] || die "--target needs a directory"
            TARGET="$2"
            shift 2
            ;;
        --target=*) TARGET="${1#*=}"; shift ;;
        --skills-home)
            [ "$#" -ge 2 ] || die "--skills-home needs a directory"
            SKILLS_HOME="$2"
            shift 2
            ;;
        --skills-home=*) SKILLS_HOME="${1#*=}"; shift ;;
        --dry-run|-n) DRY_RUN=1; shift ;;
        --help|-h) usage; exit 0 ;;
        *) die "Unknown option: $1 (try --help)" ;;
    esac
done

case "$PROFILE" in
    core|research|adobe|design|full) ;;
    *) die "Unknown profile: $PROFILE (choose core, research, adobe, design or full)" ;;
esac

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
TOOLKIT="$SCRIPT_DIR/toolkit.py"
[ -f "$TOOLKIT" ] || die "toolkit.py was not found next to setup.sh: $SCRIPT_DIR"

PYTHON=""
for candidate in python3 python python3.13 python3.12 python3.11 py; do
    resolved="$(command -v "$candidate" 2>/dev/null || true)"
    [ -n "$resolved" ] || continue
    if "$resolved" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
        PYTHON="$resolved"
        break
    fi
done
[ -n "$PYTHON" ] || die "Install Python 3.11 or newer, then run this script again."

ARGS=("$TOOLKIT" install --profile "$PROFILE")
if [ -n "$TARGET" ]; then
    ARGS+=(--target "$TARGET")
fi
if [ -n "$SKILLS_HOME" ]; then
    ARGS+=(--skills-home "$SKILLS_HOME")
fi
if [ "$DRY_RUN" -eq 1 ]; then
    ARGS+=(--dry-run)
fi

if ! "$PYTHON" "${ARGS[@]}"; then
    die "Installation failed. See the error above."
fi
# stdout stays the toolkit's JSON so callers can parse it; the hint goes to stderr.
printf '%s\n' "Next: read docs/QUICKSTART.md for optional tools and Adobe panel setup." >&2

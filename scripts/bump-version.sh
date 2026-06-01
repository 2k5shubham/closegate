#!/usr/bin/env bash
# Bump the version string across the four pyproject.toml files atomically.
#
# Usage:
#   scripts/bump-version.sh 0.1.1
#
# The script edits the root pyproject.toml plus the three workspace siblings
# (closegate-policy, closegate-engine, closegate-agent). After running, the
# normal release flow is:
#
#   1. Update CHANGELOG.md with the [X.Y.Z] section
#   2. git add -p && git commit -m "Release vX.Y.Z"
#   3. git tag -a vX.Y.Z -m "Release X.Y.Z"
#   4. git push origin main && git push origin vX.Y.Z
#
# The tag push fires .github/workflows/pypi-publish.yml +
# .github/workflows/docker-publish.yml in parallel.

set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "usage: $0 <new-version>" >&2
  echo "example: $0 0.1.1" >&2
  exit 2
fi

NEW="$1"

# Loose PEP 440 sanity check (catches "v0.1.1", missing patch, etc.).
if ! [[ "$NEW" =~ ^[0-9]+\.[0-9]+\.[0-9]+([a-zA-Z0-9.+-]+)?$ ]]; then
  echo "✗ '$NEW' doesn't look like a PEP 440 version (e.g. 0.1.1, 0.2.0rc1)" >&2
  exit 2
fi

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

FILES=(
  pyproject.toml
  packages/closegate_policy/pyproject.toml
  packages/closegate_engine/pyproject.toml
  packages/closegate_agent/pyproject.toml
)

for f in "${FILES[@]}"; do
  if [[ ! -f "$f" ]]; then
    echo "✗ missing $f" >&2
    exit 1
  fi
done

# Capture the current root version so the dry-run summary makes sense.
OLD="$(grep -m1 '^version' pyproject.toml | cut -d'"' -f2)"
echo "→ bump $OLD → $NEW across ${#FILES[@]} files"

for f in "${FILES[@]}"; do
  # Only touch the first `^version = "..."` line; do not match deps that
  # happen to mention `version`.
  perl -i -pe 'BEGIN { our $done = 0 } if (!$done && /^version\s*=\s*"[^"]+"/) { s/"[^"]+"/"'"$NEW"'"/; $done = 1 }' "$f"
  ACTUAL="$(grep -m1 '^version' "$f" | cut -d'"' -f2)"
  if [[ "$ACTUAL" != "$NEW" ]]; then
    echo "✗ $f did not update (still $ACTUAL)" >&2
    exit 1
  fi
  echo "  ✓ $f"
done

echo ""
echo "Next steps:"
echo "  1. Add a [$NEW] section to CHANGELOG.md"
echo "  2. git diff   # eyeball the four pyproject changes"
echo "  3. git commit -am 'Release v$NEW'"
echo "  4. git tag -a v$NEW -m 'Release $NEW'"
echo "  5. git push origin main && git push origin v$NEW"
echo ""
echo "The tag push fires pypi-publish.yml + docker-publish.yml (matrix: 4 packages + 4 images)."

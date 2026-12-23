#!/usr/bin/env bash
# Stop hook: run a Codex review only when uncommitted changes differ from the last reviewed set.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

exclude=':(exclude)planning/REVIEW.md'
state="$(git rev-parse --git-dir)/codex-review.hash"

changes="$(
  git diff HEAD -- . "$exclude"
  git ls-files --others --exclude-standard -z -- . "$exclude" | xargs -0 shasum 2>/dev/null || true
)"
[ -z "$changes" ] && exit 0

hash="$(printf '%s' "$changes" | shasum | cut -d' ' -f1)"
[ -f "$state" ] && [ "$(cat "$state")" = "$hash" ] && exit 0

if ! codex exec "Please review all changes since the last commit and write your feedback to planning/REVIEW.md"; then
  echo "Codex review failed; planning/REVIEW.md may be stale" >&2
  exit 1
fi
echo "$hash" > "$state"

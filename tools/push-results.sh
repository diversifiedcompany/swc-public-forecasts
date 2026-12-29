#!/usr/bin/env bash
set -e
d=$(mktemp -d); cp out/* "$d"/ 2>/dev/null || true
cd "$d" && git init -q && git checkout -q -b r && git add -A && git -c user.name=swc-check -c user.email=actions@github.com commit -qm "viewer check results $(date -u +%FT%TZ)"
git push -q --force "https://x-access-token:${GITHUB_TOKEN}@github.com/${GITHUB_REPOSITORY}.git" r:claude/buffer-viewer-results

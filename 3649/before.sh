#!/bin/sh
# This PR's OpenGuessTests on main's code. Run from the repo, on the PR's branch, with a clean tree.
# MainShim.swift (next to this script) maps the new lookup's name to main's, so the test file compiles.
set -u; base=$(git merge-base HEAD origin/main)
here=$(cd "$(dirname "$0")" && pwd); src=app/Sources/FreefallClient; t=app/Tests/FreefallClientTests
[ -z "$(git status --porcelain)" ] || { echo "commit or stash your changes first"; exit 2; }
trap 'git checkout -q HEAD -- app; rm -f $t/MainShim.swift' EXIT
git checkout -q "$base" -- $src/ApplicationNames.swift $src/Executor.swift $t/InstantClientTests.swift
cp "$here/MainShim.swift" $t/
sed -i '' 's/ex.resolveOpen = { try /ex.resolveOpen = { /' $t/OpenGuessTests.swift
app/scripts/test.sh --filter OpenGuessTests

#!/usr/bin/env bash
# Push the shop to its own repository and turn on GitHub Pages.
#
#   ./ship.sh git@github.com:<owner>/quietwatch.git
#
# The repo has to exist before this runs: creating one needs an API token, and this box has a deploy
# key, not a token. Everything else is automatic.
set -euo pipefail
REMOTE="${1:-}"
if [ -z "$REMOTE" ]; then
  echo "usage: ./ship.sh git@github.com:<owner>/quietwatch.git"; exit 2
fi
cd "$(dirname "$0")"
git remote remove origin 2>/dev/null || true
git remote add origin "$REMOTE"
git branch -M main
git push -u origin main
echo
echo "pushed. now, once: repo settings -> Pages -> deploy from branch main, folder / (root)."
echo "the site appears at https://<owner>.github.io/quietwatch/ within a minute or two."

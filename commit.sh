#!/bin/bash
# Commit what factory.sh collected and push it. Used by the workflows.
#
# With nothing to commit, an empty commit is made instead so that the
# repository stays active: GitHub turns off scheduled workflows in a
# repository after 60 days without activity.
#
# usage: commit.sh IMAGE_LABEL
set -euo pipefail

label=$1
cd "$(dirname "$0")"

git config user.name "AGWA-bot"
git config user.email "326252740+AGWA-bot@users.noreply.github.com"
mkdir -p versions
git add -A factory versions
if git diff --cached --quiet; then
    git commit -q --allow-empty -m "Nothing new from $label"
else
    git commit -q -m "Add trust stores from $label"
fi

# Other runs may push at the same time. Rebase onto their work, keeping
# what is already there where the two disagree, and then rebuild the index
# files, which depend on everything collected so far.
for attempt in 1 2 3 4 5 6 7 8; do
    git pull -q --rebase -X ours
    python3 versions.py
    git add -A versions
    git diff --cached --quiet || git commit -q -m "Update the index of Conscrypt versions"
    if git push; then
        exit 0
    fi
    sleep $((attempt * 5))
done
exit 1

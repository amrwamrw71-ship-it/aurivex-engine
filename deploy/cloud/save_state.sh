#!/usr/bin/env bash
# Commit what is staged and push it. Usage: save_state.sh <work folder with the open database> [commit message]
#
# GitHub refuses a push in which any commit holds something that looks like a password. The robot's files are encrypted, so their
# text is random, and on 2026-12-24 15:25 UTC one happened to look like a key. Its commit stayed in the line, every later push was
# refused with it, and two hours of the robot's memory were lost at the hand-over. So when a push stays refused, the unsent
# commits are dropped and their files go out in ONE new commit, with the database encrypted again (new random text each time).
set -u
work=$1 msg=${2:-scan}
git diff --cached --quiet || git commit -qm "$msg" || exit 1
base=$(git merge-base HEAD origin/main) || exit 1
[ "$(git rev-parse HEAD)" = "$base" ] && exit 0
for i in 1 2 3; do
  git push -q origin HEAD:main && exit 0
  git pull -q --rebase -X theirs origin main || { git rebase --abort 2>/dev/null; break; }
done
echo "push refused: sending the state again as one new commit"
base=$(git merge-base HEAD origin/main) || exit 1
keep=$(mktemp -d)
# only the files the robot itself changed: switches others pushed meanwhile must not be put back
git diff --name-only --diff-filter=d "$base" HEAD > "$keep/list"
while read -r f; do mkdir -p "$keep/f/$(dirname "$f")"; cp "$f" "$keep/f/$f"; done < "$keep/list"
for i in 1 2 3; do
  git fetch -q origin main || { sleep 5; continue; }
  git checkout -q -f -B main origin/main || continue
  # first everything; if that is refused too, only the database: the other files are made again when their content changes
  if [ "$i" = 1 ]; then cp -r "$keep/f/." .; fi
  if [ -s "$work/aurivex-cloud.db" ]; then python -m aurivex.vault pack state "$work" > /dev/null || cp "$keep/f/state/cloud-db.enc" state/ 2>/dev/null; fi
  git add -A state STATUS.md 2>/dev/null || git add -A state
  git diff --cached --quiet && exit 0
  git commit -qm "$msg"
  git push -q origin HEAD:main && { rm -rf "$keep"; exit 0; }
done
echo "state not saved this round"
exit 1

#!/bin/sh
# PostToolUse(Bash): ask Claude to review each commit it makes, once per SHA.
grep -q 'git.*commit' || exit 0
# HEAD must have moved by a commit, not by a checkout, pull or clone.
case $(git reflog -1 --format=%gs 2>/dev/null) in commit*) ;; *) exit 0 ;; esac
head=$(git rev-parse HEAD)
seen=$(git rev-parse --git-path last-reviewed-commit)
[ "$head" = "$(cat "$seen" 2>/dev/null)" ] && exit 0
echo "$head" > "$seen"
cat <<JSON
{"hookSpecificOutput":{"hookEventName":"PostToolUse","additionalContext":"Commit $head was just created. Before ending this turn, invoke the ponytail:ponytail-review skill with the Skill tool to review that commit (git show $head). Report findings only; do not change code until the user confirms."}}
JSON

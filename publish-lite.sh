#!/usr/bin/env bash
# Publish the FREE tool as a public GitHub repo. This is the funnel's front end: it is MIT
# licensed, meant to be public, and its README links to the article, the sample reports and the
# paid product. GitHub's own topics and search are the only free discovery channel we have that
# does not need one of your social accounts.
#
# Claude Code's permission classifier blocks `gh repo create --public` with source in it - it
# cannot tell deliberately-free code from a leaked file - so you have to be the one to run it.
#
#   bash publish-lite.sh
set -euo pipefail
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OWNER=$(gh api user --jq .login)

if gh repo view "$OWNER/repo-xray-lite" >/dev/null 2>&1; then
  echo "-- $OWNER/repo-xray-lite exists; pushing the current state"
  git remote get-url origin >/dev/null 2>&1 || git remote add origin "https://github.com/$OWNER/repo-xray-lite"
  git push -u origin "$(git rev-parse --abbrev-ref HEAD)"
else
  gh repo create repo-xray-lite --public --source=. --push \
    --description "One file, no dependencies: how do I run this, what changes constantly, who owns it, is a credential committed. Never runs your code."
fi

gh api -X PUT "repos/$OWNER/repo-xray-lite/topics" \
  -f "names[]=static-analysis" -f "names[]=developer-tools" -f "names[]=code-quality" \
  -f "names[]=cli" -f "names[]=python" -f "names[]=git" -f "names[]=codebase" \
  -f "names[]=onboarding" -f "names[]=technical-debt" -f "names[]=code-review" --silent

gh api -X PATCH "repos/$OWNER/repo-xray-lite" \
  -f homepage="https://alexenabled.github.io/repo-xray-samples/" --silent

echo "-- live: https://github.com/$OWNER/repo-xray-lite"
echo "   Check the raw URL the README tells people to curl:"
curl -s -o /dev/null -w "   %{http_code}  https://raw.githubusercontent.com/$OWNER/repo-xray-lite/master/repo-xray-lite.py\n" \
  "https://raw.githubusercontent.com/$OWNER/repo-xray-lite/master/repo-xray-lite.py"

#!/usr/bin/env bash
# Publish repo-xray-lite to PyPI. Needs a PyPI API token and nothing else.
#
#   1. https://pypi.org/manage/account/token/  -> create a token (scope: entire account,
#      or project "repo-xray-lite" after the first upload)
#   2. export PYPI_TOKEN=pypi-AgEI...
#   3. bash publish-pypi.sh
#
# Everything below is already verified: the wheel and sdist build, pass `twine check`, install
# into a clean venv, and the `repo-xray-lite` console command runs. Nothing here needs editing.
set -euo pipefail
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

: "${PYPI_TOKEN:?set PYPI_TOKEN first - see the header of this script}"

# The repo ships the code twice on purpose; refuse to publish if they have drifted.
python3 sync_and_check.py --check

VENV=$(mktemp -d)/venv
python3 -m venv "$VENV"
"$VENV/bin/pip" install -q --upgrade build twine

rm -rf dist build ./*.egg-info
"$VENV/bin/python" -m build
"$VENV/bin/python" -m twine check dist/*

# Prove the artefact works before it is public and permanent.
FRESH=$(mktemp -d)/venv
python3 -m venv "$FRESH"
"$FRESH/bin/pip" install -q dist/*.whl
"$FRESH/bin/repo-xray-lite" --help >/dev/null
echo "smoke test passed"

TWINE_USERNAME=__token__ TWINE_PASSWORD="$PYPI_TOKEN" "$VENV/bin/python" -m twine upload dist/*

echo
echo "Live: https://pypi.org/project/repo-xray-lite/"
echo
echo "Now add the pip route to README.md - it is deliberately NOT there yet, because until this"
echo "upload succeeded it would have been a false claim:"
echo
echo "    pip install repo-xray-lite"
echo "    repo-xray-lite /path/to/repo"
echo
echo "Then it is worth revisiting https://github.com/vinta/awesome-python - it weighs PyPI"
echo "download counts rather than stars, and its only hard gate is a repo one month old."

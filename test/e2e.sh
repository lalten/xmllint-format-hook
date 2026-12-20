#!/usr/bin/env bash
# End-to-end test: runs the xmllint-format hook through pre-commit itself
# (`pre-commit try-repo` on this checkout, uncommitted changes included), which
# also installs it the way users get it.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" &>/dev/null && pwd)
REPO_DIR=$(cd -- "${SCRIPT_DIR}/.." && pwd)

TMP=$(mktemp -d)
trap 'rm -rf "${TMP}"' EXIT
export PRE_COMMIT_HOME="${TMP}/pre-commit-home"

# A repository to run the hook in: two XML files and a non-XML file with the same content
mkdir -p "${TMP}/repo/nested/dir"
cd "${TMP}/repo"
git init --quiet
cp "${SCRIPT_DIR}/unformatted.xml" a.xml
cp "${SCRIPT_DIR}/unformatted.xml" nested/dir/b.xml
cp "${SCRIPT_DIR}/unformatted.xml" notes.txt
git add .

echo "=== first run: the hook formats the XML files and fails"
rc=0
pre-commit try-repo "${REPO_DIR}" xmllint-format --all-files || rc=$?
if [ "${rc}" -ne 1 ]; then
    echo "ERROR: expected pre-commit to fail with exit code 1, got ${rc}"
    exit 1
fi
diff -u "${SCRIPT_DIR}/expected-default.xml" a.xml
diff -u "${SCRIPT_DIR}/expected-default.xml" nested/dir/b.xml
if ! cmp -s "${SCRIPT_DIR}/unformatted.xml" notes.txt; then
    echo "ERROR: the hook changed a non-XML file"
    exit 1
fi

echo "=== second run: nothing left to format, the hook passes"
pre-commit try-repo "${REPO_DIR}" xmllint-format --all-files

echo "End-to-end test passed"

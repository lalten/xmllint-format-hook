#!/usr/bin/env bash
# Smoke test: the hook command reformats an XML file (exit code 1, as pre-commit
# expects for a modified file) and leaves an already formatted file alone
# (exit code 0). Usage: test.sh xmllint-format
set -euo pipefail

HOOK=("${@:?usage: $0 COMMAND...}")
SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" &>/dev/null && pwd)
WORKDIR=$(mktemp -d)
trap 'rm -rf "${WORKDIR}"' EXIT

# Usage: expect EXIT_CODE ARGS... runs the hook with ARGS in WORKDIR and fails on another exit code
expect() {
    local want="$1" rc=0
    shift
    (cd "${WORKDIR}" && "${HOOK[@]}" "$@") || rc=$?
    if [ "${rc}" -ne "${want}" ]; then
        echo "ERROR: expected exit code ${want} from ${HOOK[*]} $*, got ${rc}"
        exit 1
    fi
}

check() {
    local name="$1" expected="$2"
    shift 2
    echo "=== ${name}"
    cp "${SCRIPT_DIR}/unformatted.xml" "${WORKDIR}/test.xml"
    expect 1 "$@" test.xml # reformats
    diff -u "${expected}" "${WORKDIR}/test.xml"
    expect 0 "$@" test.xml # already formatted
}

check "default options" "${SCRIPT_DIR}/expected-default.xml" \
    --recover --format --noblanks --nsclean --XMLLINT_INDENT "    "

check "2-space indent without --nsclean" "${SCRIPT_DIR}/expected-2space.xml" \
    --format --noblanks --XMLLINT_INDENT "  "

echo "=== reject --output"
expect 1 --output out.xml test.xml

echo "=== malformed XML without --recover leaves file untouched"
printf '<root><unclosed></root>\n' > "${WORKDIR}/broken.xml"
cp "${WORKDIR}/broken.xml" "${WORKDIR}/broken.orig.xml"
expect 1 --format broken.xml
cmp -s "${WORKDIR}/broken.orig.xml" "${WORKDIR}/broken.xml"

echo "All tests passed"

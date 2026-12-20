#!/usr/bin/env bash
# Smoke test: the hook command reformats an XML file (exit code 1, as pre-commit
# expects for a modified file) and leaves an already formatted file alone
# (exit code 0). Usage: test.sh xmllint-format
set -euo pipefail

HOOK=("${@:?usage: $0 COMMAND...}")
SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" &>/dev/null && pwd)
WORKDIR=$(mktemp -d)
trap 'rm -rf "${WORKDIR}"' EXIT

run_hook() {
    (cd "${WORKDIR}" && "${HOOK[@]}" "$@")
}

check() {
    local name="$1" expected="$2"
    shift 2
    echo "=== ${name}"
    cp "${SCRIPT_DIR}/unformatted.xml" "${WORKDIR}/test.xml"

    local rc=0
    run_hook "$@" test.xml || rc=$?
    if [ "${rc}" -ne 1 ]; then
        echo "ERROR: expected exit code 1 for an unformatted file, got ${rc}"
        exit 1
    fi
    diff -u "${expected}" "${WORKDIR}/test.xml"

    rc=0
    run_hook "$@" test.xml || rc=$?
    if [ "${rc}" -ne 0 ]; then
        echo "ERROR: expected exit code 0 for an already formatted file, got ${rc}"
        exit 1
    fi
}

check "default options" "${SCRIPT_DIR}/expected-default.xml" \
    --recover --format --noblanks --nsclean --XMLLINT_INDENT "    "

check "2-space indent without --nsclean" "${SCRIPT_DIR}/expected-2space.xml" \
    --format --noblanks --XMLLINT_INDENT "  "

echo "=== reject --output"
rc=0
run_hook --output out.xml test.xml || rc=$?
if [ "${rc}" -ne 1 ]; then
    echo "ERROR: expected exit code 1 when passing --output, got ${rc}"
    exit 1
fi

echo "=== malformed XML without --recover leaves file untouched"
printf '<root><unclosed></root>\n' > "${WORKDIR}/broken.xml"
cp "${WORKDIR}/broken.xml" "${WORKDIR}/broken.orig.xml"
rc=0
run_hook --format broken.xml || rc=$?
if [ "${rc}" -ne 1 ]; then
    echo "ERROR: expected exit code 1 for malformed XML, got ${rc}"
    exit 1
fi
cmp -s "${WORKDIR}/broken.orig.xml" "${WORKDIR}/broken.xml"

echo "All tests passed"

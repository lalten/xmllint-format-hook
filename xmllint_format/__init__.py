from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import tempfile

VALUE_OPTS = frozenset(
    {
        "--path",
        "--dtdvalid",
        "--dtdvalidfpi",
        "--maxmem",
        "--encode",
        "--pretty",
        "--pattern",
        "--relaxng",
        "--schema",
        "--schematron",
        "--xpath",
        "--xpath0",
        "--max-ampl",
    }
)


def find_xmllint() -> str:
    override = os.getenv("XMLLINT_BIN")
    if override:
        return override
    rel = pathlib.PurePosixPath("Library/bin/xmllint.exe" if sys.platform == "win32" else "bin/xmllint")
    return str(pathlib.Path(__file__).resolve().parent.joinpath("_prefix", *rel.parts))


def run(argv: list[str]) -> int:
    xmllint_args: list[str] = []
    env = os.environ.copy()
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--":
            i += 1
            break
        if not arg.startswith("-") or arg == "-":
            break
        if arg in ("--output", "-o") or arg.startswith("--output="):
            print("Cannot use --output with xmllint-format", file=sys.stderr)
            return 1
        if arg == "--XMLLINT_INDENT":
            if i + 1 >= len(argv):
                print("Missing value for --XMLLINT_INDENT", file=sys.stderr)
                return 1
            env["XMLLINT_INDENT"] = argv[i + 1]
            i += 2
            continue
        if arg.startswith("--XMLLINT_INDENT="):
            env["XMLLINT_INDENT"] = arg.split("=", 1)[1]
            i += 1
            continue
        if arg in VALUE_OPTS:
            if i + 1 >= len(argv):
                print(f"Missing value for {arg}", file=sys.stderr)
                return 1
            xmllint_args.extend((arg, argv[i + 1]))
            i += 2
            continue
        xmllint_args.append(arg)
        i += 1

    files = argv[i:]
    xmllint_bin = find_xmllint()
    ret = 0

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = pathlib.Path(tmpdir)
        for idx, file_arg in enumerate(files):
            path = pathlib.Path(file_arg)
            original = path.read_bytes()
            out_path = tmp_path / f"out-{idx}.xml"
            result = subprocess.run(
                [xmllint_bin, *xmllint_args, "--output", str(out_path), str(path)],
                env=env,
            )
            if result.returncode != 0 or not out_path.exists():
                ret = 1
            else:
                formatted = out_path.read_bytes()
                if formatted != original:
                    path.write_bytes(formatted)
                    ret = 1
            out_path.unlink(missing_ok=True)

    return ret


def main() -> None:
    raise SystemExit(run(sys.argv[1:]))

# xmllint format hook for pre-commit

Format your XML files with [xmllint](https://gnome.pages.gitlab.gnome.org/libxml2/xmllint.html).

It installs prebuilt [conda-forge `libxml2`](https://github.com/conda-forge/libxml2-feedstock) binaries (non-ICU variant) verified by SHA-256 checksums, so it needs neither Docker, Conda, a C compiler, nor a system `xmllint`. Supported platforms: Linux (`x86_64` and `aarch64`, glibc 2.17 or newer, not Alpine/musl), macOS (Intel and Apple silicon), and Windows (`x64` and `Arm`).

## Usage

Add this hook to your `.pre-commit-config.yaml` configuration:

```yaml
  - repo: https://github.com/lalten/xmllint-format-hook
    rev: v2.15.4.1
    hooks:
      - id: xmllint-format
```

You can override the args being used by the hook. The following matches the defaults:

```yaml
  - repo: https://github.com/lalten/xmllint-format-hook
    rev: v2.15.4.1
    hooks:
      - id: xmllint-format
        args:
          - --recover # Output any parsable portions of an invalid document.
          - --format # Reformat and reindent the output.
          - --noblanks # Drop ignorable blank spaces.
          - --nsclean # Remove redundant namespace declarations.
          - --XMLLINT_INDENT # Use a specific indentation string (normally this is an env var)
          - "    " # Indentation string to use
```

## Automatic updates

Release tags follow the `libxml2` version: `rev: vX.Y.Z` runs `xmllint` from `libxml2` X.Y.Z, so `pre-commit autoupdate` also updates the formatter. Later releases with the same `libxml2` version are tagged `vX.Y.Z.1`, `vX.Y.Z.2`, and so on.

[`build.yaml`](.github/workflows/build.yaml) tests the hook on every platform above with [`test/test.sh`](test/test.sh) and [`test/e2e.sh`](test/e2e.sh) on pull requests and daily. Dependabot pull requests (Python build dependencies, actions) merge themselves once that passes. On `main`, daily and right after each Dependabot merge, it also pins the latest `conda-forge` `libxml2` release available across all supported platforms (URLs and SHA-256s in [`conda-packages.json`](conda-packages.json), written by [`pin-xmllint.py`](.github/pin-xmllint.py)). If the hook changed since the last release, it commits, tags, and publishes a release.

To test locally, `pip install . pre-commit` into a virtualenv, then run `test/test.sh xmllint-format` and `test/e2e.sh`.

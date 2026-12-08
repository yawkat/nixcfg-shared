#!/usr/bin/env python3
"""Set the pins in pkgs/browser-harness.nix that follow browser-harness itself.

Renovate bumps the browser-harness version. Its cdp-use and fetch-use, built
in the file's `let` block, should then be the exact versions that release's
pyproject.toml pins, and the `--replace-fail` of upstream's setuptools pin
must name the pin that release has. This sets those versions; the hashes are
left for fix-nix-hashes.py. Anything else in pyproject.toml is up to the
build: a missing dependency or a changed build backend fails it.
"""

import re
import tomllib
import urllib.request

FILE = "pkgs/browser-harness.nix"
REPO = "browser-use/browser-harness"
LET_PKG = re.compile(
    r"^  ([\w-]+) = python3Packages\.buildPythonPackage rec \{\n(.*?)\n  \};$",
    re.MULTILINE | re.DOTALL,
)


def normalise(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def main():
    with open(FILE) as f:
        text = f.read()
    app_start = text.index("buildPythonApplication")
    head, app = text[:app_start], text[app_start:]
    version = re.search(r'^  version = "([^"]+)";$', app, re.MULTILINE).group(1)

    url = f"https://raw.githubusercontent.com/{REPO}/v{version}/pyproject.toml"
    req = urllib.request.Request(url, headers={"User-Agent": "nixcfg-pin-sync"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        pyproject = tomllib.loads(resp.read().decode())

    pins = {}
    for spec in pyproject["project"].get("dependencies", []):
        m = re.fullmatch(r"\s*([A-Za-z0-9._-]+)\s*==\s*([\w.]+)\s*", spec)
        if m:
            pins[normalise(m.group(1))] = m.group(2)

    matches = list(LET_PKG.finditer(head))
    if len(matches) != head.count("buildPythonPackage"):
        raise SystemExit(
            f"only {len(matches)} of the {head.count('buildPythonPackage')} packages in "
            f"the `let` block of {FILE} have the layout this script parses "
            "(`  name = python3Packages.buildPythonPackage rec {`); update it"
        )
    for m in matches:
        block = m.group(2)
        pname = re.search(r'^    pname = "([^"]+)";$', block, re.MULTILINE).group(1)
        want = pins.get(normalise(pname))
        if want is None:
            raise SystemExit(f"browser-harness {version} doesn't pin {pname} exactly")
        new_block = re.sub(
            r'^(    version = )"[^"]*";$',
            lambda v: f'{v.group(1)}"{want}";',
            block,
            count=1,
            flags=re.MULTILINE,
        )
        if new_block != block:
            print(f"{pname} → {want}")
            head = head.replace(block, new_block, 1)

    setuptools = [
        r for r in pyproject.get("build-system", {}).get("requires", []) if r.startswith("setuptools==")
    ]
    if len(setuptools) == 1:
        new_app = re.sub(r'"setuptools==[^"]+"', f'"{setuptools[0]}"', app)
        if new_app != app:
            print(f"build pin → {setuptools[0]}")
            app = new_app

    with open(FILE, "w") as f:
        f.write(head + app)


if __name__ == "__main__":
    main()

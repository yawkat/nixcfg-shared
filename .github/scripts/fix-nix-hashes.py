#!/usr/bin/env python3
"""Recompute the fetcher hashes in the .nix files a branch changed.

Renovate bumps a pinned `version` but can't compute the `hash` next to it. This
script replaces every `hash = "sha256-..."` in the .nix files changed since
--base with a unique fake hash, finds the fixed-output derivations that use
those fakes in the closure of the flake's packages and checks, builds just
those, and writes the hashes Nix reports back into the files.

Fake hashes matter: an unchanged old hash would let Nix reuse the old store
path for fetchers whose store name doesn't contain the version (all of
fetchFromGitHub's are named `source`), silently keeping the old source.

Hashes the flake's outputs don't use are put back as they were. Exits 1 if a
fetcher failed for another reason than a hash mismatch; its old hash is put
back then.
"""

import argparse
import base64
import json
import os
import re
import secrets
import subprocess
import sys

HASH = re.compile(r'(\bhash = ")(sha256-[A-Za-z0-9+/]{43}=)(";)')
MISMATCH = re.compile(r"specified:\s+(sha256-\S+)\s+got:\s+(sha256-\S+)")


def run(*cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw).stdout


def flake_targets(system):
    targets = []
    for output in ["packages", "checks"]:
        names = json.loads(
            run("nix", "eval", "--json", f".#{output}.{system}", "--apply", "builtins.attrNames")
        )
        targets += [f".#{output}.{system}.{n}" for n in names]
    return targets


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base", required=True, help="git ref the branch started from")
    p.add_argument("--system", default="x86_64-linux")
    p.add_argument("targets", nargs="*", help="flake attributes (default: all packages and checks)")
    args = p.parse_args()

    files = [
        f
        for f in run("git", "diff", "--name-only", f"{args.base}...HEAD", "--", "*.nix").split()
        if os.path.exists(f)
    ]
    # fake SRI hash -> (file, original SRI hash)
    fakes = {}
    for path in files:
        with open(path) as f:
            text = f.read()

        def fake(m):
            sri = "sha256-" + base64.b64encode(secrets.token_bytes(32)).decode()
            fakes[sri] = (path, m.group(2))
            return m.group(1) + sri + m.group(3)

        new = HASH.sub(fake, text)
        if new != text:
            with open(path, "w") as f:
                f.write(new)
    if not fakes:
        print("No hashes in the changed .nix files.")
        return

    def put(sri, value):
        path, _ = fakes[sri]
        with open(path) as f:
            text = f.read()
        with open(path, "w") as f:
            f.write(text.replace(sri, value, 1))

    failed = False
    try:
        targets = args.targets or flake_targets(args.system)
        drvs = run("nix", "path-info", "--derivation", *targets).split()
        closure = [
            p for p in run("nix-store", "--query", "--requisites", *drvs).split() if p.endswith(".drv")
        ]
        by_hex = {base64.b64decode(sri[7:]).hex(): sri for sri in fakes}
        fods = {}  # drv -> fake SRI hash
        for drv in closure:
            with open(drv) as f:
                text = f.read()
            for hexdigest, sri in by_hex.items():
                if hexdigest in text:
                    fods[drv] = sri
        if fods:
            build = subprocess.run(
                ["nix", "build", "--keep-going", "--no-link", *(f"{d}^out" for d in fods)],
                capture_output=True,
                text=True,
            )
            got = dict(MISMATCH.findall(build.stderr))
            for drv, sri in fods.items():
                path, old = fakes[sri]
                if sri in got:
                    put(sri, got[sri])
                    change = "unchanged" if got[sri] == old else f"{old} → {got[sri]}"
                    print(f"{path}: {drv}: {change}")
                else:
                    put(sri, old)
                    failed = True
                    print(f"{path}: {drv}: fetch failed, kept {old}", file=sys.stderr)
            if failed:
                print(build.stderr, file=sys.stderr)
        for sri, (path, old) in fakes.items():
            if sri not in fods.values():
                put(sri, old)
                print(f"{path}: {old} is not used by {args.system} outputs, left alone")
    except BaseException:
        # Leave no fake hash behind.
        for sri, (path, old) in fakes.items():
            with open(path) as f:
                if sri in f.read():
                    put(sri, old)
        raise
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()

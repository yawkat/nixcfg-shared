#!/usr/bin/env python3
"""Recompute the fetcher hashes in the .nix files a branch changed.

Renovate bumps a pinned `version` but can't compute the hash next to it. This
script replaces every hash in the .nix files changed since --base (commits
and working tree) with a unique fake hash, finds the fixed-output derivations
that use those fakes in the closure of the flake's packages and checks, builds
just those, and writes the hashes Nix reports back into the files. A hash
whose source didn't change is put back exactly as it was written.

It covers `hash`, `sha256`, `outputHash` and any `<name>Hash` attribute
(`vendorHash`, `cargoHash`, `npmDepsHash`, ...) set to a literal SRI, base32
or hex hash.

Fake hashes matter: an unchanged old hash would let Nix reuse the old store
path for fetchers whose store name doesn't contain the version (all of
fetchFromGitHub's are named `source`), silently keeping the old source.

Exits 1, with every hash put back as it was, if a fetcher failed for another
reason than a hash mismatch, or if a hash in a changed file is used by none of
the evaluated outputs (it can't be checked, and may belong to a bumped pin).
"""

import argparse
import base64
import json
import re
import secrets
import subprocess
import sys

HASH = re.compile(
    r'(\b(?:hash|sha256|outputHash|[a-z][A-Za-z0-9]*Hash) = ")'
    r"((?:sha256|sha512)-[A-Za-z0-9+/]+=*|[0-9a-df-np-sv-z]{52}|[0-9a-f]{64})"
    r'(";)'
)
MISMATCH = re.compile(r"specified:\s+(sha\d+-\S+)\s+got:\s+(sha\d+-\S+)")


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


def changed_files(base):
    """.nix files changed since the branch left `base`, committed or not."""
    fork = run("git", "merge-base", base, "HEAD").strip()
    out = run("git", "diff", "--name-only", "--diff-filter=AMR", fork, "--", "*.nix")
    return out.split()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base", required=True, help="git ref the branch started from")
    p.add_argument("--system", default="x86_64-linux")
    p.add_argument("targets", nargs="*", help="flake attributes (default: all packages and checks)")
    args = p.parse_args()

    # fake SRI hash -> (file, hash as originally written)
    fakes = {}
    for path in changed_files(args.base):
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
        if sri in text:
            with open(path, "w") as f:
                f.write(text.replace(sri, value, 1))

    def restore_all():
        for sri, (_, old) in fakes.items():
            put(sri, old)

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

        unused = [sri for sri in fakes if sri not in fods.values()]
        if unused:
            restore_all()
            for sri in unused:
                path, old = fakes[sri]
                print(
                    f"{path}: {old} is used by no {args.system} package or check, so it "
                    "can't be recomputed here; check it by hand",
                    file=sys.stderr,
                )
            sys.exit(1)

        build = subprocess.run(
            ["nix", "build", "--keep-going", "--no-link", *(f"{d}^out" for d in fods)],
            capture_output=True,
            text=True,
        )
        got = dict(MISMATCH.findall(build.stderr))
        failed = [drv for drv, sri in fods.items() if sri not in got]
        if failed:
            restore_all()
            print(build.stderr, file=sys.stderr)
            for drv in failed:
                path, old = fakes[fods[drv]]
                print(f"{path}: {drv}: fetch failed, kept {old}", file=sys.stderr)
            sys.exit(1)

        for drv, sri in fods.items():
            path, old = fakes[sri]
            new = got[sri]
            if new == old or (not old.startswith("sha") and same_digest(old, new)):
                put(sri, old)
                print(f"{path}: {drv}: unchanged")
            else:
                put(sri, new)
                print(f"{path}: {drv}: {old} → {new}")
    except BaseException:
        # Leave no fake hash behind.
        restore_all()
        raise


def same_digest(old, sri):
    """Whether a hex or base32 sha256 `old` is the same digest as `sri`."""
    if not sri.startswith("sha256-"):
        return False
    digest = base64.b64decode(sri[7:])
    if len(old) == 64:
        return digest.hex() == old
    # Nix base32: least significant 5 bits first, from the end of the digest.
    alphabet = "0123456789abcdfghijklmnpqrsvwxyz"
    n = int.from_bytes(digest, "little")
    out = "".join(alphabet[(n >> (5 * i)) & 31] for i in range(52))
    return out[::-1] == old


if __name__ == "__main__":
    main()

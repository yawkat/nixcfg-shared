#!/usr/bin/env python3
"""Bump the pinned third-party sources this repo builds itself.

nixpkgs and the other flake inputs are bumped by update-flake.yml and the
Firefox add-ons by update-firefox-addons.py. This script covers the rest:

- pkgs/browser-harness.nix: the newest browser-harness release tag, the exact
  cdp-use and fetch-use pins from that tag's pyproject.toml (built from PyPI
  in the file's `let` block), and upstream's setuptools pin that the package
  substitutes away. The GitHub source hash needs `nix flake prefetch`.
- every `extensionFromVscodeMarketplace { ... }` block in the repo's .nix
  files: the newest release on the VS Code Marketplace.

Only releases at least --cooldown-days old are taken, and a pin never moves
backwards. Writes a Markdown summary to --summary (for the PR body). A package
that can't be checked, or an upstream change this script can't carry over by
itself (a new dependency, a new entry point, ...), is reported there and makes
the script exit 2, after everything else has been updated.
"""

import argparse
import base64
import datetime
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import tomllib
import urllib.parse
import urllib.request

UA = {"User-Agent": "nixcfg-package-updater"}


def request(url, data=None, headers=None):
    h = dict(UA, **(headers or {}))
    if url.startswith("https://api.github.com/") and os.environ.get("GITHUB_TOKEN"):
        h["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    req = urllib.request.Request(url, data=data, headers=h)
    return urllib.request.urlopen(req, timeout=60)


def fetch_json(url, **kw):
    with request(url, **kw) as resp:
        return json.load(resp)


def fetch_bytes(url):
    with request(url) as resp:
        return resp.read()


def sri_hex(hexdigest):
    return "sha256-" + base64.b64encode(bytes.fromhex(hexdigest)).decode()


def version_key(v):
    """'0.1.13.1' -> (0, 1, 13, 1); ValueError for anything else."""
    if not re.fullmatch(r"\d+(\.\d+)*", v):
        raise ValueError(f"can't compare version {v!r}")
    return tuple(int(x) for x in v.split("."))


def parse_time(s):
    return datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))


def string_field(text, name, indent):
    m = re.search(rf'^{indent}{name} = "([^"]*)";$', text, re.MULTILINE)
    if not m:
        raise ValueError(f"no `{name}` at {len(indent)} spaces")
    return m.group(1)


def set_string_field(text, name, indent, value):
    new, n = re.subn(
        rf'^({indent}{name} = )"[^"]*";$',
        lambda m: f'{m.group(1)}"{value}";',
        text,
        count=1,
        flags=re.MULTILINE,
    )
    if n != 1:
        raise ValueError(f"no `{name}` at {len(indent)} spaces")
    return new


class Report:
    def __init__(self, cooldown_days):
        self.cooldown_days = cooldown_days
        self.cutoff = datetime.datetime.now(datetime.UTC) - datetime.timedelta(
            days=cooldown_days
        )
        self.bumps, self.notes, self.held, self.attention, self.failed = (
            [],
            [],
            [],
            [],
            [],
        )

    def markdown(self):
        out = []
        if self.failed:
            out += ["**Could not check or update:**", "", *self.failed, ""]
        if self.attention:
            out += ["**Needs attention** (not changed automatically):", "", *self.attention, ""]
        if self.bumps:
            out += ["Package updates:", "", *self.bumps, ""]
        if self.notes:
            out += [*self.notes, ""]
        if self.held:
            out += [
                f"Newer but younger than {self.cooldown_days:g} days, held back: "
                + ", ".join(self.held)
            ]
        return "\n".join(out).strip() or "No package updates."


# --- browser-harness ---------------------------------------------------------

BH_FILE = "pkgs/browser-harness.nix"
BH_REPO = "browser-use/browser-harness"
# A package built in the `let` block: `  name = python3Packages.buildPythonPackage rec {`
LET_PKG = re.compile(
    r"^  ([\w-]+) = python3Packages\.buildPythonPackage rec \{\n(.*?)\n  \};$",
    re.MULTILINE | re.DOTALL,
)
SETUPTOOLS_PIN = re.compile(r'"setuptools==([^"]+)"')


def requirement(spec):
    """'cdp-use==1.4.5' -> ('cdp-use', '==1.4.5'); name normalised per PEP 503."""
    m = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*(.*)", spec)
    name = re.sub(r"[-_.]+", "-", m.group(1)).lower()
    return name, m.group(2).split(";")[0].strip()


def all_requirements(project):
    """{name: spec} over the dependencies and every extra, extras prefixed."""
    reqs = {}
    for spec in project.get("dependencies", []):
        name, ver = requirement(spec)
        reqs[name] = ver
    for extra, specs in project.get("optional-dependencies", {}).items():
        for spec in specs:
            name, ver = requirement(spec)
            reqs.setdefault(name, ver)
    return reqs


def pyproject_at(tag):
    raw = fetch_bytes(
        f"https://raw.githubusercontent.com/{BH_REPO}/{urllib.parse.quote(tag)}/pyproject.toml"
    )
    return tomllib.loads(raw.decode())


def pypi_requires(name, version):
    info = fetch_json(f"https://pypi.org/pypi/{name}/{version}/json")["info"]
    return {
        requirement(r)[0]
        for r in info.get("requires_dist") or []
        if "extra ==" not in r
    }


def nix_dependencies(block):
    """The attribute names in a let-block package's `dependencies` list."""
    m = re.search(r"^    dependencies = [^\[]*\[(.*?)\];", block, re.MULTILINE | re.DOTALL)
    if not m:
        return set()
    return {requirement(n)[0] for n in re.findall(r"[\w.-]+", m.group(1))}


def pypi_sdist_hash(name, fetch_pname, version):
    data = fetch_json(f"https://pypi.org/pypi/{name}/{version}/json")
    want = f"{fetch_pname}-{version}.tar.gz"
    for u in data["urls"]:
        if u["packagetype"] == "sdist" and u["filename"] == want:
            return sri_hex(u["digests"]["sha256"])
    raise RuntimeError(f"PyPI has no sdist {want} for {name} {version}")


def nix_prefetch_github(tag):
    out = subprocess.run(
        ["nix", "flake", "prefetch", "--json", f"github:{BH_REPO}/{tag}"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return json.loads(out)["hash"]


def update_browser_harness(root, report):
    path = os.path.join(root, BH_FILE)
    with open(path) as f:
        text = f.read()

    app_start = text.index("buildPythonApplication")
    head, app = text[:app_start], text[app_start:]
    pinned = string_field(app, "version", "  ")
    pinned_key = version_key(pinned)

    releases = fetch_json(f"https://api.github.com/repos/{BH_REPO}/releases?per_page=100")
    candidates = []
    for r in releases:
        tag = r["tag_name"]
        if r["draft"] or r["prerelease"] or not re.fullmatch(r"v\d+(\.\d+)*", tag):
            continue
        key = version_key(tag[1:])
        if key > pinned_key:
            candidates.append((key, tag[1:], r))
    if not candidates:
        return
    candidates.sort(reverse=True)
    aged = [c for c in candidates if parse_time(c[2]["published_at"]) <= report.cutoff]
    if not aged or aged[0] is not candidates[0]:
        report.held.append(f"`browser-harness` {candidates[0][1]}")
    if not aged:
        return
    _, new, release = aged[0]

    old_pp, new_pp = pyproject_at(f"v{pinned}"), pyproject_at(f"v{new}")
    old_proj, new_proj = old_pp["project"], new_pp["project"]
    attention = []

    def attn(msg):
        attention.append(f"- `browser-harness` {new}: {msg}")

    # Dependencies built in the `let` block: follow upstream's exact pins.
    let_pkgs = {}
    for m in LET_PKG.finditer(head):
        let_pkgs[requirement(string_field(m.group(2), "pname", "    "))[0]] = m
    old_reqs, new_reqs = all_requirements(old_proj), all_requirements(new_proj)
    dep_bumps = []
    for name, m in let_pkgs.items():
        spec = new_reqs.get(name)
        if spec is None:
            attn(f"no longer depends on `{name}`; drop it from the `let` block")
            continue
        if not spec.startswith("==") or not re.fullmatch(r"==[\w.]+", spec):
            attn(f"`{name}` is no longer pinned exactly (`{spec}`); update it by hand")
            continue
        want, block = spec[2:], m.group(2)
        have = string_field(block, "version", "    ")
        if want == have:
            continue
        fetch_pname = string_field(block, "pname", "      ")
        new_block = set_string_field(block, "version", "    ", want)
        new_block = set_string_field(
            new_block, "hash", "      ", pypi_sdist_hash(name, fetch_pname, want)
        )
        head = head.replace(block, new_block, 1)
        dep_bumps.append(f"`{name}` {have} → {want}")
        added = pypi_requires(name, want) - nix_dependencies(block)
        if added:
            attn(
                f"`{name}` {want} has new dependencies "
                + ", ".join(f"`{d}`" for d in sorted(added))
                + "; add them to its `dependencies`"
            )

    # Dependencies from nixpkgs: the Nix file can't follow their pins
    # (pythonRelaxDeps), but a new or dropped one needs a change there.
    for name in sorted(set(new_reqs) - set(old_reqs)):
        attn(f"new dependency `{name}{new_reqs[name]}`")
    for name in sorted(set(old_reqs) - set(new_reqs) - set(let_pkgs)):
        attn(f"dropped dependency `{name}`; remove it from `runtimeDeps`")
    relaxed = [
        f"`{n}` {old_reqs[n].lstrip('=')} → {new_reqs[n].lstrip('=')}"
        for n in sorted(set(old_reqs) & set(new_reqs) - set(let_pkgs))
        if old_reqs[n] != new_reqs[n]
    ]

    # Build system: upstream pins setuptools exactly and the package
    # substitutes the pin away with --replace-fail, so carry the pin over.
    old_bs, new_bs = old_pp.get("build-system", {}), new_pp.get("build-system", {})
    if old_bs.get("build-backend") != new_bs.get("build-backend"):
        attn(f"build backend changed to `{new_bs.get('build-backend')}`")
    new_requires = new_bs.get("requires", [])
    if old_bs.get("requires") != new_requires:
        pins = [SETUPTOOLS_PIN.fullmatch(f'"{r}"') for r in new_requires]
        nix_pins = SETUPTOOLS_PIN.findall(app)
        if len(pins) == 1 and pins[0] and len(set(nix_pins)) == 1:
            if nix_pins[0] != pins[0].group(1):
                app = app.replace(f'"setuptools=={nix_pins[0]}"', f'"setuptools=={pins[0].group(1)}"')
                dep_bumps.append(f"build pin `setuptools` {nix_pins[0]} → {pins[0].group(1)}")
        else:
            attn(
                "build-system requires changed to "
                + ", ".join(f"`{r}`" for r in new_requires)
                + "; update `build-system` and the `postPatch` substitution"
            )

    for key, what in [
        ("scripts", "entry points"),
        ("gui-scripts", "GUI entry points"),
        ("entry-points", "plugin entry points"),
    ]:
        if old_proj.get(key) != new_proj.get(key):
            attn(f"{what} changed: `{json.dumps(new_proj.get(key))}`")
    if set(old_proj.get("optional-dependencies", {})) != set(new_proj.get("optional-dependencies", {})):
        attn(
            "extras changed to "
            + ", ".join(f"`{e}`" for e in new_proj.get("optional-dependencies", {}))
        )
    for key in ["requires-python", "license"]:
        if old_proj.get(key) != new_proj.get(key):
            attn(f"`{key}` changed to `{new_proj.get(key)}`")

    app = set_string_field(app, "version", "  ", new)
    app = set_string_field(app, "hash", "    ", nix_prefetch_github(f"v{new}"))
    with open(path, "w") as f:
        f.write(head + app)

    line = (
        f"- `browser-harness`: {pinned} → [{new}]({release['html_url']})"
        f" (released {release['published_at'][:10]},"
        f" [changes](https://github.com/{BH_REPO}/compare/v{pinned}...v{new}))"
    )
    if dep_bumps:
        line += "; " + ", ".join(dep_bumps)
    report.bumps.append(line)
    if relaxed:
        report.notes.append(
            "Upstream also moved its pins of nixpkgs-provided dependencies "
            "(relaxed in the package, nixpkgs' versions apply): " + ", ".join(relaxed)
        )
    report.attention += attention


# --- VS Code Marketplace extensions -------------------------------------------

VSCODE_BLOCK = re.compile(
    r"(extensionFromVscodeMarketplace \{\n)(.*?)(\n *\};)", re.DOTALL
)
VSCODE_CALL = re.compile(r"\bextensionFromVscodeMarketplace\b")
MARKETPLACE = "https://marketplace.visualstudio.com/_apis/public/gallery/extensionquery"
# IncludeVersions | IncludeVersionProperties
MARKETPLACE_FLAGS = 0x1 | 0x10


def block_field(block, name):
    m = re.search(rf'^( *){name} = "([^"]*)";$', block, re.MULTILINE)
    if not m:
        raise ValueError(f"no `{name}`")
    return m.group(1), m.group(2)


def marketplace_versions(publisher, name):
    body = json.dumps(
        {
            "filters": [
                {"criteria": [{"filterType": 7, "value": f"{publisher}.{name}"}]}
            ],
            "flags": MARKETPLACE_FLAGS,
        }
    ).encode()
    data = fetch_json(
        MARKETPLACE,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json;api-version=3.0-preview.1",
        },
    )
    exts = data["results"][0]["extensions"]
    if not exts:
        raise RuntimeError("not found on the Marketplace")
    return exts[0]["versions"]


def props(version):
    return {p["key"]: p["value"] for p in version.get("properties", [])}


def update_vscode_extensions(root, report):
    files = sorted(
        p
        for p in glob.glob(os.path.join(root, "**", "*.nix"), recursive=True)
        if "/.git/" not in p and "/.claude/" not in p and "/.github/" not in p
    )
    for path in files:
        with open(path) as f:
            text = f.read()
        calls = len(VSCODE_CALL.findall(text))
        if not calls:
            continue
        rel = os.path.relpath(path, root)

        def update(m):
            block = m.group(2)
            try:
                _, publisher = block_field(block, "publisher")
                _, name = block_field(block, "name")
                indent, pinned = block_field(block, "version")
                pinned_key = version_key(pinned)
                candidates = []
                for v in marketplace_versions(publisher, name):
                    p = props(v)
                    if v.get("targetPlatform") or p.get("Microsoft.VisualStudio.Code.PreRelease") == "true":
                        continue
                    try:
                        key = version_key(v["version"])
                    except ValueError:
                        continue
                    if key > pinned_key:
                        candidates.append((key, v))
                if not candidates:
                    return m.group(0)
                candidates.sort(key=lambda c: c[0], reverse=True)
                aged = [c for c in candidates if parse_time(c[1]["lastUpdated"]) <= report.cutoff]
                if not aged or aged[0] is not candidates[0]:
                    report.held.append(f"`{publisher}.{name}` {candidates[0][1]['version']}")
                if not aged:
                    return m.group(0)
                v = aged[0][1]
                new = v["version"]
                vsix = fetch_bytes(
                    f"https://{publisher}.gallery.vsassets.io/_apis/public/gallery/publisher/"
                    f"{publisher}/extension/{name}/{new}/assetbyname/"
                    "Microsoft.VisualStudio.Services.VSIXPackage"
                )
                block = set_string_field(block, "version", indent, new)
                block = set_string_field(
                    block, "hash", indent, sri_hex(hashlib.sha256(vsix).hexdigest())
                )
            except Exception as e:  # report it, keep the pin, go on
                report.failed.append(f"- `{rel}`: VS Code extension: {e}")
                return m.group(0)
            engine = props(v).get("Microsoft.VisualStudio.Code.Engine", "?")
            report.bumps.append(
                f"- `{publisher}.{name}` ({rel}): {pinned} → [{new}]"
                f"(https://marketplace.visualstudio.com/items/{publisher}.{name}/changelog)"
                f" (released {v['lastUpdated'][:10]}, needs VS Code {engine})"
            )
            return m.group(1) + block + m.group(3)

        new_text, n = VSCODE_BLOCK.subn(update, text)
        if n != calls:
            report.failed.append(
                f"- only {n} of {calls} `extensionFromVscodeMarketplace` calls in "
                f"`{rel}` have the layout this script parses (`{{` on the call's "
                "line, one field per line); the others were not checked"
            )
        if new_text != text:
            with open(path, "w") as f:
                f.write(new_text)


# -----------------------------------------------------------------------------

UPDATERS = [
    ("browser-harness", update_browser_harness),
    ("VS Code extensions", update_vscode_extensions),
]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", default=".", help="repository root")
    p.add_argument("--cooldown-days", type=float, default=5)
    p.add_argument("--summary", help="write a Markdown summary here")
    args = p.parse_args()

    report = Report(args.cooldown_days)
    for label, updater in UPDATERS:
        try:
            updater(args.root, report)
        except Exception as e:  # report it, go on with the rest
            report.failed.append(f"- {label}: {type(e).__name__}: {e}")

    out = report.markdown()
    print(out)
    if args.summary:
        with open(args.summary, "w") as f:
            f.write(out + "\n")
    if report.failed or report.attention:
        sys.exit(2)


if __name__ == "__main__":
    main()

# browser-harness (https://github.com/browser-use/browser-harness): lets coding
# agents drive the user's running Chromium over the DevTools protocol, each
# agent in its own tabs. Built from the release tag rather than installed with
# `uv tool install`, so the version is pinned and goes through flake review.
#
# The wrapper turns off what the Nix store can't or shouldn't do: telemetry
# and the agent feedback reports (both sent to Browser Use), and the daily
# PyPI version check, whose banner tells the agent to self-update.
{
  lib,
  python3Packages,
  fetchFromGitHub,
  fetchPypi,
}:
let
  # cdp-use and fetch-use follow the exact versions browser-harness pins in its
  # pyproject.toml; .github/scripts/sync-browser-harness-pins.py sets them
  # after Renovate bumps browser-harness.
  cdp-use = python3Packages.buildPythonPackage rec {
    pname = "cdp-use";
    version = "1.4.5";
    pyproject = true;
    src = fetchPypi {
      pname = "cdp_use";
      inherit version;
      hash = "sha256-DaOjLfRjNqA/9aIrxrxELNfS8tUKEY/UhW8p039tJqA=";
    };
    build-system = [ python3Packages.hatchling ];
    dependencies = with python3Packages; [
      httpx
      typing-extensions
      websockets
    ];
    pythonImportsCheck = [ "cdp_use" ];
    meta.license = lib.licenses.mit;
  };

  fetch-use = python3Packages.buildPythonPackage rec {
    pname = "fetch-use";
    version = "0.4.0";
    pyproject = true;
    src = fetchPypi {
      pname = "fetch_use";
      inherit version;
      hash = "sha256-lRGYfUkH7G2sUB4h1mlG0QCY9mtdIbwqukGJzYG6GJo=";
    };
    build-system = [ python3Packages.hatchling ];
    pythonImportsCheck = [ "fetch_use" ];
    meta.license = lib.licenses.mit;
  };

  runtimeDeps = [
    cdp-use
    fetch-use
  ]
  ++ (with python3Packages; [
    pillow
    websockets
    # The `mcp` extra, for browser-harness-mcp
    mcp
  ]);
in
python3Packages.buildPythonApplication (finalAttrs: {
  pname = "browser-harness";
  # renovate: datasource=github-releases depName=browser-use/browser-harness extractVersion=^v(?<version>.+)$
  version = "0.1.16";
  pyproject = true;

  src = fetchFromGitHub {
    owner = "browser-use";
    repo = "browser-harness";
    tag = "v${finalAttrs.version}";
    hash = "sha256-AejgUa3o+71QQNpym0i65VzBpixi348W6sRMEtZ9Dd4=";
  };

  # Upstream pins the exact setuptools release; nixpkgs has another.
  postPatch = ''
    substituteInPlace pyproject.toml \
      --replace-fail '"setuptools==84.1.0"' '"setuptools"'
  '';

  build-system = [ python3Packages.setuptools ];

  dependencies = runtimeDeps;

  # Upstream pins exact versions; nixpkgs' are newer.
  pythonRelaxDeps = true;

  makeWrapperArgs = lib.concatMap (env: [ "--set-default" ] ++ env) [
    [
      "BH_TELEMETRY"
      "0"
    ]
    [
      "BROWSER_USE_OFFLINE"
      "1"
    ]
    [
      "BH_UPDATE_CHECK"
      "0"
    ]
  ];

  # The CLI starts its daemon as `python -m browser_harness.daemon` with the
  # bare interpreter, which only finds the package through PYTHONPATH: the Nix
  # wrapper sets up sys.path for the entry point itself, not for children.
  preFixup = ''
    makeWrapperArgs+=(--prefix PYTHONPATH : "$out/${python3Packages.python.sitePackages}:${python3Packages.makePythonPath runtimeDeps}")
  '';

  pythonImportsCheck = [ "browser_harness" ];

  # The skill the agents load: SKILL.md with the interaction-skills/ folder it
  # points to sitting next to it, as upstream's `skill install` lays it out.
  passthru.skill = "${finalAttrs.finalPackage}/share/browser-harness/skill";
  postInstall = ''
    install -Dm644 SKILL.md $out/share/browser-harness/skill/SKILL.md
    cp -r interaction-skills $out/share/browser-harness/skill/interaction-skills
  '';

  meta = {
    description = "Lets coding agents drive the user's running Chromium over CDP";
    homepage = "https://github.com/browser-use/browser-harness";
    changelog = "https://github.com/browser-use/browser-harness/blob/v${finalAttrs.version}/CHANGELOG.md";
    license = lib.licenses.mit;
    mainProgram = "browser-harness";
    platforms = lib.platforms.linux;
  };
})

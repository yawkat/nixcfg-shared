# Codex CLI and the ChatGPT desktop app, opt-in via host.codex.enable.
# Keep the CLI from nixpkgs; the desktop app comes from llm-agents.
{ llm-agents, nixpkgs }:
{
  config,
  lib,
  pkgs,
  ...
}:
let
  codexHome = "${config.home.homeDirectory}/.codex";
  # Nix's fetcher and eval caches for commands in the Codex sandbox. The
  # sandbox cannot write ~/.cache/nix, and making it writable would let
  # sandboxed code poison the cache that nix outside the sandbox trusts.
  sandboxNixCache = "${config.xdg.cacheHome}/codex-nix";

  # Let `nix shell nixpkgs#...` work inside the workspace-write sandbox:
  # - network access, because the sandbox otherwise blocks every socket,
  #   including the Unix socket of the nix daemon. Codex's experimental
  #   network proxy can limit domains, but it blocks Unix sockets as well.
  # - a cache directory of its own that the sandbox may write.
  # config.toml stays writable for the app's own settings, so merge these
  # keys into it instead of generating the file.
  configureSandbox =
    pkgs.writers.writePython3 "configure-codex-sandbox"
      {
        libraries = [ pkgs.python3Packages.tomlkit ];
      }
      ''
        import os
        from pathlib import Path
        import sys
        import tempfile

        import tomlkit

        path = Path(sys.argv[1]) / "config.toml"
        cache = sys.argv[2]
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        text = path.read_text() if path.exists() else ""
        settings = tomlkit.parse(text)

        sandbox = settings.setdefault("sandbox_workspace_write", tomlkit.table())
        sandbox["network_access"] = True
        roots = sandbox.setdefault("writable_roots", tomlkit.array())
        if cache not in roots:
            roots.append(cache)
        policy = settings.setdefault("shell_environment_policy", tomlkit.table())
        policy.setdefault("set", tomlkit.table())["NIX_CACHE_HOME"] = cache

        new = tomlkit.dumps(settings)
        if new != text:
            with tempfile.NamedTemporaryFile(
                mode="w", dir=path.parent, delete=False
            ) as output:
                temporary = Path(output.name)
                try:
                    output.write(new)
                    output.close()
                    os.replace(temporary, path)
                finally:
                    temporary.unlink(missing_ok=True)
      '';
in
{
  options.host.codex = {
    enable = lib.mkEnableOption "Codex CLI and the ChatGPT desktop app";
    extraHomes = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [ ];
      description = ''
        Further CODEX_HOME directories, such as those of separate launchers,
        that get the same sandbox settings as ~/.codex.
      '';
    };
  };

  config = lib.mkIf config.host.codex.enable {
    programs.codex = {
      enable = true;
      skills = config.host.agentSkills;
      # Shared with Claude Code, see home/claude.nix.
      context = ./agent-context.md;
    };

    home.packages = [ llm-agents.packages.${pkgs.stdenv.hostPlatform.system}.chatgpt ];

    home.activation.codexSandboxNix = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
      run mkdir -p ${lib.escapeShellArg sandboxNixCache}
      ${lib.concatMapStrings (home: ''
        run ${configureSandbox} ${lib.escapeShellArg home} ${lib.escapeShellArg sandboxNixCache}
      '') ([ codexHome ] ++ config.host.codex.extraHomes)}
    '';

    # Resolve `nixpkgs` to the locked store path instead of a GitHub branch.
    # With the sandbox's fresh cache, resolving the branch calls the GitHub
    # API on every lookup and soon runs into its rate limit. This also keeps
    # `nixpkgs#...` on the same nixpkgs as the rest of the configuration.
    nix.registry.nixpkgs.flake = nixpkgs;
  };
}

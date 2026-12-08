# browser-harness (pkgs/browser-harness.nix) for the coding agents: they drive
# the running Chromium (home/chromium.nix), logged in as the user, each agent
# in its own tabs. Unlike Claude in Chrome there are no per-site permissions:
# whoever runs the CLI controls the whole browser profile.
#
# The agents use it the way upstream recommends, as a CLI plus a skill. One-time
# setup in Chromium: tick the checkbox on chrome://inspect/#remote-debugging,
# then click Allow on the prompt that comes up once per Chromium run.
{
  config,
  lib,
  pkgs,
  ...
}:
let
  browserHarness = pkgs.callPackage ../pkgs/browser-harness.nix { };
in
{
  config = lib.mkIf (config.host.claude.enable || config.host.codex.enable) {
    home.packages = [ browserHarness ];
    host.agentSkills.browser-harness = browserHarness.skill;
  };
}

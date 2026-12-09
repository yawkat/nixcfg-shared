# Skills shared by the coding agents. Claude Code and Codex read the same
# SKILL.md format, so one list feeds both: home/claude.nix hands it to
# programs.claude-code.skills, and home/codex.nix hands it to
# programs.codex.skills.
{ security-audit-skill }:
{ lib, ... }:
{
  options.host.agentSkills = lib.mkOption {
    type = lib.types.attrsOf lib.types.path;
    default = { };
    description = ''
      Skill directories (each containing a SKILL.md) to install for the coding
      agents, keyed by skill name. Entries defined elsewhere are added to the
      shared ones below.
    '';
  };

  config.host.agentSkills = {
    security-audit = "${security-audit-skill}/skills/security-audit";
    # Local skills layered on security-audit and the agents' own code review.
    security-audit-diverse = ./skills/security-audit-diverse;
    combined-review = ./skills/combined-review;
    # Posts the findings of a review on the GitHub pull request.
    report-findings = ./skills/report-findings;
  };
}

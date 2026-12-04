---
name: combined-review
description: Runs independent code and security reviews of the same code in parallel subagents, then hands back one combined, classified summary. Use when the user asks for a combined, full, or complete review, or invokes this skill by name.
---

# Combined review

Run independent reviews of the same target in parallel, each in its own subagent, and report them together:

1. **Code review**: the platform's built-in code review at its most thorough local setting.
2. **Security audit**: the `security-audit-diverse` skill.
3. **Codex review**: on platforms other than Codex, when `codex` is on `PATH`, Codex's built-in review as a second code review from a different model lineage.

All are expensive, and the first two start agents of their own. Invoking this skill is the user's explicit request for that cost.

## Target

Settle the target once and give every review the same one:

- whatever the user named: a branch, a PR, a commit range, or paths;
- otherwise the current branch's changes against its base branch, including uncommitted changes.

Note the exact refs (base, head, and whether the worktree is dirty) so all reviews look at the same code. Pass the security audit the same scope as a scoped run (the diff between the two refs, or the named paths), unless the user asked for an audit of the whole codebase.

## Launching

Start all subagents at once and let them run in parallel. The code review and the security audit each need to delegate further. If the platform does not let a subagent start agents, run those two in this agent instead, one after the other. Never downgrade either one to a single-agent pass.

Tell each subagent that it is one of several parallel reviews, that it must not edit target source, commit, push, or post comments, and that it should return its findings in full rather than a summary, saying for each finding which model found it.

### Hosts with Nix

When `nix` is on `PATH`, agents get missing tools through it, as the global agent instructions say, and must not skip running or testing something because a tool is missing. On top of that, these reviews run many agents in parallel while the host can run only one Nix command at a time. Create an empty lock file in a scratch directory outside the target before launching, pass its path to every subagent, and have every agent they start wrap every `nix` command in `flock <lock file> nix ...`. The security audit uses this lock file instead of creating its own, and adds its own stricter rules for where tools may come from.

### Code review subagent

Use the platform's own review at its maximum local effort, not a cloud or remote review:

- **Claude Code**: the `code-review` skill with the `max` level and the target, for example `max main...HEAD` or `max <PR number>`. Not `ultra`, which runs in the cloud.
- **Codex / ChatGPT**: the built-in review (`/review` interactively). From a subagent, run it non-interactively with the strongest available model and the highest reasoning effort it supports, for example `codex exec review --base <base> -c review_model="<model>" -c model_reasoning_effort="xhigh"`, or `--uncommitted` / `--commit <sha>` to match the target. If that command cannot run (missing, sandboxed, no network), have the subagent review the same diff itself on the strongest model, looking for correctness bugs, and say that the built-in review was not available.
- **Other platforms**: their built-in review command or skill at its most thorough local setting. If there is none, the subagent reviews the diff itself for correctness bugs and says so.

### Codex review subagent

Only on platforms other than Codex, and only when `codex` is on `PATH`. The subagent runs Codex's built-in review once, following the global agent instructions for running Codex (home, model, stdin):

```bash
CODEX_HOME=... CODEX_SQLITE_HOME=... codex exec review --base <base> -m <model> \
  -c model_reasoning_effort=xhigh --ephemeral -o <scratch dir>/codex-review.md </dev/null
```

Use `--uncommitted` or `--commit <sha>` instead of `--base` to match the target, and run it from the target's repository. The subagent returns the review text in full. If the command fails, it reports the error and does not review the code itself: the platform's own code review already covers that.

### Security audit subagent

Invoke `security-audit-diverse` with the target scope. It writes its report files to its own output directory outside the target; have the subagent return that path along with the findings.

If the security audit stops to ask the user something (for example, no second model is available), pass the question to the user rather than answering it yourself.

## Combined report

When all are done, report to the user:

1. **Target**: refs and scope reviewed.
2. **Security findings**: confirmed findings by severity, then needs-validation items, each with location and one-line summary. Link the audit's report directory.
3. **Code review findings**: in the order the review ranked them.
4. **Codex review findings**, if it ran: in the order Codex ranked them.
5. **Overlap**: point out where several reviews flagged the same code or root cause, and merge those entries rather than listing them twice, noting which reviews found each.
6. **Classification**: a table of every deduplicated finding, with who found it and its classification on three independent axes:
   - **Found by**: every review that reported the finding, each with the model or models that found it, for example `code review (opus)`, `security audit (opus, codex-gpt-5.5)`, `Codex review (gpt-5.5)`. For the security audit, take the models from the audit's per-finding attribution (`found_by` in its report). For the code review, use the model its subagent reports it ran on; for the Codex review, the model passed to `codex exec`. If a review does not say which model found something, write the review name with `model unknown` rather than guessing.
   - **Security**: whether it is a security issue or not (correctness, reliability, maintainability, and so on).
   - **Origin**, when the target is a specific change (a PR, branch, commit range, or patch); otherwise leave the column out. One of:
     - **New**: introduced or exposed by the reviewed change.
     - **Pre-existing**: also present in the code before the change. Check the base ref to decide. It may be better fixed separately, outside this change.
   - **Worth fixing**, one of:
     - **Yes**: the fix is worth making.
     - **No**: for example, the fix would add complexity out of proportion to the risk, or the finding disagrees with a deliberate design decision rather than pointing out a defect. Give the reason in one line.
7. **Gaps**: anything a review could not do (a missing model, an unavailable built-in review, an incomplete audit run, a Codex review that failed).

Keep the findings as each review reported them. Do not drop, re-rank, or re-verify them yourself; the classification sits next to them and does not remove any. Do not apply fixes unless the user asks.

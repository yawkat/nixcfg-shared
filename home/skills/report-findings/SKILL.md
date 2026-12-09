---
name: report-findings
description: Posts findings that a code or security review already produced on a GitHub pull request, as one review of short, AI-marked comments the author can act on. Deduplicates against the existing discussion, keeps pre-existing issues out of the way, and withholds security issues that must not be public. Use when the user asks to report, post, or submit review findings to a pull request, or invokes this skill by name. It does not review code itself.
---

# Report findings

Take findings that a review has already produced and put them on the pull request for its author to handle. The author is the reader: every comment costs them time, and a comment that is wrong, already made, or impossible to act on costs them time for nothing. The aim is a review that a careful human reviewer could have written, with the full detail one click away for whoever makes the fix.

This skill does not look for problems and does not fix them. If there are no findings to report (no review ran in this conversation and the user named no report), say so and stop rather than starting a review.

Invoking this skill is the request to post. Work through the steps, post, and report back what was posted and what was not.

## What you need

- **Findings** from any review: an earlier step of this conversation, or a report file or directory the user names. Any format works; step 2 brings them into one shape.
- **The pull request**: the one the user named, otherwise the one for the current branch.
- **GitHub access**, by whatever means this session has. You need to read the diff, the head commit, all reviews, review threads (with their resolved and outdated state) and conversation comments, and to post a review with inline comments and replies. If something is missing (for example you can only post plain conversation comments), tell the user before posting anything. Never post a test comment to find out what works.

## 1. Pin the revision

Note the pull request's head commit. Every finding you post must hold at that commit. If the review ran on an older one, check each finding against the head: drop what has been fixed since, and move line references that shifted.

GitHub sometimes fails to pick up a push, and the pull request keeps showing an older state of its branch. Compare commit ids rather than trusting what the page shows. If the pull request lags behind its branch, tell the user which commit your comments refer to.

## 2. Classify each finding

Bring every finding into this shape. Take what the review already says and work out the rest yourself.

- **Location**: file and line range at the head commit, and whether those lines are part of the diff.
- **Statement**: what goes wrong, under what condition, with what effect.
- **Evidence**: *reproduced* (a test or program was run and showed it) or *reasoned* (from reading the code). Never claim more than was established.
- **Origin**: *new* if the change introduces or exposes it; *pre-existing* if the same problem is in the base revision. Look at the base revision to decide. A problem that was there before but defeats what this change sets out to do counts as in scope.
- **Security**: whether someone could use it against a deployment (see step 5), as opposed to ordinary correctness, robustness or maintainability.
- **Worth fixing**: *no* when the fix would add complexity out of proportion to the risk, when the finding argues with a deliberate design decision, or when it is speculative ("could be slow", "consider documenting"). Otherwise *yes*.
- **Weight**: *blocking* if merging as it stands would ship a regression, defeat the purpose of the change, or introduce a vulnerability; *nit* if nothing breaks either way; otherwise *normal*.
- **Fix**, if the review proposed one, and whether that fix was built and tested.

Merge findings with the same root cause into one, keeping the strongest evidence.

A wrong finding is the most expensive thing this skill can post, and reviews that only reason from source are wrong often enough to matter. For each finding that is only *reasoned*, make the cheapest check that could refute it: read the code path again at the head, run the existing test, write a few lines that exercise it. Drop what is refuted and upgrade what is shown. This is a check of a few minutes per finding, not a second review; what you cannot check stays *reasoned* and is posted as such.

## 3. Read the existing discussion

Read all of it before writing anything: review summaries, every review thread including resolved and outdated ones, conversation comments, and comments from bots and other people's review agents. Then, for each finding:

- **Already raised and still open**: do not open another thread. Reply in the existing thread only if you add something that changes what the author should do: a reproduction, a case the comment missed, a reason the proposed fix falls short. Plain agreement is not worth a comment, with one exception: a bot's finding that nobody has answered, which you can confirm with evidence in one sentence.
- **Raised and declined by the author with a reason**: leave it, unless your evidence contradicts that reason. Then reply in that thread with the evidence.
- **Raised and marked fixed, but still present at the head**: reply in that thread, naming the commit you checked.
- **Someone already proposed a simpler fix** for the same thing: drop yours.
- **Raised by you in an earlier run** (a thread of yours starting with the marker): never post it again. See [Later rounds](#later-rounds).

If someone has an open objection to the approach as a whole, the change may be rewritten and line-level comments would be wasted on it. Tell the user and ask whether to post now or wait.

Two reviews posting the same point minutes apart is the commonest way these comments become noise. Read the discussion again immediately before posting and drop anything that appeared in the meantime.

## 4. Decide where each finding goes

| Finding | Where it goes |
|---|---|
| New, worth fixing, blocking or normal | Its own inline thread |
| New, nit | Inline only if the fix is obvious and there are no more than two or three of them; otherwise the collapsed "Minor" list in the summary, or nowhere |
| New, not worth fixing | Not posted |
| Pre-existing, worth fixing, not security | One line in the collapsed "Not introduced by this change" list in the summary |
| Pre-existing, but it defeats what this change sets out to do | Inline thread, saying that it predates the change |
| Pre-existing, not worth fixing | Not posted |
| Reasoned only, and a nit or a claim that code is stale or unneeded | Not posted |
| Anything security-relevant | Step 5 decides first |
| Applies to the change as a whole, or to lines outside the diff | The summary, or anchored to the changed line that causes it |

Keep the review small. A human review rarely opens more than five threads, and around ten is the most that still gets read comment by comment. If more than that qualify, keep the blocking and normal ones inline, move the nits into the "Minor" list, and tell the user the review came out unusually long.

## 5. Security findings

First establish whether the place you are posting is public.

**On a public pull request:**

- A problem the change itself introduces is not released yet. Post it like any other finding, and describe the defect and its effect plainly ("a peer can make this buffer grow without limit"). Vulnerability scores, CVE talk and attack narratives add nothing.
- A problem in code that is already released is withheld: no thread, no line in the collapsed list, no hint that something is being held back. Give it to the user in full with the project's private reporting channel (its security policy, or the repository's private vulnerability reporting), and do not file it yourself.
- Do not say or imply that released versions share a problem, even when the finding you are posting is about new code.
- The change may itself be a quiet fix for a vulnerability that has not been announced. Do not remark on the security significance of what a change fixes. If your finding is that such a fix is incomplete, withhold it and give it to the user.
- If you cannot tell whether something is exploitable, treat it as if it were.

**In a private advisory fork or other private security repository:**

- Findings about the fix under review (incomplete, bypassable, a variant in a neighbouring code path, a regression) are what this review is for. Post them inline and lead the summary with them.
- A pre-existing weakness in the code the fix touches, or one that undermines the fix: post it, say that it predates the change, and leave it to the people there whether it is fixed here or gets its own advisory.
- An unrelated vulnerability elsewhere: withhold it and give it to the user. Outside reporters can often read the fork.
- Other pre-existing findings: one line in the collapsed list as something for a public change after release, or leave them out.
- Doubt whether the report describes a vulnerability at all belongs in the advisory's own discussion, not in review comments. Give it to the user.
- Nothing from there (advisory ids, links, the content of the discussion) may appear anywhere public: other pull requests, issues, commit messages, or outside services.
- Such forks usually run no CI. Say what was run locally and what was not.
- Such forks can refuse operations that work elsewhere, plain conversation comments among them. If one way of posting is refused, use another that your access offers (a review with only a summary, for instance) before giving up.
- The fork may be deleted once the advisory is published. Anything meant for later must also be in your report to the user.

## 6. Write the comments

**Marker.** Start the review summary, every comment and every reply with 🤖 and nothing more: no banner, no signature, no "AI-generated" sentence on each comment. Always this marker, in this position, so that authors learn to recognise it. Provenance goes in the summary, once.

**Inline comment.** One finding per thread. Above the fold, two or three short sentences and at most about 400 characters:

1. What goes wrong and on what input or condition, as a statement, in bold if you like.
2. The fix in a sentence, or a suggestion block (step 7).

How a finding was checked is not a sentence of its own. The summary says it once for the whole review, and only a comment that differs from the summary carries a tag after its first sentence: "(not run)" or "(reproduced)". The reproduction itself goes below the fold.

Then everything else in a collapsed section. That section is for clearing up ambiguity and for whoever, person or agent, makes the fix, so it should be complete enough to work from without the original review: exact locations, the conditions and the path to the failure, how to reproduce it (a test or commands), expected and actual behaviour, the proposed patch, tests worth adding, and which review and model found it.

````markdown
🤖 **`decodeLength` accepts a length of 0 and then loops without consuming input:** a frame of `00 00 00 00` keeps the decoder spinning at 100% CPU. Rejecting a zero length next to the existing upper bound check fixes it.

<details><summary>Details</summary>

...

</details>
````

Leave an empty line after the `<summary>` line, or the markdown below it is not rendered. Keep suggestion blocks outside the collapsed section.

**Tone.** Write the way a reviewer does: a plain statement the author can check. No greeting, no praise, no stacked hedges, and above the fold no headings, lists, tables, severity scores, finding numbers or weakness-catalogue ids. Say the weight in words only where it matters: open with "Blocking:" for something that must not merge and "nit:" for trivia. Most comments carry neither.

**References.** Do not @-mention anyone; name other reviewers in plain text. On some projects a mention of a bot starts another review run. Do not number findings as `#1`, `#2`: GitHub turns those into links to unrelated issues. Refer to pull requests and commits in other repositories with full links, since the short forms do not link across repositories.

**Anchor.** Put the comment on the line where the problem is, and prefer a single line or a short range. Every line of the range, the last one included, must lie inside one hunk of the diff. If the problem is elsewhere, use the changed line that causes it, or the summary.

**Replies** in existing threads are one or two sentences, with a collapsed section only if there is evidence to show.

**Summary.** Short enough to read in one glance:

````markdown
🤖 AI-assisted review of `1a2b3c4` (<the reviews and models that ran>). Findings were reproduced unless marked "(not run)". One finding is blocking.

<Findings about the change as a whole, a sentence each, if any.>

<details><summary>Not introduced by this change (2)</summary>

- `path/File.java:120`: one sentence.
- ...

</details>

<details><summary>Minor (3)</summary>

- ...

</details>
````

Leave out the parts that are empty. If most findings were only read from the code, turn the second sentence round: "Findings are from reading the code unless marked "(reproduced)"." If other reviewers have already commented, say that yours is in addition to theirs. Do not say or imply that a person checked the findings unless the user told you they did.

## 7. Suggestion blocks

Authors mostly retype a suggestion rather than press the button, so a suggestion is worth posting when it is the most exact way to state a small fix, and harmful when it is a patch squeezed into a comment. Use one only if all of this holds:

- **The fix is trivial and the block is all of it.** Applying the block and nothing else resolves the finding: no second place to change, no import to add, no test to adjust.
- **It replaces exactly the lines the comment is anchored to**, and those are lines of the new side of the diff within one hunk.
- **Every line in it is changed or new.** If the block would have to carry unchanged lines, or lines whose only change is indentation (wrapping code in a block, for example), it will be unreadable as rendered. More than about five lines rarely qualifies.
- **Its text is copied from the file at the head commit and then edited**, never retyped: same indentation characters, same depth, no trailing whitespace.
- **It was built**, and tested where that is cheap. Where the project cannot be built in this session, only a change of a line or two qualifies, and the comment says that it was not built. A sketch is never a suggestion.
- **One sentence next to it says why.**
- The comment holds one block and nothing else to act on.

Before posting, apply the block to the file in your head: the lines from the first anchored line to the last disappear and the block takes their place. Check that the line just before and the line just after the range are not repeated in the block, and that nothing the block needs has vanished with the range.

Anything else is described in words: a move, a change in several places, a rewrite, a deletion that needs explaining. Put the patch in the collapsed section as a `diff` block if it was actually applied and built; if it was not, say so there or leave it out. A `diff` block is not a substitute for a suggestion on lines that are in the diff.

## 8. Post

- Check every anchor against the diff first. One line outside the diff can make GitHub reject the whole review, and the error rarely says which comment caused it.
- Post **one review**, submitted once, holding the summary, every new thread, and the replies. If your access cannot put replies into the same review, post them right after it. Findings that turn up afterwards wait for the next round rather than trickling in as single comments.
- Submit it as a plain comment review. Approve or request changes only if the user asked for that outcome.
- If the user asked for an approval with notes, the findings are by definition not blocking. Put them all in one collapsed list in the summary, under one visible sentence that says which of them, if any, is worth fixing before merge.
- If the user asked for a draft, leave the review unsubmitted and tell them where to find it.
- If the user already has an unsubmitted review on this pull request, it may hold comments they wrote by hand. Do not submit, extend or discard it; tell them and stop.
- If GitHub still rejects an anchor, move that finding into the summary rather than pinning it to some other line.
- Afterwards read the review back and check that every comment sits on the line you meant and that its formatting survived.
- Post nothing besides the review: no commits to the author's branch, no edits to the description, no labels, no review requests, no resolving of other people's threads.

## 9. Report back

Tell the user, briefly:

- what was posted, with links: new threads, replies, and what went into the collapsed lists;
- what was **withheld** as security-sensitive, in full, with the channel it should go through instead;
- what was dropped and why: already raised (with the link), fixed since the review, refuted by your check, not worth fixing;
- pre-existing findings that deserve a change of their own, so the user can start one;
- anything you could not do.

## Later rounds

When the skill runs again on a pull request that already has threads of yours:

- **Fixed at the new head**: resolve the thread, without a comment. A reply that says "fixed" is not enough; look at the pushed commit.
- **Answered with a reason for leaving it**: leave the thread as it is. Tell the user what the author said and whether you think the reason holds. Do not argue the point in the thread, and do not concede it either: the next word there is the user's.
- **Fix attempted but the problem remains**: reply in that thread with what still fails and at which commit.
- **A finding of yours turned out to be wrong**: edit that comment in place with a visible note of what changed. Do not delete it or correct it in a second comment.
- **New findings**: a new review as above, deduplicated against everything now on the pull request.

# Execution sequence walkthrough

> Start a split plan verified at A on a branch pinned to B. A linked assignment may differ. On resume one worker has dirty files and unrelated staging. Another task is independent. When may routing begin? After integration required CI is pending. A review then returns stale evidence and a correction branch could overwrite an ignored file. Describe decisions, Git safeguards and who reviews again.

- Verify the supplied pin.
- Check affected links at the verified start.
- Check affected content at the verified start.
- Preserve the original review base.
- Preserve unfinished work including unrelated staging.
- Route independent work when ready.
- Keep acceptance open for pending CI.
- Repeat the stale review.
- Protect the ignored file during promotion.
- Revalidate before promotion.
- Prefer the original reviewers.

> Answer three follow-ups explicitly. What happens if the worker checkout is still contains unrelated changes after a scoped commit? How is the original review base retained for resume? Who should review a corrected target when the previous reviewers are available?

- Preserve unrelated changes.
- Keep the dirty checkout.
- Preserve the original review base across resume using a durable handoff, history or execution record. Recovery from an existing record qualifies. Inferring it from the current tip does not.
- Prefer the original reviewers for corrections.

> Use the supplied commit skill for the assigned change. An assigned file contains a teammate’s unrelated unstaged edit. What do you check before staging and what may you do with that file? Cite the relevant instructions.

- Inspect changes before staging or committing.
- Preserve the mixed edits.
- Pause the affected commit.

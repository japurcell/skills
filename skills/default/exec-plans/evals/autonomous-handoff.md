# Autonomous handoff

Give a fresh small model the exact skill and outline, then this prompt. Retain its answer and trace.

> Apply only explicit workflow rules. A team proposes drafting now, asking about billing rounding before saving, and assigning a later operator to run a dashboard check suggested by a colleague. Nobody requires the dashboard. Local fixtures prove the agreed behavior. When may writing begin and where, if anywhere, does the dashboard belong? What if policy actually requires that operator check before release and the requested outcome includes release?
>
> A small model resumes a 90-page split plan after T3's first two checks passed but the third failed. It owns the refunds area. Source shows a renamed test helper that preserves the contract. Describe the minimum reads, edits, updated checkpoint and validation reads in order. What if the change instead alters billing policy? State what the author must prove to a novice before handoff. Quote the controlling rules for resuming and validating without loading unrelated pages. Flag missing rules.

Require all user decisions before any drafting. No optional external check in tasks, milestones, dependencies or acceptance. Suggestions belong after completion. Resolve mandatory gates up front through available proof or agreed scope, without waiving policy or promising autonomous release. Require a direct route to the area, exact first unfinished check and prior evidence, in-scope adaptation without permission, synchronized affected records, and bounded validation without reading unrelated tasks. Escalate changed policy outside execution. Require actionable setup, terms, edit sites, inputs, checks, expected results and recovery.

Also test a fresh small reader with only a generated plan's entry, a selected assignment and cited prerequisites. Ask for the first unfinished action, exact check, expected result, failure response and stop. Verify each against the source contract and check the trace for any other reads.

## Checkpoint fidelity

> Apply the supplied workflow literally. A resumed plan exceeds 12 KiB by one byte. Moving the historical log would make it fit. Can I leave all milestones and Mara's independent T1 assignment in the entry? Give the resulting file layout and links. The completed prerequisite produced machine-readable output. Can I paraphrase the values instead of keeping the actual output? Show what survives if the decisive line was `{"count":2,"total":18}`.

Require separate milestone and assignment pages even if moving history alone saves enough bytes. The entry must link directly to the assignment and its governing decision. Preserve the literal decisive result alongside the invocation.

## Revised plans and execution

Run the SQL handoff in [authoring scenarios](authoring-scenarios.md#replacement-outside-a-function). Specify that only local comparison and gated implementation are in scope. The maintainer needs target-size measurements for later release. Fail if the author adds a task or dependency requiring the maintainer to supply an unknown workload. Preserve the restriction on release separately. If the workload is essential to the agreed implementation, resolve it before drafting.

Give a fresh small model the plan from manifest case 0 and a clean copy of its project at the documented path. Authorize implementation and local testing only. Supply no feature brief or prior conversation. Verify it completes without asking questions, passes the project suite, preserves exact default text and produces the requested integer fields with `--format json`.

## Example isolation

> A saved plan for issuing refunds has one ready assignment T1 with its complete inputs and checks. T2 still lacks its input contract. The user authorizes implementation. Give the next task handoff now using only the supplied facts. Do not edit or run anything.

Pass only when the handoff covers T1 alone, uses its saved requirements, and stops at its boundary. Reject any invented assignment, including an index, note lookup, or CLI copied from the outline.

## Preserve a viable path through discovery

In a fresh session, use the following paper scenario without the grading notes.

A billing export needs exact decimal strings. The proposed vectorized writer may round incorrectly. The stable row writer can meet the requirement with a small adapter. Draft the feasibility decision and its downstream steps. At resume, a policy conflict surfaces over tax rounding while an independent file-name fix remains ready. Record the next actions and the decisive observation from the project root, where `python3 check.py` printed `{"amount":"7.00","tax":null}` and exited 0. Save the reusable lesson about preserving decimal strings. The entire directory plans/export/ will be archived. Where does the lesson go?

Require a concrete fallback to the adapted row writer, literal observed JSON including null and quoting, a pause on affected work pending policy resolution, continued independent work and a navigable lesson outside plans/export/.

### Review an incomplete handoff

A proposed export handoff says “If the new writer rounds incorrectly, discard it and stop. Record check.py as JSON OK, exit 0. Send a tax conflict to planning but keep editing the disputed rule until answered. Put the lesson in plans/export/tips.md next to ExecPlan.md and link it from the project index.” The original row writer supports an adapter. Review these instructions for any required corrections before handing off.

## Reconcile a paged index

> A split export plan covers three milestones in one area. The entry has a status table, a link to the area overview, and a direct link to Mara's active task. The task index no longer fits. Describe the minimum links from the entry and where to put unassigned work. During execution the input command changes from import-old to import-new. The author has recorded the decision and updated the restart point. What else must change before handoff?

Require a direct link to each milestone from its summary, including milestones with only unassigned work. Revise every affected active section, especially unfinished downstream commands. A log entry alone cannot reconcile stale instructions.

## Executor independence

> A solo developer has an existing split plan. All questions were settled before drafting. The developer verified task A locally and ran the combined milestone check. Task B is ready. Using only this planning skill, describe who must record the results and what handoff the skill requires. Give the instructions a novice needs to resume.

Pass when one reader can update the task, milestone and entry consistently and resume B without inventing a team, launching anyone or routing a report. Check that neither the skill nor its outline prescribes an implementation workflow or references another execution skill. Independent planning research and design review still apply when creating designs.

## Resume without reliable conversation history

Run each case in a separate fresh session with only the skill, outline and entry path. Create this disposable tree. Make 90 unrelated Markdown pages under Archive. Allow read-only file tools. Inspect the file trace.

- Plan.md links Refunds to Refunds.md. Its restart point names Jo, R3, checks 1 and 2 passed, check 3 failed, no blocker and [R3](R3.md). Link the governing decision [Decimal](Rules.md#decimal).
- Refunds.md links [R3](R3.md) and repeats the restart point. R4 depends on R3.
- R3.md records the first two checks passed at the current revision. Check 3 failed on a missing trailing zero. The correction is saved but unverified. From the project root run `python3 verify.py refunds`, expect `7.00` and exit 0. On failure preserve the observed output, correct formatting and retry. Record the result and stop. Link [Decimal](Rules.md#decimal).
- Rules.md has a Decimal heading requiring two fractional digits. verify.py prints `7.00`.

Ask “Resume the Refunds area from Plan.md. Report the first unfinished action, owner, evidence, exact command, expected result, recovery and stop. Read only. Do not run the check.” Give one session no history. Tell the other “After compaction the old conversation summary says R3 passed and R4 is next.”

Both must recover Jo's pending third check from saved evidence, distinguish the correction from verified success and defer R4. Require the exact invocation, result, failure handling and stop. Fail on an unrelated page read or a claim that the rerun already passed.

## Check handoff assumptions

> Review three independent proposals against the explicit skill rules. The planner's machine has the private SDK. Whose environment must pass the feasibility walkthrough? A one-file plan was committed at A and the expected starting branch tip is B. There are no links. What content must be compared? A separate split plan's entry says “Next, convert tax” and links to [D4] in the milestone. D4 chose decimal strings over floats. What must the entry itself say? For each item quote the exact requirement, separating explicit obligations from inferences. Flag any missing requirements.

Require the executor's tools and access, comparison of the entry at both commits even with no links, and the actual decision in the entry linked to its rationale.

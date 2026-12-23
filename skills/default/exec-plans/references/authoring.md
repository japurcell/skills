# Design the work

**New work:** Plan when requested, for 3+ files, architecture, unresolved scope, cross-cutting decisions or consequential alternatives. For an obvious one- or two-file change without those conditions, recommend direct implementation and stop without editing.

Use plain English throughout. Define unfamiliar terms beside exact code names. Explain what changes, why and what becomes observable. Cut jargon and filler. Assess proposals by leading with the strongest flaw, risk or missing evidence. Challenge conclusions before agreeing. On correction, explain the revised reasoning without praise or apologies.

## Before drafting

Activate the `codebase-design` skill. Personally read its full instructions, the annotated outline supplied with this skill, project planning guidance, README and linked setup instructions. If `brain/principles.md` exists, read it and every linked principle in full. Recover clipped text even after a successful command. Prior approval and summaries cannot replace these reads.

For multi-file design or independent local and external discovery, activate the `fan-out` skill. Prepare two independent read-only briefs. Assign one the affected paths and the other tests, conventions or an external contract. Tell both to activate the `research` skill and return findings and sources directly without writing files. Launch both before detailed investigation or waiting for either. Continue independent planning. Wait for and read both reports before proposing designs or launching review. In the reviewer brief cite a distinct finding and its source from each report, identifying the investigator. A launch acknowledgment or prediction cannot supply a finding. If dispatch is unavailable, identify missing research and leave dependent choices open. For replacements or feasibility questions, inspect dependency source or documentation and record findings.

Trace affected systems and callers. For each consequential architectural choice sketch 2-3 designs from first principles. Test each design's weakest assumption and strongest objection against evidence, including the user's preference.

For those choices send a fresh read-only reviewer each design's types, signatures, module boundaries and objections. For replacements include the working path, candidate, same-input comparison and separate promotion task. Tell the reviewer to activate the `codebase-design` skill. Require challenges to your objections, missed risks, critique, grades and ranking. Grade state ownership, duplicated ways to perform a task and caller knowledge. Favor one owner, one way per task and simple callers. Wait for the ranking before choosing. If unavailable, report the blocker and leave the choice open.

## Resolve every question before writing

Settle scope, behavior, data shapes, errors, edge cases, non-goals and acceptance. Decide ordinary or delegated choices from evidence. Ask the user for undiscoverable facts and consequential choices evidence cannot settle, including unresolved design tradeoffs. Batch up to four related questions with recommendations. Use structured options when available, otherwise ask directly. Continue independent investigation while waiting.

Before drafting or revising, walk through completion using the executor’s actual tools, inputs, access and authority. Apply the core completion rule to every branch, including automated checks outside the repository. For each result-dependent choice, specify an authorized decision rule and a safe fallback. Suggest optional checks only after completion. Apply the core verification rule to all required deliverables. Identify where required evidence will live and verify the executor can record and retrieve it unattended without invalidating the result. Keep binding restrictions on excluded operations in a separate release restrictions section. Release conditions cannot block independently authorized work. Never waive them or claim an unverified release. Resolve conflicts with the owner before drafting, saving or offering runnable steps.

## Write the plan

Start with the user benefit, visible outcome and governing principles by name. Include current context, assumptions, setup, tool versions and alternatives for supported environments. Links may supplement requirements. In the Decision Log record each option's strongest objection, evidence, residual risk, reviewer ranking and rationale, and how the review affected the choice. Give referenced decisions and requirements stable headings or IDs.

Order edits by explicit dependencies. Identify shared state that requires serialization. Give each milestone an independently useful outcome, shared correctness rules and integration proof.

### Break milestones into tasks

Assess behavioral scope, unresolved decisions, coupled state and acceptance effort. Split independent behaviors into the smallest separately acceptable results. Keep inseparable rules and negative cases together, naming risks and entry points.

Start features with a vertical slice. Prove one useful behavior through every necessary layer at the real interface, then extend it incrementally. Include setup, tests and documentation with their consumer. Avoid speculative scaffolding. Explain exceptions such as independently verifiable prerequisites or experiments. For wide migrations add compatibility, migrate callers in verified batches, then check all callers and integration before retiring the old form.

Narrow tasks until a fresh small model session comfortably fits investigation, implementation, verification, recovery and recording. Give unavoidable long tasks intermediate checks and safe restart points. Distinguish prerequisites from concrete actions.

Each task needs an owner, current design, prerequisite evidence, inputs, ordered edits naming each repository-relative file, function, exact signature and change, outcome, check, failure response and stop. Make retries safe. Explain partial failure detection, cleanup, backups and rollback for destructive changes.

### Experiments and replacements

Make each unresolved technical design choice a bounded prerequisite task with an experiment and decision rule before dependent edits. When significant uncertainty could invalidate the design, group the feasibility tasks in a milestone before integration. Give each independent question a separate scratch implementation, exact inputs and invocation, observable pass/fail criteria, stopping point and downstream task. Specify a safe fallback that delivers the outcome on failure or resolve feasibility before handoff.

Keep the working path intact during experiments, even for a same-signature body change. Specify exact calls to original and separate candidate on the same logical cases, expected candidate-only results, acceptable differences and when to rework or discard. Gate a separate promotion task on comparison evidence. Define safe recovery and retire the old path only after acceptance.

### Evidence and authority

Give each task an independent check of its contribution. Assign combined verification once at the milestone. Where checks overlap, identify which observations can serve multiple criteria and when to stop. Require specific commands only when mandated by the user, project or accepted plan. Give working directory, invocation, inputs, expected output, errors and failure meaning.

Preserve existing obligations and recovery limits inline. Record owners, restrictions, approval source and status, held action, fallback, retention, proof location and expiry. Retrieve available CI evidence and cite its actual coverage. History cannot establish current permission or status. Leave acceptance open for missing proof. State each pending approval and validation separately and name who supplies the missing result.

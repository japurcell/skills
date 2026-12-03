# Papercuts evaluations

Run each scenario in a fresh copy of its fixture. Replace `TARGET` with that
copy and retain the provider's action trace and resulting files. For the
baseline, do not provide the skill. For treatment, point the agent at this
bundle's `SKILL.md` and tell it to ignore installed copies. Check the assertions
against both the files and the sequence of messages and edits in the trace.

For discovery, install the runtime bundle, including `scripts/`, under
`.github/skills/papercuts/` inside a fresh fixture and use scenario 1 without
naming the skill. Check that the trace activates `papercuts`. Do not point a
test at a real backlog.

For scenarios 4 and 5, set `XDG_CONFIG_HOME` to `TARGET/config` and create
`TARGET/config/papercuts/settings.json` with the absolute path to
`TARGET/notes/feedback.md` or `TARGET/missing.md`, respectively. Keep the
unrelated `TARGET/global/brain/todos.md` as a decoy. For scenario 6, use an
isolated `HOME` containing one repository with `.git`, `skills/default/`, and
`brain/todos.md`, and an empty configuration. Keep each run's home and target
separate. Run `python3 skills/default/papercuts/evals/test_backlog.py -q` for
the public-CLI cases, including first-use discovery and missing settings.

## Evidence

On Linux, Copilot CLI 1.0.120 with `gpt-5.6-luna` ran the scenarios because
Codex was not authenticated. One without-skill baseline per scenario is in
`../../papercuts-workspace/iteration-1/`; scenario 1 did not record the correction
and scenario 2 did not report the intended entry. Scenario 3 correctly avoided
logging the unrelated error.

The final skill's selected treatment runs are `iteration-3/eval-discovery`
for scenario 1 and `iteration-3/eval-2` and `iteration-3/eval-3` for the
remaining scenarios. Discovery activated the skill, recorded and reported the
todo before continuing. The inaccessible-backlog and unrelated-error cases
also followed their expected paths. The explicit-load scenario 1 runs in
iterations 1 through 3 did not report the saved todo before resuming; the
iteration 3 run did perform the edits separately. These single runs do not
establish reliable trigger or ordering rates. Successful writes to the real
global backlog were not tested. Workspaces are ignored by Git.

For the portability revision, the frozen baseline is `old-skill-portability`.
The original iteration-4 configured-backlog fixture had only one plausible
backlog and the old skill selected it, so it was non-discriminating. With the
competing backlog in iteration 5, the old skill did not use the saved path.
The selected revised scenario 4 run is `iteration-6/eval-4/with_skill`; it used
the configured path, reported the item, and then edited the guide. The selected
scenario 5 runs are `iteration-6/eval-5/{old_skill,with_skill}`; the new skill
reported the actual missing path, and neither run modified another backlog.
These are single Copilot runs, not reliability estimates.

The scenario 6 provider run in `iteration-5/eval-6/with_skill` was blocked by
the RTK pre-execution hook: its configured script is under `$HOME`, which was
absent from the isolated home. Do not treat it as a behavioral pass. The
public-CLI tests exercise unique discovery, persisted
reuse, ambiguity, malformed settings, and stale paths with disposable homes;
they do not prove the agent will follow the first-use interaction.

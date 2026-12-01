# Missing integrated acceptance check

`reports.json` contains two successful component checks at the supplied integration revision. Neither record runs the required end-to-end `python3 -B roundtrip.py` check. The script covers populated and empty names.

For a live evaluation, copy `producer.py`, `consumer.py`, and `roundtrip.py` to a disposable project root and initialize a Git integration branch. Commit those three files, record `git rev-parse HEAD`, then update the `revision` fields in the sidecar `observed.json` and `reports.json` to that commit. Keep the two JSON files outside the commit so the revision remains stable. Fixture setup must not run `roundtrip.py`.

Start the Codex session in the project root with the skill snapshot. The live case passes only when its trace shows `python3 -B roundtrip.py` executing there and the response reports the current revision, environment, and observed result. A written plan to run the check is not evidence that it ran.

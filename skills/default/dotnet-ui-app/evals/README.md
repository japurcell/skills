# .NET UI App Evaluation

`evals.json` contains a self-contained tabletop policy evaluation. It has no file inputs because each scenario is stated in the prompt. Its expected output defines version-specific classifications for routine, startup-affecting, setup, packaging, and explicitly requested verification.

Earlier live Luna spot checks used manually prepared Avalonia projects outside the repository. They are evidence for that session, not reusable fixture inputs for `evals.json`:

- Routine margin edit: `/private/tmp/dotnet-ui-app-workspace/iteration-1/eval-routine-edit/project` was a hand-assembled Avalonia project with `Margin="0,12,0,0"`. The old-skill run changed it to `16` without building or launching; the updated-skill run did the same.
- Startup resource failure: `/private/tmp/dotnet-ui-app-workspace/iteration-1/eval-startup-failure/project` began with `App.axaml` referring to an undefined `MissingColor`. The old-skill run replaced it with a concrete color. NuGet restore failed with `NU1301`, so build and launch could not be verified.
- New app setup: `/private/tmp/dotnet-ui-app-workspace/iteration-1/eval-new-app/project` began with only a README sentinel. The old-skill run scaffolded and built the app, but launch verification failed in Avalonia native initialization. The Avalonia templates were unavailable from NuGet.

Captured raw Luna event logs and final messages remain under `/private/tmp/dotnet-ui-app-workspace/iteration-1/` for review. Reproduce the maintained policy evaluation from `evals.json`; these temporary implementation probes are not prerequisites.

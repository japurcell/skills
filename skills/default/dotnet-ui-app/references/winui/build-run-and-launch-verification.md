---
title: WinUI Build, Run, and Launch Verification
priority: CRITICAL
tags: winui, build, run, launch, verification, packaged, unpackaged, debugging
sources:
  - https://learn.microsoft.com/windows/apps/get-started/start-here
  - https://learn.microsoft.com/windows/apps/windows-app-sdk/deploy-packaged-apps
  - https://learn.microsoft.com/windows/apps/windows-app-sdk/deploy-unpackaged-apps
---

## What This Reference Is For

Use this file when the task involves building, running, launch failures, startup crashes, or final verification that a WinUI app actually opens on the current machine.

## Host Requirements

- WinUI 3 / Windows App SDK builds, MSIX packaging and deployment, and real app launch verification require Windows.
- For packaging/deployment tasks, building and packaging the requested artifact are intrinsically Required when feasible. On unsupported hosts, defer these checks until Windows is available, state the blocker, and report them as unverified.

## Required Workflow

1. Identify the real build target:
   - solution or project file
   - configuration
   - platform
   - packaged or unpackaged model
2. Build for setup or launch work, startup diagnosis, explicit build requests, and changes to startup, the initial shell/navigation route, startup-loaded resources, or packaged launch behavior when a build is needed to verify them. For routine UI edits unrelated to app launch, a build is discretionary.
3. Run when setup or launch work requires it, startup diagnosis needs launch evidence, or the user asks for it. Run after changes to startup, the initial shell/navigation route, startup-loaded resources, or packaging when they can affect launch behavior and the environment permits it; classify that host-dependent obligation as Required when feasible. Routine UI edits unrelated to launch are discretionary.
4. Use the launch path that matches the deployment model:
   - packaged local dev: normally Visual Studio deploy or another package-aware flow
   - unpackaged local dev: normally the built executable the user will actually run
5. When a launch check is required and feasible, verify real launch with objective evidence such as:
   - non-zero main window handle
   - expected window title
   - responsive process with visible shell
   - no immediate startup exception or crash
6. When the task includes launch verification, leave a successfully verified final app instance running so the user can see that it worked unless they explicitly asked not to.
7. If a required or requested launch check fails or is ambiguous, debug the failure before saying the app is ready. If the environment prevents a required check, report the concrete blocker.

## Packaged vs Unpackaged Rules

- Choose one model intentionally before wiring startup, persistence, and launch instructions.
- Packaged apps can rely on package identity and package-backed storage.
- Unpackaged apps must not assume package identity. Guard or replace APIs that require it.
- APIs such as `Windows.Storage.ApplicationData.Current` can fail in unpackaged runs even when the build succeeds.
- Do not mix packaged-only assumptions into an unpackaged startup path.

## Build and Launch Guidance

- Prefer explicit platform targets when WinUI output is sensitive to architecture defaults. If `AnyCPU` creates ambiguity, use `x64` for local verification.
- For unpackaged verification, prefer launching the built `.exe` from `bin\Debug\...\win-x64\` or the project-specific output path.
- After a successful final launch verification, do not immediately tear the app down just because verification succeeded; keep it open for the user unless it blocks the next required action.
- If `dotnet run` throws bootstrapper, deployment, or COM activation errors, treat that as a signal that the chosen launch path or packaging setup is wrong for the current app.
- Stop old app instances before rebuilding if they can lock output files.

### CLI Build and Run Commands

Always build and launch WinUI 3 applications targeting a specific architecture (e.g., `win-x64`) rather than relying on `AnyCPU`.

#### Unpackaged Development Mode (Recommended for fast CLI loop)

- **Build**:

  ```bash
  dotnet build -r win-x64 --self-contained false
  ```

- **Run**:

  ```bash
  dotnet run -f net8.0-windows10.0.19041.0 -r win-x64
  ```

#### Packaged Development Mode (MSIX deployment)

- **Build and package app bundle**:

  ```bash
  dotnet build /p:GenerateAppxPackageOnBuild=true
  ```

- **Publish/Build standard installer artifact**:

  ```bash
  dotnet publish -c Release -r win-x64 /p:GenerateAppxPackageOnBuild=true /p:PublishProfile=Properties\PublishProfiles\win10-x64.pubxml
  ```

## Debugging Startup Failures

- Separate environment problems from app-code startup crashes.
- If the app exits before showing a window, inspect the startup path first:
  - `App.xaml`
  - merged resource dictionaries
  - converters
  - `MainWindow`
  - services used during startup
- For startup or manifest issues, compare the current app against a fresh `dotnet new winui` scaffold for the same packaging model before broader surgery.
- For opaque `MSB3073` and `XamlCompiler.exe` failures, simplify back toward the template-generated startup and shared-resource shape before making further structural changes.
- Restore complex startup pieces incrementally when the failure point is unclear.
- If diagnostics look stale or inconsistent with the current files, run a clean build once before deeper surgery.
- Prefer restoring the last known-good template-based shared-resource state over moving styles inline as the long-term fix.
- When using unpackaged startup, review persistence, notifications, storage, and activation code for hidden package-identity assumptions.

## Exit Criteria

- When build verification is in scope, the build succeeds from the intended local workflow.
- When launch verification is in scope, the app launches from the intended local workflow.
- When launch verification is in scope, confirm a real top-level window or equivalent expected UI.
- When startup diagnosis is in scope, no unresolved startup exception remains.

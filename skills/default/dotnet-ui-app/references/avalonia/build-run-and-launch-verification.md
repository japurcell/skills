---
title: Avalonia Build, Run, and Launch Verification
priority: CRITICAL
tags: avalonia, build, run, launch, verification, dotnet, desktop
sources:
  - https://docs.avaloniaui.net/docs/get-started/
  - https://docs.avaloniaui.net/docs/deployment/
---

## Use For

Building, running, startup debugging, and verifying an Avalonia app actually opened.

## Workflow

1. Identify solution/project, target framework, configuration, runtime identifier if relevant, and target platform.
2. Build for setup or launch work, startup diagnosis, explicit build requests, and changes to startup, the initial shell/navigation route, startup-loaded resources, or packaged launch behavior when a build is needed to verify them. For routine UI edits unrelated to app launch, a build is discretionary.
3. Run when setup or launch work requires it, startup diagnosis needs launch evidence, or the user asks for it. Run after changes to startup, the initial shell/navigation route, startup-loaded resources, or packaging when they can affect launch behavior and the environment permits it; classify that host-dependent obligation as Required when feasible. Routine UI edits unrelated to launch are discretionary.
4. When a launch check is required and feasible, confirm a visible window, expected title/content, responsive app, and no immediate crash. If the host prevents a required check, report the concrete blocker and leave it unverified.
5. If a required or requested launch check is ambiguous, debug it before saying the app is ready. If the environment prevents a required check, report the concrete blocker.

## Commands

- `dotnet restore`
- `dotnet build`
- `dotnet run --project ./MyApp.csproj`
- `dotnet build ./MyApp.sln`
- `dotnet build -c Release`

## Startup Checks

- `Program.cs`
- `App.axaml`
- `App.axaml.cs`
- `MainWindow.axaml`
- `MainWindow.axaml.cs`
- lifetime configuration
- theme/style includes
- resource dictionaries
- assets
- view locator/data templates
- DI startup code
- platform-specific services

## Common Failures

- Missing templates or restore failure.
- `x:Class` or namespace mismatch.
- Resource URI/path problems.
- Style selector errors.
- Missing theme include.
- Binding errors in debug output.
- Platform-specific API used unguarded.
- Missing native dependency.

## Automated Headless UI Testing

To run integration tests that verify actual UI layouts, bindings, controls, and events in a CI or headless CLI environment:

### Packages Required

- `Avalonia.Headless`
- `Avalonia.Headless.XUnit` (or `Avalonia.Headless.NUnit`)

### Implementation Pattern

1. Add an assembly-level attribute to your test project to specify the application builder provider:

   ```csharp
   [assembly: AvaloniaTestApplication(typeof(MyProject.Tests.AppBuilderProvider))]
   ```

2. Define the setup provider class:

   ```csharp
   public class AppBuilderProvider
   {
       public static AppBuilder BuildAvaloniaApp() =>
           AppBuilder.Configure<App>()
               .UseHeadless(new AvaloniaHeadlessPlatformOptions());
   }
   ```

3. Write standard facts using `[AvaloniaFact]` instead of standard `[Fact]` to force execution on the headless UI Thread:

   ```csharp
   [AvaloniaFact]
   public void Button_Click_Should_Update_Message()
   {
       var window = new MainWindow();
       var btn = window.FindControl<Button>("SubmitButton");
       var txt = window.FindControl<TextBlock>("StatusText");
       
       // Trigger user interaction headlessly
       btn.Command.Execute(null);
       
       Assert.Equal("Submitted!", txt.Text);
   }
   ```

## Exit Criteria

- When build verification is in scope, the build succeeds.
- When launch verification is in scope, the app launches and the expected top-level UI appears.
- When startup diagnosis is in scope, no unresolved startup exception remains.

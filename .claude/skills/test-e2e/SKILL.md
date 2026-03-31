---
name: test-e2e
description: Run Playwright visual QA against the running app. Verifies UI renders correctly, interactions work, and takes screenshots.
user-invocable: true
allowed-tools: "Bash, Read, Agent"
argument-hint: "[page-or-feature]"
---

# End-to-End Visual QA with Playwright

Run visual verification of the remixX app using the `qa-playwright` agent.

## What to test

If `$ARGUMENTS` is provided, focus testing on that specific page or feature.
Otherwise, run the full test suite:

1. **Landing page** — upload zone renders, prompt input visible, dark theme consistent
2. **Upload flow** — file can be selected, progress shown
3. **DAW view** — tracks render with waveforms, transport controls work, mixer visible
4. **Interactions** — play/pause, fader drag, mute/solo toggles

## Execution

Spawn the `qa-playwright` agent with this task:

> Verify the remixX app at http://localhost:3000. Test: $ARGUMENTS
> If no specific area was requested, test: landing page rendering, upload zone, navigation to project page, and overall visual consistency.
> Take screenshots at each verification step. Report PASS/FAIL with details.

If any checks FAIL, report the issues and suggest fixes. If the app isn't running, tell the user to run `/dev` first.

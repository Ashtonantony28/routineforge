# 0001: Run automations in our own app, not Samsung Modes & Routines or Tasker

- Status: Accepted
- Date: 2026-12-02

## Context
The goal is AI-generated automations that install on a Galaxy S26 without hand-building them.
Samsung Modes & Routines has no file import or public API. Tasker and MacroDroid import files, but
their formats are undocumented (Tasker uses numeric action codes with positional arguments), so a
generated file can fail silently. Automate stores binary flowcharts.

## Decision
Define our own versioned JSON schema and ship a small open-source Android runtime (the RoutineForge
app) that imports it from a link, QR code or file. A Tasker exporter may be added later as a second
output; it is not the primary path.

## Consequences
- Every field Claude can emit is one the runtime is guaranteed to understand, and both sides are
  testable in CI.
- We only offer what an ordinary Android 16 app may do: no Wi-Fi, mobile-data or airplane-mode
  toggles (those become `open_settings` panels). Privileged actions via Shizuku are a stretch goal.
- The user installs a sideloaded APK and grants permissions once.

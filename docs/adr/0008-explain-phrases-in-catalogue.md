# 0008: Plain-English phrases live in the catalogue

- Status: Accepted
- Date: 2026-12-09

## Context
People import automations from a QR code or a link, so they need to read what one does before
installing it. The app showed raw type names ("dnd · priority"), the gallery showed only the
description Claude wrote, which can drift from what the JSON actually does.

## Decision
Each catalogue item carries a `say` template (`catalogue.SAY`, exported in `schema/catalogue.json`).
A tiny template language (`{f}`, `{f:02}`, `{f:dur}`, `{f?A|B}`, `{f=v?A|B}`) is rendered by
`routineforge.explain` and its Kotlin twin `Explain.kt` into one sentence:
"When ..., if ...: X, then Y." The text is derived from the JSON, never from the description.
`tests/fixtures/explain-golden.json` (library, valid fixtures and extra branch cases, covering every
catalogue type) pins identical output in both languages.

## Consequences
The gallery cards, the import preview and the app list show the same generated sentence. Adding a
catalogue item now also needs a phrase; a test fails if one is missing or never exercised.
English only for now.

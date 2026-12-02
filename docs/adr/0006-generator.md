# 0006: Generation = structured output + validator + one repair turn

- Status: Accepted
- Date: 2026-12-02

## Decision
Claude Opus 5.5 (adaptive thinking, effort medium, server-side refusal fallback) is called with
`output_config.format` set to the structured schema, so output is always schema-shaped JSON. The
full validator then runs; if it reports errors, one repair turn sends the exact codes back. The CLI
and the phone app use the same prompt and schema files (generated, bundled as app assets).

## Consequences
Shape errors are impossible and semantic errors get one chance to be fixed. Live quality is
measured by `python -m routineforge.evalset` (40 requests), which needs an API key.

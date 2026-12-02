# CLAUDE.md: conventions for RoutineForge

1. **Every change ships with a Verify command** in its PR description (see README "Verify").
2. **The catalogue is the single source of truth** (ADR 0002). After editing it run
   `rf schema --write` and commit the generated files; CI fails if they drift.
3. **Twin validators stay in lockstep** (ADR 0004): a rule change updates `validate.py`,
   `Validator.kt` and `tools/build_fixtures.py` together. Regenerating fixtures is a reviewed change.
4. **Every field is required** (ADR 0003). No runtime defaults.
5. Only actions an ordinary Android app may perform go in v1; privileged ones need a new ADR.
6. Library changes go through `tools/build_library.py` and must pass `rf validate library bundles`.
7. Never commit to `main` directly; one logical change per PR; commit messages explain why.

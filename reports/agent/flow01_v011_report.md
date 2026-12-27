# FlowSentinel report: flow01_v011.xml

**Status:** fixed  |  **Risk score:** 0.998  |  **Fix rounds:** 1

## schema_mismatch
- Found by: both (model probability 0.998), at flow01
- Why it matters: The DataWeave script references a field that is not in the declared input (the name or its case differs).
- Recommended fix: Align field names with the input contract, including case, and add a contract test for the mapping.
- Prevention: Add contract tests that compare each transform with the declared input fields.
- Similar past incident: Downstream rejects messages because mapped attributes are missing.
- Similar past incident: Transform output has null fields after the upstream payload field names changed.
- Applied: flow01: aligned field names with the declared input

## Verification (critic: models + rules)
- Round 1: resolved ['schema_mismatch'], introduced none, still flagged none

Patched flow written to `reports\agent\flow01_v011_fixed_r1.xml`. Review the diff before merging.
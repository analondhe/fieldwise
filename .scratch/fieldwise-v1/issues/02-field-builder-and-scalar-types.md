# 02: Field definition builder and scalar field types

**What to build:** A user can define fields with a name, type (text, number, money, date, boolean, list of text), description, required flag, optional pattern, and optional allowed values, in a proper builder UI with add/edit/reorder/remove. Invalid definitions are rejected with clear errors. Extracted values are normalized by type (money → decimal, date → ISO 8601, etc.) and each field gets a status of `invalid` (fails type/constraint) or `missing` (no value returned) where applicable.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] Builder UI supports all scalar types, required, pattern, allowed values, reorder, and remove
- [ ] API rejects invalid definitions (empty name, duplicate names, unknown type, bad pattern) with structured errors
- [ ] Field definitions are turned into a runtime schema used for structured model output
- [ ] Money, number, date, boolean, and list values are parsed and normalized
- [ ] Values that fail type, pattern, or allowed-values checks get status `invalid`
- [ ] Required fields with no value, and any field with no value, get status `missing`
- [ ] Results UI shows normalized values and status per field
- [ ] API tests (fake model) cover each type's normalization, each constraint, and missing/invalid statuses

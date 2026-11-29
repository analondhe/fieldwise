# 02: Field definition builder and scalar field types

**What to build:** A user can define fields with a name, type (text, number, money, date, boolean, list of text), description, required flag, optional pattern, and optional allowed values, in a proper builder UI with add/edit/reorder/remove. Invalid definitions are rejected with clear errors. Extracted values are normalized by type (money → decimal, date → ISO 8601, etc.) and each field gets a status of `invalid` (fails type/constraint) or `missing` (no value returned) where applicable.

**Blocked by:** 01

**Status:** done (2026-11-28)

- [x] Builder UI supports all scalar types, required, pattern, allowed values, reorder, and remove
- [x] API rejects invalid definitions (empty name, duplicate names, unknown type, bad pattern) with structured errors
- [x] Field definitions are turned into a runtime schema used for structured model output
- [x] Money, number, date, boolean, and list values are parsed and normalized
- [x] Values that fail type, pattern, or allowed-values checks get status `invalid`
- [x] Required fields with no value, and any field with no value, get status `missing`
- [x] Results UI shows normalized values and status per field
- [x] API tests (fake model) cover each type's normalization, each constraint, and missing/invalid statuses

**Notes (2026-11-28):**
- Owner decisions: values that pass the type check are `unverified` until the source check (ticket 03) can verify them; the model copies values as printed and code parses them, never guessing ambiguous formats ([ADR 0016](../../../docs/adr/0016-model-copies-raw-code-normalizes.md)).
- Type names in the API: `text`, `number`, `money`, `date`, `boolean`, `list_of_text`. Money is returned as a decimal string (`"1234.56"`), dates as `YYYY-MM-DD`.
- Pattern (full match) and allowed values (case-insensitive, returns the canonical spelling) apply to text and to each item of a list; other types reject them.
- Each result now carries `status`, `status_detail` (reason), and `original_value` (as printed). SQLite migrations via `PRAGMA user_version`.
- Builder reorder: drag handle, Alt+↑/↓, or the row menu (no drag-and-drop dependency).
- Tests: `api/tests/test_field_types.py` (127 tests in total).

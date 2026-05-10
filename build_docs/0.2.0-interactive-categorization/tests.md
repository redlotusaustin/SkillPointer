# Test Scenarios: Interactive Categorization for Uncategorized Skills

## Testing Strategy

- **Unit tests**: Each new function tested in isolation with mocked I/O (`unittest.mock.patch` for `input()`, `open()`, `Path`)
- **Integration tests**: Full `main()` runs with `tmp_path` fixtures, mocked `input()` for interactive paths
- **Edge cases**: Invalid inputs, corrupted files, permission errors, empty states
- **Backward compatibility**: All existing tests pass unchanged; `--batch` mode produces identical results to v1.1.0
- **No CLI subprocess tests**: All tests call `main()` directly with argv lists, not `subprocess.run()`

## Happy Path Tests

| ID | Scenario | Input | Expected Outcome | Maps to Requirement |
|----|----------|-------|------------------|---------------------|
| T-HP-1 | User selects existing category by number | `prompt_category("xyz-tool", ["security", "git", "devops"], 0)` with input `"1"` | Returns `("security", False)` | FR-2 |
| T-HP-2 | User creates new category by typing name | `prompt_category("xyz-tool", ["security"], 0)` with input `"my-new-cat"` | Returns `("my-new-cat", False)` | FR-3 |
| T-HP-3 | User skips by pressing Enter | `prompt_category("xyz-tool", ["security"], 0)` with input `""` | Returns `(None, False)` | FR-4 |
| T-HP-4 | User picks category, applies to all | `prompt_category("xyz-tool", ["security"], 3)` with inputs `"1"`, `"y"` | Returns `("security", True)` | FR-5 |
| T-HP-5 | Mappings loaded on startup | JSON file with `{"xyz-tool": "security"}` | `config.custom_mappings == {"xyz-tool": "security"}` | FR-7 |
| T-HP-6 | Mapped skill skips prompt | Skill "xyz-tool" in mappings as "security", run `main()` without mocking input | No prompt called; skill goes to `vault/security/` | FR-7 |
| T-HP-7 | Mappings saved after prompt | User picks "security" for "xyz-tool" | `.skillpointer-mappings.json` contains `{"xyz-tool": "security"}` | FR-6 |
| T-HP-8 | `--batch` skips all prompts | 3 uncategorized skills, run `main(["--batch"])` | All go to `_uncategorized`; no `input()` calls | FR-8 |
| T-HP-9 | Apply-to-all assigns remaining skills | 3 uncategorized; user picks "security" + "yes" for first | All 3 go to `vault/security/`; all 3 in mappings file | FR-5, FR-6 |
| T-HP-10 | Custom mapping overrides heuristic | Mapping `{"python-pro": "security"}` | `get_category_for_skill("python-pro", mappings)` returns `"security"` | FR-9 |

## Edge Case Tests

| ID | Scenario | Input/Condition | Expected Behavior | Maps to Requirement |
|----|----------|-----------------|-------------------|---------------------|
| T-EC-1 | User enters number out of range | `prompt_category(...)` with input `"99"` (only 5 categories) | Prints "Invalid selection", re-prompts | FR-2 |
| T-EC-2 | User enters non-numeric, non-empty string | Input `"  "` (whitespace only) | `sanitize_category_name` returns `""`; re-prompts | FR-3 |
| T-EC-3 | User enters category with path traversal | Input `"../../etc"` | Sanitized to `"etc"` (dots and slashes stripped) | FR-3 |
| T-EC-4 | User enters category with special chars | Input `"My Category!!"` | Sanitized to `"my-category"` | FR-3 |
| T-EC-5 | User enters category with underscores | Input `"my_custom_cat"` | Sanitized to `"my-custom-cat"` | FR-3 |
| T-EC-6 | User enters "y" for apply-to-all | Second prompt input `"y"` | `apply_to_all` is `True` | FR-5 |
| T-EC-7 | User enters "N" for apply-to-all | Second prompt input `"N"` | `apply_to_all` is `False` | FR-5 |
| T-EC-8 | User enters "yes" (full word) for apply-to-all | Second prompt input `"yes"` | `apply_to_all` is `True` | FR-5 |
| T-EC-9 | Only 1 uncategorized skill — no apply-to-all prompt | `remaining_count = 0` | No "apply to all" question asked | FR-5 |
| T-EC-10 | Empty mappings file (valid JSON `{}`) | `{}` in JSON file | `custom_mappings` is empty dict; no crash | FR-7 |
| T-EC-11 | Skill name with underscores | `"python_pro"` in mappings as `"programming"` | Lookup normalizes to `"python-pro"` and finds mapping | FR-7 |
| T-EC-12 | Skill name with mixed case | `"Python-Pro"` in mappings as `"programming"` | Lookup lowercases to `"python-pro"` and finds mapping | FR-7 |
| T-EC-13 | Mappings file missing entirely | No file at path | `load_mappings()` returns empty dict; no error | FR-7 |

## Error Scenario Tests

| ID | Scenario | Error Condition | Expected Handling | Maps to Requirement |
|----|----------|-----------------|-------------------|---------------------|
| T-ER-1 | Corrupt mappings JSON | File contains `{"broken": '` | `load_mappings()` prints warning; returns empty dict | NFR-2 |
| T-ER-2 | Mappings file permission denied | File is 000 permissions | `load_mappings()` prints warning; returns empty dict | NFR-2 |
| T-ER-3 | Mappings file write failure | Vault dir is read-only | `save_mappings()` prints warning; migration continues; mappings lost for this run | NFR-2 |
| T-ER-4 | Non-TTY stdin without `--batch` | `sys.stdin.isatty()` is `False` | Print error message; exit code 1; no files moved | NFR-4 |
| T-ER-5 | KeyboardInterrupt during prompt | User presses Ctrl+C during input | Caught by existing handler in `__main__`; exit code 130 | — |
| T-ER-6 | Mappings file has non-string values | `{"skill": 123}` | `load_mappings()` returns empty dict (validation failure) | NFR-2 |

## Integration Tests

| ID | Scenario | Components Involved | Expected Behavior | Maps to Requirement |
|----|----------|---------------------|-------------------|---------------------|
| T-IN-1 | Full interactive run: 1 uncategorized skill | `main()` + `prompt_category()` + `save_mappings()` | Skill categorized; mappings file created; pointer generated | FR-1, FR-6 |
| T-IN-2 | Full interactive run: 3 uncategorized, apply-to-all | `main()` + `prompt_category()` + `save_mappings()` + `migrate_skills()` | All 3 categorized; mappings has 3 entries; 1 pointer for that category | FR-5, FR-6 |
| T-IN-3 | Re-run after mapping: no prompts | `main()` with existing mappings file | Skills auto-categorized from mappings; no `input()` calls | FR-7 |
| T-IN-4 | Re-run with new uncategorized skill | Existing mappings + 1 new skill | Only new skill prompts; existing mapped skills skip | FR-7 |
| T-IN-5 | `--dry-run` interactive: prompts shown but no writes | `main(["--dry-run"])` with mocked input | Prompts displayed; no files moved; no mappings saved | NFR-3 |
| T-IN-6 | `--dry-run --batch`: no prompts, preview only | `main(["--dry-run", "--batch"])` | Uncategorized skills shown in preview; no `input()` calls | NFR-3, FR-8 |
| T-IN-7 | Heuristic match + custom mapping override | Skill "python-pro" with mapping to "security" | Goes to `vault/security/` not `vault/programming/` | FR-9 |
| T-IN-8 | New category created, pointer generated | User creates "my-custom" category | `my-custom-category-pointer` SKILL.md created in skills dir | FR-3 |
| T-IN-9 | Mixed: some heuristic, some uncategorized, some mapped | 10 skills: 5 matched, 3 mapped, 2 uncategorized | 5 auto-categorized, 3 from mappings, 2 prompted | FR-1, FR-7 |
| T-IN-10 | Custom category reused across runs | First run creates "dev-tools"; second run offers it in list | Second run's `existing_categories` includes "dev-tools" | FR-3 |

## Security Tests

| ID | Scenario | Attack Vector | Expected Protection | Maps to Requirement |
|----|----------|---------------|---------------------|---------------------|
| T-SC-1 | Path traversal in category name | Input `"../../../etc"` | Sanitized to `"etc"`; no directory escape | — |
| T-SC-2 | Null bytes in category name | Input `"cat\x00evil"` | Sanitized; null bytes stripped or rejected | — |
| T-SC-3 | Very long category name | Input 1000+ characters | Sanitized normally; no buffer overflow (Python strings are safe) | — |

## Performance Tests

| ID | Scenario | Load Condition | Acceptance Criteria | Maps to Requirement |
|----|----------|----------------|---------------------|---------------------|
| T-PF-1 | `--batch` mode with 2000 skills | 2000 skill directories | Runtime within 10% of v1.1.0 `--batch` | NFR-1 |
| T-PF-2 | Pre-pass overhead measurement | 2000 skill directories | Pre-pass completes in < 200ms | NFR-1 |
| T-PF-3 | Mappings file load with 500 entries | 500-entry JSON file | Load completes in < 10ms | NFR-1 |

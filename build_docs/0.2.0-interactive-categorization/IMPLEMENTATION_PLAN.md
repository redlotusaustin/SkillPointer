# Implementation Plan: Interactive Categorization for Uncategorized Skills

## Feature Summary

Replace the silent `_uncategorized` dump in `migrate_skills()` with an interactive terminal prompt that asks users to assign categories to unrecognized skills. Persist custom mappings to a JSON file for idempotent re-runs. Add `--batch` flag to preserve non-interactive/CI behavior.

## Codebase Context

### Existing Patterns and Conventions

- **Single-file architecture**: All code lives in `setup.py` (~1031 lines). No `src/` layout.
- **`from __future__ import annotations`**: Used for forward references and modern type syntax.
- **`@dataclass` for Config**: Simple dataclass with `field(default_factory=...)` for mutable defaults.
- **`argparse` via `parse_args()`**: Returns `(Config, unknown_args)` tuple; agent/skill-dir/vault-dir applied post-parse.
- **ANSI output via `Colors` class**: `{Colors.WARNING}text{Colors.ENDC}` pattern for terminal coloring.
- **Error handling**: `try/except` with user-friendly printed messages; functions continue gracefully on failure.
- **Function signatures**: Docstrings with Args/Returns sections; type annotations on all parameters.
- **`__all__` export list**: Controls public API at module level.
- **Constants section**: `PROGRESS_LOG_THRESHOLD`, `BATCH_PROGRESS_INTERVAL` at module top.

### Reusable Components

- `Config` dataclass — extend with 3 new fields (`batch_mode`, `mappings_file`, `custom_mappings`)
- `Colors` class — use `WARNING`, `BOLD`, `CYAN`, `GREEN`, `FAIL`, `ENDC` for prompt styling
- `get_category_for_skill()` — extend with `custom_mappings` parameter (check before heuristics)
- `migrate_skills()` — extend with pre-pass, interactive prompting, batch-apply logic
- `parse_args()` — add `--batch` argument
- `main()` — add mapping load/save lifecycle, non-TTY detection
- `DOMAIN_HEURISTICS` keys — source of existing category names for prompt listing
- `_KEYWORD_LOOKUP` — unchanged, used by existing heuristic logic
- `PROGRESS_LOG_THRESHOLD` / `BATCH_PROGRESS_INTERVAL` — unchanged, used by migration logging

### Dependencies Already Available

- `json` (stdlib) — for mappings file serialization
- `os` (stdlib) — for `os.replace()` atomic writes
- `sys` (stdlib) — for `sys.stdin.isatty()`, `sys.exit()`
- `argparse` (stdlib) — for `--batch` flag
- `unittest.mock` (stdlib) — for test mocking of `input()` and file I/O
- `pytest` (dev dependency) — test framework
- `pytest-cov` (dev dependency) — coverage

### Gaps Between Design Docs and Current Codebase

| Gap | Current State | Required |
|-----|--------------|----------|
| `sanitize_category_name()` | Does not exist | New function |
| `load_mappings()` | Does not exist | New function |
| `save_mappings()` | Does not exist | New function |
| `prompt_category()` | Does not exist | New function |
| `Config.batch_mode` | Not present | New field |
| `Config.mappings_file` | Not present | New field (derived) |
| `Config.custom_mappings` | Not present | New field |
| `get_category_for_skill()` param | No `custom_mappings` arg | Extend signature |
| `parse_args()` `--batch` | Not present | New argument |
| `migrate_skills()` interactive | No prompting | Extend with pre-pass + prompt loop |
| `main()` mapping lifecycle | No mapping load/save | Extend |
| Non-TTY detection | Not present | Add before prompts |
| `__all__` exports | Exports `main`, `get_category_for_skill` | Add new functions |
| `__version__` | `"1.1.0"` | Bump to `"1.2.0"` |

---

## Stage 1: Utility Functions (Pure, No Side Effects)

Standalone functions with no dependencies on other new code. Fully testable in isolation.

### Step 1.1: Add `sanitize_category_name()` function

- **File**: `setup.py` — add in "Core Functions" section, before `get_category_for_skill()`
- **Convention**: Follow existing function style — docstring with Args/Returns, type annotations
- **Logic**: Lowercase → strip `..`/`/`/`\` → replace spaces/underscores with dashes → collapse consecutive dashes → strip leading/trailing dashes/dots → return empty if result is empty
- **Edge cases**: Null bytes, whitespace-only input, path traversal chars, very long strings
- **Test file**: `tests/test_setup.py` — add `TestSanitizeCategoryName` class
- **Success criteria**: All T-EC-2 through T-EC-5 and T-SC-1 through T-SC-3 pass

### Step 1.2: Add `load_mappings()` function

- **File**: `setup.py` — add after `sanitize_category_name()`
- **Convention**: Same function style; catch `json.JSONDecodeError`, `OSError`, `PermissionError` with warning prints to stderr; return empty dict on any failure
- **Validation**: Check all keys and values are strings; return empty dict if not
- **Test file**: `tests/test_setup.py` — add `TestLoadMappings` class
- **Success criteria**: T-HP-5, T-EC-10, T-EC-13, T-ER-1, T-ER-2, T-ER-6 pass

### Step 1.3: Add `save_mappings()` function

- **File**: `setup.py` — add after `load_mappings()`
- **Convention**: Atomic write via temp file + `os.replace()`; create parent dirs with `mkdir(parents=True, exist_ok=True)`; catch `OSError`/`PermissionError` with warning
- **Test file**: `tests/test_setup.py` — add `TestSaveMappings` class
- **Success criteria**: T-HP-7, T-ER-3 pass

### Step 1.4: Add `prompt_category()` function

- **File**: `setup.py` — add after `save_mappings()`
- **Convention**: Use `input()` for stdin; use `Colors` for styling; display numbered category list; re-loop only on invalid integer input (not on empty or valid new category)
- **Signature**: `prompt_category(skill_name: str, existing_categories: list[str], remaining_count: int) -> tuple[str | None, bool]`
- **Test file**: `tests/test_setup.py` — add `TestPromptCategory` class using `unittest.mock.patch("builtins.input")`
- **Success criteria**: T-HP-1 through T-HP-4, T-EC-1, T-EC-6 through T-EC-9 pass

---

## Stage 2: Config and CLI Extensions

Extend existing data structures and argument parsing. No new behavior yet — just the wiring.

### Step 2.1: Extend `Config` dataclass

- **File**: `setup.py` — `Config` class at line ~47
- **Changes**:
  - Add `batch_mode: bool = False`
  - Add `custom_mappings: dict[str, str] = field(default_factory=dict)`
  - Add `mappings_file: Path = field(default_factory=...)` — computed from `hidden_library_dir / ".skillpointer-mappings.json"` (needs `__post_init__` or default_factory referencing `hidden_library_dir`)
- **Implementation note**: Since `hidden_library_dir` uses `field(default_factory=...)`, `mappings_file` must use `__post_init__` to derive from it: `self.mappings_file = self.hidden_library_dir / ".skillpointer-mappings.json"`
- **Backward compat**: Existing `Config()` construction with positional args still works; new fields have defaults
- **Test file**: `tests/test_setup.py` — extend `TestConfig` with new field assertions
- **Success criteria**: Default config has `batch_mode=False`, `custom_mappings={}`, `mappings_file` derived from vault dir

### Step 2.2: Add `--batch` flag to `parse_args()`

- **File**: `setup.py` — `parse_args()` at line ~887
- **Convention**: Follow existing `--dry-run` pattern — `action="store_true"`, no default needed
- **Changes**: Add `parser.add_argument("--batch", action="store_true", help="Skip interactive categorization prompts")` and apply `config.batch_mode = args.batch` after existing `args.dry_run` block
- **Test file**: `tests/test_setup.py` — extend `TestParseArgs` with `test_batch_flag` and `test_combined_with_batch`
- **Success criteria**: `parse_args(["--batch"])` returns config with `batch_mode=True`; `parse_args([])` returns `batch_mode=False`

---

## Stage 3: Extend `get_category_for_skill()`

Add mapping override to existing categorization function. Minimal change, maximum backward compatibility.

### Step 3.1: Add `custom_mappings` parameter

- **File**: `setup.py` — `get_category_for_skill()` at line ~551
- **Changes**:
  - Add `custom_mappings: dict[str, str] | None = None` parameter
  - After `name_lower` computation (line ~572), before PR special case: check `if custom_mappings is not None and name_lower in custom_mappings: return custom_mappings[name_lower]`
  - Rest of function unchanged
- **Backward compat**: `custom_mappings=None` produces identical behavior to v1.1.0 — all existing tests pass without modification
- **Test file**: `tests/test_setup.py` — add mapping override tests to `TestGetCategoryForSkill`
- **Success criteria**: T-HP-10, T-EC-11, T-EC-12 pass; all existing `TestGetCategoryForSkill` tests pass unchanged

---

## Stage 4: Extend `migrate_skills()` with Interactive Prompting

The core behavioral change. This is the largest step and the riskiest.

### Step 4.1: Add pre-pass to count uncategorized skills

- **File**: `setup.py` — `migrate_skills()` at line ~639
- **Changes**: After `folders = list(active_skills_dir.iterdir())`, add pre-pass loop that counts skills where `get_category_for_skill(folder.name, config.custom_mappings) == "_uncategorized"`. Same filtering as main loop (is_dir, not pointer, not empty).
- **Result**: `uncategorized_folders: list[str]` and `remaining_uncategorized: int`

### Step 4.2: Add non-TTY detection

- **File**: `setup.py` — inside `migrate_skills()`, after pre-pass, before main loop
- **Logic**: If `not config.batch_mode and not sys.stdin.isatty()`: print error message and return empty `category_counts` (or raise SystemExit)
- **Convention**: Use `Colors.FAIL` for error message; follow existing error pattern in `setup_directories()`

### Step 4.3: Add interactive prompting in main loop

- **File**: `setup.py` — inside the main `for folder in folders:` loop
- **Changes**: When `category == "_uncategorized"` and `not config.batch_mode`:
  1. Check if `batch_apply_category` is active → use it, decrement counter
  2. Otherwise: build `existing_categories` list (sorted unique of `DOMAIN_HEURISTICS.keys()` + `config.custom_mappings.values()`), call `prompt_category()`
  3. If user provides category: update `config.custom_mappings`, call `save_mappings()`
  4. If `apply_to_all`: pre-assign remaining uncategorized to mappings, set `batch_apply_category` and `batch_apply_remaining`
  5. If user skips: category stays `"_uncategorized"`
- **Dry-run handling**: In `dry_run` mode, still show prompts (per PRD: "shows prompts but doesn't move files or save mappings"). The `--dry-run` check for `save_mappings()` should skip the write.
- **State tracking**: `batch_apply_category: str | None = None`, `batch_apply_remaining: int = 0` as local variables

### Step 4.4: Update existing tests for backward compatibility

- **File**: `tests/test_setup.py`
- **Changes**: All existing `TestMain` and `TestIntegration` tests must pass. Tests that call `main()` without `--batch` and have uncategorized skills will now trigger non-TTY detection → update those tests to pass `--batch` or mock `sys.stdin.isatty()`.
- **Affected tests**:
  - `test_full_workflow_with_multiple_skills` — has `"xyz-abc-123"` which is uncategorized. Must add `--batch` to argv or mock TTY.
  - `test_full_migration` — `"python-pro"` matches heuristics, so no prompt triggered. Should pass unchanged.
  - `test_dry_run_no_changes` — `"test-skill"` is uncategorized. Must add `--batch` or mock TTY.
  - `test_handles_existing_pointers` — pointer-only, no skills. Should pass unchanged.
  - `test_handles_empty_folders` — empty folder skipped. Should pass unchanged.

### Step 4.5: Add new integration tests

- **File**: `tests/test_setup.py` — add `TestInteractiveMigration` class
- **Tests**: T-IN-1 through T-IN-10, T-HP-6, T-HP-8, T-HP-9, T-ER-4
- **Pattern**: Use `tmp_path` + `unittest.mock.patch("builtins.input", side_effects=[...])` + call `main()` directly

### Success criteria for Stage 4:
- All existing tests pass (with backward-compat fixes from Step 4.4)
- T-IN-1 through T-IN-10 pass
- T-HP-6, T-HP-8, T-HP-9 pass
- T-ER-4 passes

---

## Stage 5: Wire Up `main()` and Final Polish

Connect everything together and handle edge cases.

### Step 5.1: Add mapping lifecycle to `main()`

- **File**: `setup.py` — `main()` at line ~969
- **Changes**: After `setup_directories()`, before `migrate_skills()`:
  ```python
  config.custom_mappings = load_mappings(config.mappings_file)
  ```
  No explicit `save_mappings()` call needed — `migrate_skills()` handles incremental saves.

### Step 5.2: Update `__all__` and `__version__`

- **File**: `setup.py`
- **Changes**:
  - `__version__ = "1.2.0"`
  - `__all__ = ["main", "get_category_for_skill", "load_mappings", "save_mappings", "prompt_category", "sanitize_category_name"]`

### Step 5.3: Update `pyproject.toml` version

- **File**: `pyproject.toml`
- **Changes**: `version = "1.2.0"`

### Success criteria for Stage 5:
- Version bump is consistent across `setup.py` and `pyproject.toml`
- `__all__` exports all new public functions
- Full test suite passes

---

## Stage 6: Comprehensive Testing

Fill in remaining test coverage gaps.

### Step 6.1: Add remaining unit tests

- **File**: `tests/test_setup.py`
- **Tests to add**: T-PF-1 (batch perf — timing test), any remaining edge cases not covered by earlier stages

### Step 6.2: Run full suite and verify coverage

- **Command**: `python3 -m pytest tests/ -v --tb=short`
- **Verify**: All tests pass; no regressions

### Success criteria for Stage 6:
- All test scenarios from `tests.md` are covered
- Zero test failures
- No regressions in existing tests

---

## Risk Areas Requiring Careful Implementation

1. **Backward compatibility of `get_category_for_skill()`**: The new `custom_mappings` parameter must be optional with `None` default. Changing the signature without a default would break `__all__` consumers and existing imports.

2. **Non-TTY detection timing**: Must happen inside `migrate_skills()` (not `main()`) because that's where prompts occur. However, tests call `main()` directly — need to either mock `sys.stdin.isatty()` or always pass `--batch` in tests that don't mock input.

3. **Dry-run + interactive prompts**: PRD says `--dry-run` without `--batch` should "show prompts but don't move files or save mappings". The `save_mappings()` call inside `migrate_skills()` must check `config.dry_run` before writing.

4. **Pre-pass performance**: The pre-pass iterates all folders. For large skill libraries (2000+), this adds O(n) stat calls. Must not duplicate the `any(folder.iterdir())` empty-folder check from the main loop — pre-pass should only check categorization, not emptiness (emptiness is checked in main loop).

5. **"Apply to all" edge case**: When user says "apply to all" but some remaining uncategorized skills already have mappings from a previous run. The `if key not in config.custom_mappings` guard in the pseudocode handles this — must implement correctly.

6. **`mappings_file` derivation in Config**: Using `__post_init__` to derive from `hidden_library_dir`. Must handle the case where `hidden_library_dir` is overridden after construction (as in `parse_args()`). Since `parse_args()` mutates `config.hidden_library_dir` directly, `__post_init__` won't re-fire. Solution: compute `mappings_file` in `main()` after `parse_args()` returns, or add a property/method.

7. **Atomic file writes**: `os.replace()` is atomic on POSIX but not on Windows (where it raises if destination exists). The project targets Linux/Mac per `Install.bat`/`Install.vbs` coexistence. If Windows support is needed, use `shutil.move()` as fallback or document POSIX requirement.

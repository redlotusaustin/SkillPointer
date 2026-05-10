# API Contracts: Interactive Categorization for Uncategorized Skills

## Overview

Defines the CLI interface additions, data schemas for the mappings file, and internal module interfaces for the interactive categorization feature.

## Data Schemas

### Mappings File (`.skillpointer-mappings.json`)

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "title": "SkillPointer Custom Mappings",
  "type": "object",
  "description": "Persistent mapping of skill names to user-assigned categories",
  "additionalProperties": {
    "type": "string",
    "pattern": "^[a-z0-9][a-z0-9-]*[a-z0-9]$",
    "description": "Category name (lowercase, dashes, min 2 chars)"
  },
  "propertyNames": {
    "pattern": "^[a-z0-9][a-z0-9._-]*$",
    "description": "Skill folder name (lowercase, dashes/underscores/dots)"
  },
  "examples": [
    {
      "my-custom-skill": "security",
      "niche-tool-v2": "my-custom-category"
    }
  ]
}
```

**Constraints:**
- Keys: lowercased skill folder names as they appear on disk (after `_` → `-` normalization)
- Values: category strings matching `[a-z0-9][a-z0-9-]*[a-z0-9]` pattern
- File is a flat key-value object; no nesting

## CLI Interface

### `--batch` Flag

- **Flag**: `--batch`
- **Type**: Boolean (store_true)
- **Default**: `False`
- **Description**: Skip interactive prompts; use `_uncategorized` for unrecognized skills
- **Combinable with**: `--dry-run`, `--agent`, `--skill-dir`, `--vault-dir`
- **Behavior**: When set, `migrate_skills()` never calls `prompt_category()`; identical to v1.1.0 behavior

**Examples:**
```bash
# Interactive mode (default)
python setup.py

# Non-interactive (CI/automation)
python setup.py --batch

# Dry run with interactive prompts (shows what would happen, still prompts)
python setup.py --dry-run

# Dry run in batch mode (no prompts, shows categorization preview)
python setup.py --dry-run --batch
```

### Updated CLI Options Table

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `--agent {opencode,claude}` | choice | opencode | Target AI agent |
| `--skill-dir PATH` | path | (agent default) | Custom skills directory |
| `--vault-dir PATH` | path | (agent default) | Custom vault directory |
| `--batch` | flag | off | Skip interactive categorization prompts |
| `--dry-run` | flag | off | Preview changes without applying |
| `--version` | flag | — | Show version number |
| `--help` | flag | — | Show help message |

## Internal Module Interfaces

### `load_mappings(path: Path) -> dict[str, str]`

- **Purpose**: Load custom skill-to-category mappings from JSON file
- **Parameters**: `path` — absolute path to `.skillpointer-mappings.json`
- **Returns**: Dictionary of `{skill_name: category}`. Empty dict if file doesn't exist or is unreadable.
- **Side effects**: None. Does not modify filesystem.
- **Error handling**: Catches `json.JSONDecodeError`, `OSError`, `PermissionError`; prints warning; returns empty dict.

### `save_mappings(path: Path, mappings: dict[str, str]) -> None`

- **Purpose**: Atomically persist mappings to JSON file
- **Parameters**:
  - `path` — absolute path to `.skillpointer-mappings.json`
  - `mappings` — full dictionary to write (replaces file contents)
- **Returns**: None
- **Side effects**: Creates parent directories if missing; writes/overwrites file atomically
- **Atomicity**: Writes to `{path}.tmp` then `os.replace()` to final path
- **Error handling**: Catches `OSError`, `PermissionError`; prints warning; does not re-raise

### `prompt_category(skill_name: str, existing_categories: list[str], remaining_count: int) -> tuple[str | None, bool]`

- **Purpose**: Interactive terminal prompt for category assignment
- **Parameters**:
  - `skill_name` — name of the uncategorized skill folder
  - `existing_categories` — sorted list of all known categories (from heuristics + custom mappings values)
  - `remaining_count` — number of uncategorized skills remaining after this one
- **Returns**: Tuple of `(category, apply_to_all)`
  - `category`: assigned category string, or `None` if user skipped (pressed Enter)
  - `apply_to_all`: `True` if user wants to apply this category to all remaining uncategorized skills
- **Side effects**: Reads from stdin via `input()`
- **Input parsing**:
  - Integer string → index into `existing_categories` (1-based)
  - Non-empty non-integer string → sanitized as new category name
  - Empty string → `None` category (skip)
- **Re-prompting**: Loops on invalid integer input; does not loop on empty input

### `get_category_for_skill(skill_name: str, custom_mappings: dict[str, str] | None = None) -> str`

- **Purpose**: Determine category for a skill (extended with mapping support)
- **Parameters**:
  - `skill_name` — skill folder name
  - `custom_mappings` — optional dict of `{lowercase_skill_name: category}` to check before heuristics
- **Returns**: Category string, or `"_uncategorized"` if no match
- **Resolution order**:
  1. `custom_mappings` lookup (if provided and key exists)
  2. Existing heuristic logic (exact match, then substring match)
  3. Fallthrough to `"_uncategorized"`
- **Backward compatibility**: `custom_mappings=None` produces identical behavior to v1.1.0

### `sanitize_category_name(name: str) -> str`

- **Purpose**: Sanitize user-supplied category names
- **Parameters**: `name` — raw user input string
- **Returns**: Lowercased, stripped of `..`, `/`, `\`, spaces replaced with dashes, collapsed consecutive dashes, trimmed leading/trailing dashes/dots
- **Constraints**: Result matches `[a-z0-9][a-z0-9-]*[a-z0-9]` or is empty (caller should reject empty)
- **Side effects**: None

### Modified `Config` Dataclass

```python
@dataclass
class Config:
    agent_name: str = "OpenCode"
    active_skills_dir: Path = field(default_factory=...)
    hidden_library_dir: Path = field(default_factory=...)
    dry_run: bool = False
    batch_mode: bool = False                          # NEW
    mappings_file: Path = field(default_factory=...)   # NEW: hidden_library_dir / ".skillpointer-mappings.json"
    custom_mappings: dict[str, str] = field(default_factory=dict)  # NEW
```

**Derived field**: `mappings_file` defaults to `hidden_library_dir / ".skillpointer-mappings.json"`. When `hidden_library_dir` changes (via `--vault-dir` or `--agent`), `mappings_file` follows.

### Modified `migrate_skills(config: Config) -> dict[str, int]`

- **Purpose**: Extended with pre-pass counting and interactive prompting
- **Parameters**: Same as v1.1.0
- **Returns**: Same as v1.1.0 — `dict[str, int]` mapping category names to skill counts
- **New behavior**:
  - Pre-pass: iterate all skill folders to count uncategorized (using `get_category_for_skill` with `custom_mappings`)
  - Main loop: when category is `"_uncategorized"`:
    - If `config.batch_mode`: use `"_uncategorized"` as before
    - Else: call `prompt_category()` with skill name, existing categories, and remaining count
    - If user provides category: update `config.custom_mappings`, call `save_mappings()`
    - If `apply_to_all=True`: set internal `batch_apply_category` and `batch_apply_remaining` count
    - If `batch_apply_category` is set: use that category without prompting, decrement counter
- **Existing categories list**: union of `DOMAIN_HEURISTICS.keys()` and `config.custom_mappings.values()`

## Event Contracts

No events. This is a synchronous CLI tool with no event system.

## External Service Contracts

No external services. All I/O is local filesystem and stdin/stdout.

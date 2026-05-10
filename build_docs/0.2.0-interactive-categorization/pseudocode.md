# Pseudocode: Interactive Categorization for Uncategorized Skills

## Overview

Covers the interactive categorization flow within `migrate_skills()`, the prompt algorithm, mapping persistence, and category name sanitization.

## Core Algorithms

### `sanitize_category_name(name: str) -> str`

**Purpose**: Sanitize user-supplied category names to match existing convention.

**Input**: Raw string from user input (e.g., `"  My New Category!  "`)

**Output**: Sanitized string (e.g., `"my-new-category"`)

```
FUNCTION sanitize_category_name(name: str) -> str:
    # Lowercase
    result = name.strip().lower()

    # Remove path traversal characters
    result = result.replace("..", "")
    result = result.replace("/", "")
    result = result.replace("\\", "")

    # Normalize separators
    result = result.replace(" ", "-")
    result = result.replace("_", "-")

    # Collapse consecutive dashes
    WHILE "--" in result:
        result = result.replace("--", "-")

    # Strip leading/trailing dashes and dots
    result = result.strip("-.")
    
    # Minimum length guard: if empty after sanitization, return empty
    RETURN result
```

**Complexity**: O(n) where n = length of input string.

### `prompt_category(skill_name, existing_categories, remaining_count) -> (category | None, apply_to_all)`

**Purpose**: Display interactive prompt and parse user input.

**Input**:
- `skill_name: str` — uncategorized skill folder name
- `existing_categories: list[str]` — sorted list of known categories
- `remaining_count: int` — uncategorized skills remaining after this one

**Output**: `(category: str | None, apply_to_all: bool)`

```
FUNCTION prompt_category(skill_name, existing_categories, remaining_count):
    # Display header
    PRINT warning color: "  ⚠ Could not categorize: \"{skill_name}\""
    PRINT newline

    # Display existing categories in numbered grid (4 per row)
    PRINT "  Existing categories:"
    FOR i, cat IN enumerate(existing_categories, start=1):
        PRINT f"    [{i}] {cat}"
        IF i % 4 == 0:
            PRINT newline

    PRINT newline
    PRINT "  Enter number, new category name, or press Enter to skip → "

    # Input loop (only re-loops on invalid number)
    WHILE True:
        raw_input = READ stdin input (strip whitespace)

        # Empty input → skip
        IF raw_input == "":
            RETURN (None, False)

        # Try integer parse
        IF raw_input is digit string:
            index = int(raw_input) - 1  # convert to 0-based
            IF 0 <= index < len(existing_categories):
                category = existing_categories[index]
                
                # Ask about "apply to all" if remaining > 0
                IF remaining_count > 0:
                    PRINT f"  Apply \"{category}\" to all {remaining_count} remaining uncategorized skills? [y/N] → "
                    apply_input = READ stdin input (strip, lowercase)
                    apply_to_all = (apply_input == "y" or apply_input == "yes")
                ELSE:
                    apply_to_all = False
                
                RETURN (category, apply_to_all)
            ELSE:
                PRINT "  Invalid selection. Try again → "
                CONTINUE loop

        # Non-integer, non-empty → new category
        sanitized = sanitize_category_name(raw_input)
        IF sanitized == "":
            PRINT "  Invalid category name. Try again → "
            CONTINUE loop
        
        category = sanitized

        # Ask about "apply to all" if remaining > 0
        IF remaining_count > 0:
            PRINT f"  Apply \"{category}\" to all {remaining_count} remaining uncategorized skills? [y/N] → "
            apply_input = READ stdin input (strip, lowercase)
            apply_to_all = (apply_input == "y" or apply_input == "yes")
        ELSE:
            apply_to_all = False

        RETURN (category, apply_to_all)
```

**Complexity**: O(1) per prompt call. Re-loop only on invalid integer input.

### `load_mappings(path: Path) -> dict[str, str]`

**Purpose**: Load persisted mappings from disk.

**Input**: `path` — filesystem path to JSON file

**Output**: `dict[str, str]` mapping skill names to categories

```
FUNCTION load_mappings(path: Path) -> dict[str, str]:
    IF path does not exist:
        RETURN empty dict
    
    TRY:
        content = READ file at path as UTF-8 text
        mappings = PARSE json content as dict
        VALIDATE all keys are strings, all values are strings
        RETURN mappings
    CATCH json.JSONDecodeError:
        PRINT warning: "Mappings file corrupt, starting fresh"
        RETURN empty dict
    CATCH OSError, PermissionError:
        PRINT warning: "Cannot read mappings file"
        RETURN empty dict
```

### `save_mappings(path: Path, mappings: dict[str, str]) -> None`

**Purpose**: Atomically write mappings to disk.

**Input**: `path` and full mappings dict

```
FUNCTION save_mappings(path: Path, mappings: dict[str, str]) -> None:
    TRY:
        # Ensure parent directory exists
        path.parent.mkdir(parents=True, exist_ok=True)
        
        # Atomic write: temp file then rename
        temp_path = path.with_suffix(".json.tmp")
        WRITE json.dumps(mappings, indent=2) to temp_path as UTF-8
        os.replace(temp_path, path)  # atomic on POSIX
    CATCH OSError, PermissionError as e:
        PRINT warning: f"Could not save mappings: {e}"
        # Do not re-raise — migration continues
```

### `get_category_for_skill(skill_name, custom_mappings=None) -> str`

**Purpose**: Extended categorization with mapping override.

**Input**: skill name string, optional mappings dict

**Output**: category string or `"_uncategorized"`

```
FUNCTION get_category_for_skill(skill_name, custom_mappings=None) -> str:
    # Normalize name for lookup
    IF skill_name starts/ends with quotes:
        name_lower = skill_name[1:-1].strip().lower().replace("_", "-").replace(" ", "-")
    ELSE:
        name_lower = skill_name.lower().replace("_", "-")
    
    # NEW: Check custom mappings first
    IF custom_mappings is not None AND name_lower in custom_mappings:
        RETURN custom_mappings[name_lower]
    
    # Existing logic unchanged below...
    # [PR special case, exact match, substring match]
    # ...
    
    RETURN "_uncategorized"
```

## Data Flow

### Interactive Categorization Flow

**Trigger**: `migrate_skills()` encounters a skill with `"_uncategorized"` category.

**Steps**:

```
migrate_skills(config):
    # ---- PHASE 0: Load mappings ----
    config.custom_mappings = load_mappings(config.mappings_file)
    
    # ---- PHASE 1: Pre-pass — count uncategorized ----
    folders = list(active_skills_dir.iterdir())
    uncategorized_folders = []
    FOR folder in folders:
        IF not folder.is_dir(): SKIP
        IF folder.name ends with "-category-pointer": SKIP
        IF folder is empty: SKIP
        IF get_category_for_skill(folder.name, config.custom_mappings) == "_uncategorized":
            uncategorized_folders.append(folder.name)
    
    remaining_uncategorized = len(uncategorized_folders)
    batch_apply_category = None
    batch_apply_remaining = 0
    
    # ---- PHASE 2: Main migration loop ----
    category_counts = {}
    FOR folder in folders:
        IF not folder.is_dir(): SKIP
        IF folder.name ends with "-category-pointer": SKIP
        IF folder is empty: SKIP
        
        category = get_category_for_skill(folder.name, config.custom_mappings)
        
        IF category == "_uncategorized" AND NOT config.batch_mode:
            # Check if batch-apply is active from previous prompt
            IF batch_apply_category is not None AND batch_apply_remaining > 0:
                category = batch_apply_category
                config.custom_mappings[folder.name.lower().replace("_", "-")] = category
                batch_apply_remaining -= 1
                IF batch_apply_remaining == 0:
                    save_mappings(config.mappings_file, config.custom_mappings)
            ELSE:
                # Interactive prompt
                remaining_uncategorized -= 1
                existing_categories = SORTED UNIQUE of:
                    DOMAIN_HEURISTICS.keys() + config.custom_mappings.values()
                
                category, apply_to_all = prompt_category(
                    folder.name,
                    existing_categories,
                    remaining_uncategorized
                )
                
                IF category is not None:
                    config.custom_mappings[folder.name.lower().replace("_", "-")] = category
                    
                    IF apply_to_all AND remaining_uncategorized > 0:
                        # Pre-assign all remaining uncategorized to this category
                        FOR uncategorized_name in uncategorized_folders:
                            IF uncategorized_name == folder.name: CONTINUE
                            key = uncategorized_name.lower().replace("_", "-")
                            IF key not in config.custom_mappings:
                                config.custom_mappings[key] = category
                        
                        batch_apply_category = category
                        batch_apply_remaining = remaining_uncategorized
                    
                    save_mappings(config.mappings_file, config.custom_mappings)
                ELSE:
                    category = "_uncategorized"
        
        # Continue with existing migration logic...
        move folder to hidden_library_dir / category / folder.name
        category_counts[category] += 1
```

**Output**: Skills migrated with user-assigned categories; mappings persisted to JSON.

## State Management

### Mappings State

**States**:
- `Empty` → first run, no mappings file exists → all skills go through heuristics + prompts
- `Partial` → some skills mapped, file exists → mapped skills skip prompts; unmapped still prompt
- `Complete` → all uncategorized skills have mappings → no prompts on re-run

**Lifecycle**:
- Created: first `save_mappings()` call during interactive categorization
- Updated: after each prompt response (incremental saves)
- Read: once at startup in `main()` via `load_mappings()`

### Batch-Apply State (in-memory only)

**States**:
- `Inactive` → `batch_apply_category = None` → prompt each uncategorized skill individually
- `Active` → `batch_apply_category = "some-cat"`, `batch_apply_remaining = N` → auto-assign without prompting until counter reaches 0

**Lifecycle**:
- Activated: when user answers "yes" to "apply to all" prompt
- Deactivated: when `batch_apply_remaining` reaches 0 (last auto-assigned skill triggers final `save_mappings()`)
- Never persisted: this is transient state within a single `migrate_skills()` call

## Error Flows

### Mappings File Corruption

**Detection**: `json.JSONDecodeError` in `load_mappings()`

**Propagation**: Caught internally; warning printed to stderr

**Recovery**: Return empty dict; user gets re-prompted for all skills; new mappings file overwrites corrupt one on next save

### Non-TTY Without `--batch`

**Detection**: `sys.stdin.isatty()` returns `False` at start of `migrate_skills()` when `batch_mode` is `False`

**Propagation**: Print error message and exit 1 (before any file moves)

**Recovery**: User re-runs with `--batch` flag

### User Provides Empty/Invalid Category Name

**Detection**: `sanitize_category_name()` returns empty string

**Propagation**: `prompt_category()` re-loops with "Invalid category name" message

**Recovery**: User re-enters valid name or presses Enter to skip

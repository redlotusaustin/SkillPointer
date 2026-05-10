# RFC: Interactive Categorization for Uncategorized Skills

## Summary

Replace the silent `_uncategorized` dump in `migrate_skills()` with an interactive prompt that asks the user to assign a category. Persist custom mappings to a JSON file for idempotent re-runs. Add `--batch` flag to preserve non-interactive behavior.

## Motivation

The current heuristic engine covers ~500 keywords across 34 categories but cannot match every possible skill name. Users with custom or niche skills get a generic `_uncategorized` bucket with no way to fix it during setup. Adding interactive prompting at the point of categorization gives users control without changing the heuristic engine or requiring config files.

Alternatives considered:
- **AI-powered auto-categorization**: Adds a dependency on an LLM API; contradicts the zero-dependency philosophy
- **Config file for custom mappings**: Requires pre-creation; users don't know which skills will be uncategorized until they run the tool
- **Post-hoc reorganization command**: Extra CLI surface; adds complexity without solving the root problem
- **Rejected**: All of the above. Interactive prompting at categorization time is the simplest, most discoverable approach.

## Design

### Architecture Overview

```
main()
  ├─ load_mappings()  →  config.custom_mappings
  ├─ migrate_skills(config)
  │    ├─ Pre-pass: count uncategorized skills
  │    ├─ For each skill folder:
  │    │    ├─ get_category_for_skill(name, custom_mappings)
  │    │    ├─ If "_uncategorized" AND NOT batch_mode:
  │    │    │    ├─ prompt_category(skill_name, existing_cats, remaining_count)
  │    │    │    │    → (category | None, apply_to_all)
  │    │    │    ├─ If apply_to_all:
  │    │    │    │    ├─ Save all remaining to mappings
  │    │    │    │    └─ Set batch_apply_category for rest of loop
  │    │    │    └─ Else: save single mapping
  │    │    └─ Move skill to category dir
  │    └─ save_mappings() after each prompt response
  └─ generate_pointers(config)
```

### Component Design

#### `load_mappings(path: Path) -> dict[str, str]`
- **Purpose**: Load persisted skill-to-category mappings from disk
- **Responsibilities**: Read JSON file; return empty dict if file missing or malformed
- **Interfaces**: Returns `dict[str, str]` where keys are lowercased skill names, values are category strings

#### `save_mappings(path: Path, mappings: dict[str, str]) -> None`
- **Purpose**: Atomically write mappings to disk
- **Responsibilities**: Write to temp file, then rename (atomic on POSIX); create parent dirs if needed
- **Interfaces**: Takes path and full mappings dict; no return value

#### `prompt_category(skill_name, existing_categories, remaining_count) -> tuple[str | None, bool]`
- **Purpose**: Interactive terminal prompt for category selection
- **Responsibilities**: Display skill name, numbered list of existing categories, accept user input
- **Interfaces**: Returns `(category, apply_to_all)` — category is `None` if user skips
- **Input parsing**:
  - Integer → index into `existing_categories` list
  - Non-empty string → new custom category name (sanitized: lowercase, dashes)
  - Empty string → skip (return `None`)

#### Modified `get_category_for_skill(skill_name, custom_mappings=None)`
- **Purpose**: Extended to check custom mappings before heuristic engine
- **Responsibilities**: Return mapping value if found; otherwise fall through to existing heuristic logic
- **Interfaces**: New optional `custom_mappings` parameter (default `None` for backward compatibility)

#### Modified `migrate_skills(config)`
- **Purpose**: Extended with pre-pass counting and interactive prompting
- **Responsibilities**: Count uncategorized upfront; prompt during iteration; handle "apply to all"
- **New behavior**:
  - Pre-pass iterates folders to count uncategorized
  - During main loop, tracks `remaining_uncategorized` counter
  - When `_uncategorized` detected in non-batch mode: call `prompt_category()`
  - If `apply_to_all=True`: set `batch_apply_category` and `batch_apply_remaining` for the rest of the loop
  - After each user response: call `save_mappings()` with updated dict

#### Modified `Config` dataclass
- **Purpose**: Extended with new configuration fields
- **New fields**:
  - `batch_mode: bool = False`
  - `mappings_file: Path` (derived from `hidden_library_dir / ".skillpointer-mappings.json"`)
  - `custom_mappings: dict[str, str] = field(default_factory=dict)`

### Data Model

#### Mappings File (`.skillpointer-mappings.json`)
```json
{
  "my-custom-skill": "security",
  "niche-tool-v2": "my-custom-category",
  "xyz-abc-123": "automation"
}
```

- Keys: skill folder names, lowercased, dashes
- Values: category strings (existing or custom)
- File location: `{hidden_library_dir}/.skillpointer-mappings.json`
- Dotted prefix (`.skillpointer-`) ensures it's hidden from directory listings

### Key Design Decisions

| Decision | Choice | Rationale | Alternatives Rejected |
|----------|--------|-----------|----------------------|
| Prompt timing | During `migrate_skills()` iteration | User sees context of what's being moved; natural flow | Pre-categorize all then move: adds a separate phase, harder to follow |
| Mapping persistence | JSON file in vault dir | Same filesystem, no new config paths, survives re-runs | SQLite: overkill for flat key-value; env vars: not persistent; YAML: extra dependency |
| Atomic writes | Write to temp file + `os.replace()` | Prevents corruption on crash/interruption | Direct write: leaves partial file if process dies |
| Mapping priority | Mappings override heuristics | User explicitly chose; their intent should win | Heuristics first: user can't correct wrong auto-categorization |
| Category sanitization | Lowercase, replace spaces/underscores with dashes | Matches existing category naming convention in `DOMAIN_HEURISTICS` | Preserve user input: inconsistent with existing categories |
| "Apply to all" scope | Only uncategorized skills remaining in current run | Simple mental model; doesn't affect already-categorized skills | Apply to ALL remaining skills: surprising, could override correct heuristic matches |
| Pre-pass for counting | Separate iteration before main migration loop | Clean separation; accurate count of uncategorized | Inline counting: would need to look ahead or maintain state awkwardly |

### Security Architecture

- **Input validation**: User-supplied category names sanitized to `lowercase + dashes`. No shell injection risk — names are used as directory names via `Path()`, not passed to shell.
- **Path traversal**: Sanitized category names strip `..`, `/`, and `\` characters before use as directory names.
- **File permissions**: Mappings file created with default umask (0644 typical). No secrets stored — only skill names and categories.

### Performance Architecture

- **Pre-pass overhead**: One additional iteration over skill directories before migration. Cost: O(n) stat calls where n = number of skill folders. Negligible (< 50ms for 2000 skills).
- **Mapping file I/O**: Loaded once at startup. Saved after each prompt response (typically 1-5 writes per run). File is small (< 10KB for hundreds of mappings).
- **No regression in `--batch` mode**: Pre-pass still runs but `prompt_category()` is never called; mapping load is the only overhead.

## Error Handling Strategy

| Error Category | Detection | Propagation | Recovery |
|----------------|-----------|-------------|----------|
| Mappings file corrupt/unreadable JSON | `json.JSONDecodeError` in `load_mappings()` | Caught internally; logged as warning | Return empty dict; proceed with heuristics only |
| Mappings file write failure | `OSError` in `save_mappings()` | Caught in `migrate_skills()`; warning printed | Continue migration; mappings lost for this run |
| Non-TTY stdin (no `--batch`) | `EOFError` / `tty` check at startup | Detected before prompts | Print message: "Non-interactive terminal detected. Use --batch or run in a terminal."; exit 1 |
| User enters invalid number | String-to-int parsing in `prompt_category()` | Caught; re-prompt | Show "Invalid selection" and re-prompt (loop) |
| Category name with path separators | Sanitization in `prompt_category()` | Caught; strip characters | Show warning about stripped characters; proceed with sanitized name |

## Migration Strategy

Not applicable — additive feature. Existing behavior is preserved when `--batch` is used or in non-interactive environments.

## Risks and Mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| Users confused by sudden prompts | Medium | Low | Clear prompt text with instructions; `--batch` escape hatch |
| Mappings file grows unbounded | Low | Low | File is tiny (< 10KB per 100 mappings); no pruning needed |
| Pre-pass doubles directory scan time | Low | Low | O(n) stat calls; measured at < 50ms for 2000 skills |
| Broken pipe in CI without `--batch` | Medium | Medium | Detect non-TTY at startup; print actionable error message |
| User creates category conflicting with heuristic | Low | Low | No conflict — mapping overrides heuristic, which is intentional (US-6) |

## Open Questions

- [resolved] "Apply to all" scope — confirmed: only remaining uncategorized skills
- [open] Should `--mappings-file` flag be added for custom mapping file location, or always derive from `--vault-dir`?
- [open] Should there be a `--reset-mappings` flag to clear the mappings file?

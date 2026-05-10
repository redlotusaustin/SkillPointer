# Product Requirements Document: Interactive Categorization for Uncategorized Skills

## Overview

Currently, when SkillPointer encounters a skill name that doesn't match any keyword heuristic, it silently dumps the skill into `_uncategorized-category-pointer/`. This feature replaces that silent dump with an interactive prompt that asks the user to assign a category — either an existing one or a new one — and persists the choice for future runs. A `--batch` flag preserves the old silent behavior for CI/automation.

## Problem Statement

Users installing large skill libraries often have niche or custom-named skills that don't match SkillPointer's ~500 keyword heuristics. These skills end up in a generic `_uncategorized` bucket, forcing users to manually inspect and reorganize after setup. The user must then re-run the tool or manually move files — a poor experience that undermines the "zero-config" goal.

## Goals

- Prompt the user to categorize every unrecognized skill during `migrate_skills()`
- Allow choosing an existing category (from heuristics + previously created custom categories) or creating a new one
- Persist custom mappings to a JSON file so re-runs skip re-prompting
- Provide an "apply to all remaining" shortcut when multiple skills are uncategorized
- Preserve non-interactive behavior via `--batch` flag for CI/automation

## Non-Goals

- Automatic or AI-powered categorization of unrecognized skills
- Modifying the existing keyword heuristic engine (`DOMAIN_HEURISTICS`)
- Editing or deleting previously saved mappings from the CLI (users can edit the JSON file directly)
- Category renaming or merging of existing categories

## Requirements

### Functional Requirements

| ID | Requirement | Priority | Acceptance Criteria |
|----|-------------|----------|---------------------|
| FR-1 | Prompt user when a skill has no heuristic match | must | Terminal shows skill name, lists existing categories, accepts input |
| FR-2 | User can select an existing category by number | must | Entering a valid number assigns the skill to that category |
| FR-3 | User can type a new category name | must | New category is created in the vault; future prompts list it |
| FR-4 | User can skip categorization (press Enter) | must | Skill falls back to `_uncategorized` as before |
| FR-5 | "Apply to all remaining" option | must | When multiple uncategorized remain, user can apply same category to all |
| FR-6 | Persist mappings to JSON file | must | `~/.opencode-skill-libraries/.skillpointer-mappings.json` created/updated |
| FR-7 | Load mappings on startup | must | Previously mapped skills auto-categorized without re-prompting |
| FR-8 | `--batch` flag skips all prompts | must | `--batch` uses `_uncategorized` for all unrecognized skills |
| FR-9 | Custom mappings override heuristics | should | If a skill is manually mapped to a different category, mapping wins |
| FR-10 | Mappings shared across agents | could | Same mappings file location regardless of `--agent` choice |

### Non-Functional Requirements

| ID | Requirement | Priority | Target |
|----|-------------|----------|--------|
| NFR-1 | No performance regression for `--batch` mode | must | Same runtime as v1.1.0 when `--batch` is set |
| NFR-2 | Atomic mapping file writes | must | No corruption on crash/interruption during write |
| NFR-3 | Backward compatible | must | Existing `--dry-run`, `--agent`, `--skill-dir`, `--vault-dir` work unchanged |
| NFR-4 | Graceful stdin handling | must | Works in terminals; `--batch` for piped/non-TTY environments |

## User Stories

| ID | As a... | I want to... | So that... | Priority |
|----|---------|-------------|------------|----------|
| US-1 | Developer | Be prompted when a skill can't be categorized | I can assign it to the right category instead of digging through `_uncategorized` | must |
| US-2 | Developer | Choose from existing categories or create new ones | I can organize skills however makes sense for my workflow | must |
| US-3 | Developer | Apply one category to all remaining uncategorized skills | I don't have to answer the same prompt 20 times | must |
| US-4 | CI Pipeline | Run with `--batch` flag | The tool works non-interactively in automation | must |
| US-5 | Developer | Re-run setup without re-answering prompts | My previous categorization choices are remembered | must |
| US-6 | Developer | Override a heuristic mapping | A skill that matched wrong can be corrected permanently | should |

## Success Criteria

- All uncategorized skills receive a prompt in interactive mode
- Custom mappings persist across `setup.py` re-runs
- `--batch` mode produces identical output to v1.1.0
- `--dry-run --batch` shows which skills would be uncategorized (no prompts)
- `--dry-run` (without `--batch`) shows prompts but doesn't move files or save mappings
- Existing tests continue to pass; new tests cover all new paths

## Design Documents

| Document | Status | Notes |
|----------|--------|-------|
| PRD.md | Complete | This document |
| RFC.md | Complete | Architecture, component design, key decisions |
| contract.md | Complete | CLI interface, mappings schema, function signatures |
| pseudocode.md | Complete | Categorization flow, prompt algorithm, persistence |
| tests.md | Complete | Unit, integration, and edge case test scenarios |

## Dependencies

- None (zero-dependency project; only stdlib `json` module added)

## Open Questions

- [resolved] "Apply to all" — confirmed: yes, ask after first uncategorized skill if remaining > 0
- [open] Should mappings file location be configurable via `--mappings-file` flag, or always derived from `--vault-dir`?

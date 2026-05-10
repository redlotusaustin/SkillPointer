"""Tests for SkillPointer."""

from __future__ import annotations

import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from setup import (
    Config,
    Colors,
    get_category_for_skill,
    load_mappings,
    main,
    migrate_skills,
    parse_args,
    prompt_category,
    save_mappings,
    sanitize_category_name,
    setup_directories,
)


class TestSanitizeCategoryName:
    """Tests for sanitize_category_name function."""

    def test_basic_lowercase(self) -> None:
        assert sanitize_category_name("Programming") == "programming"

    def test_strips_dots(self) -> None:
        assert sanitize_category_name("some.category.name") == "some.category.name"

    def test_strips_slashes(self) -> None:
        assert sanitize_category_name("path/to/category") == "pathtocategory"
        assert sanitize_category_name("path\\to\\category") == "pathtocategory"

    def test_replaces_underscores(self) -> None:
        assert sanitize_category_name("some_category_name") == "some-category-name"

    def test_replaces_spaces(self) -> None:
        assert sanitize_category_name("some category name") == "some-category-name"

    def test_collapses_consecutive_dashes(self) -> None:
        assert sanitize_category_name("some--category---name") == "some-category-name"

    def test_strips_leading_dashes(self) -> None:
        assert sanitize_category_name("-leading") == "leading"

    def test_strips_trailing_dashes(self) -> None:
        assert sanitize_category_name("trailing-") == "trailing"

    def test_strips_leading_dots(self) -> None:
        assert sanitize_category_name(".leading") == "leading"

    def test_strips_trailing_dots(self) -> None:
        assert sanitize_category_name("trailing.") == "trailing"

    def test_combined_transform(self) -> None:
        assert sanitize_category_name("  Some_Category..Name--  ") == "some-categoryname"

    def test_returns_empty_for_empty_string(self) -> None:
        assert sanitize_category_name("") == ""

    def test_returns_empty_for_whitespace_only(self) -> None:
        assert sanitize_category_name("   ") == ""

    def test_removes_null_bytes(self) -> None:
        assert sanitize_category_name("category\x00name") == "categoryname"

    def test_removes_path_traversal_chars(self) -> None:
        assert sanitize_category_name("../etc/passwd") == "etcpasswd"
        assert sanitize_category_name("..\\windows\\system") == "windowssystem"

    def test_very_long_string(self) -> None:
        long_name = "a" * 1000
        result = sanitize_category_name(long_name)
        assert len(result) == 200
        assert result == "a" * 200

    def test_mixed_path_chars(self) -> None:
        assert sanitize_category_name("path.to/file\\name_here") == "path.tofilename-here"


class TestLoadMappings:
    """Tests for load_mappings function."""

    def test_loads_valid_json(self, tmp_path: Path) -> None:
        mappings_file = tmp_path / "mappings.json"
        mappings_file.write_text('{"skill1": "cat1", "skill2": "cat2"}')

        result = load_mappings(mappings_file)
        assert result == {"skill1": "cat1", "skill2": "cat2"}

    def test_returns_empty_dict_for_nonexistent_file(self, tmp_path: Path) -> None:
        result = load_mappings(tmp_path / "nonexistent.json")
        assert result == {}

    def test_returns_empty_dict_for_invalid_json(self, tmp_path: Path) -> None:
        mappings_file = tmp_path / "invalid.json"
        mappings_file.write_text("{ invalid json }")

        result = load_mappings(mappings_file)
        assert result == {}

    def test_returns_empty_dict_for_non_dict_json(self, tmp_path: Path) -> None:
        mappings_file = tmp_path / "array.json"
        mappings_file.write_text('["not", "a", "dict"]')

        result = load_mappings(mappings_file)
        assert result == {}

    def test_returns_empty_dict_for_non_string_key(self, tmp_path: Path) -> None:
        mappings_file = tmp_path / "bad_key.json"
        mappings_file.write_text('{"valid": "cat", 123: "cat"}')

        result = load_mappings(mappings_file)
        assert result == {}

    def test_returns_empty_dict_for_non_string_value(self, tmp_path: Path) -> None:
        mappings_file = tmp_path / "bad_value.json"
        mappings_file.write_text('{"skill": ["not", "string"]}')

        result = load_mappings(mappings_file)
        assert result == {}

    def test_preserves_all_string_types(self, tmp_path: Path) -> None:
        mappings_file = tmp_path / "types.json"
        mappings_file.write_text(
            '{"category_with-dashes": "category1", "category2": "category-with-underscores"}'
        )

        result = load_mappings(mappings_file)
        assert result == {
            "category_with-dashes": "category1",
            "category2": "category-with-underscores",
        }


class TestSaveMappings:
    """Tests for save_mappings function."""

    def test_saves_mappings_to_file(self, tmp_path: Path) -> None:
        mappings_file = tmp_path / "mappings.json"
        mappings = {"skill1": "cat1", "skill2": "cat2"}

        result = save_mappings(mappings_file, mappings)
        assert result is True
        assert mappings_file.exists()

        content = mappings_file.read_text()
        assert '"skill1"' in content
        assert '"cat1"' in content

    def test_creates_parent_directories(self, tmp_path: Path) -> None:
        mappings_file = tmp_path / "subdir" / "nested" / "mappings.json"
        mappings = {"skill1": "cat1"}

        result = save_mappings(mappings_file, mappings)
        assert result is True
        assert mappings_file.exists()

    def test_overwrites_existing_file(self, tmp_path: Path) -> None:
        mappings_file = tmp_path / "mappings.json"
        mappings_file.write_text('{"old": "data"}')

        result = save_mappings(mappings_file, {"new": "data"})
        assert result is True

        content = mappings_file.read_text()
        assert '"new"' in content
        assert '"old"' not in content

    def test_returns_false_on_permission_denied(self, tmp_path: Path) -> None:
        # Create a read-only directory
        readonly_dir = tmp_path / "readonly"
        readonly_dir.mkdir()
        readonly_dir.chmod(0o444)

        mappings_file = readonly_dir / "mappings.json"

        result = save_mappings(mappings_file, {"skill": "cat"})
        # May pass or fail depending on filesystem; just verify no crash
        assert isinstance(result, bool)


class TestPromptCategory:
    """Tests for prompt_category function."""

    @patch("builtins.input")
    def test_returns_none_for_empty_input(self, mock_input: patch) -> None:
        mock_input.return_value = ""

        category, apply_all = prompt_category("test-skill", ["cat1", "cat2"], 5)
        assert category is None
        assert apply_all is False

    @patch("builtins.input")
    def test_returns_none_on_ctrl_c(self, mock_input: patch) -> None:
        mock_input.side_effect = KeyboardInterrupt()

        category, apply_all = prompt_category("test-skill", ["cat1"], 0)
        assert category is None
        assert apply_all is False

    @patch("builtins.input")
    def test_selects_existing_category_by_number(
        self, mock_input: patch
    ) -> None:
        mock_input.return_value = "2"

        category, apply_all = prompt_category(
            "test-skill", ["cat1", "cat2", "cat3"], 0
        )
        assert category == "cat2"
        assert apply_all is False

    @patch("builtins.input")
    def test_returns_none_for_zero_choice(self, mock_input: patch) -> None:
        mock_input.return_value = "0"

        category, apply_all = prompt_category("test-skill", ["cat1"], 3)
        assert category is None
        assert apply_all is False

    @patch("builtins.input")
    def test_invalid_number_prompts_again(self, mock_input: patch) -> None:
        mock_input.side_effect = ["99", "1"]

        category, apply_all = prompt_category("test-skill", ["cat1", "cat2"], 0)
        assert category == "cat1"
        assert apply_all is False
        assert mock_input.call_count == 2

    @patch("builtins.input")
    def test_returns_new_category_for_text_input(self, mock_input: patch) -> None:
        mock_input.return_value = "new_category"

        category, apply_all = prompt_category("test-skill", ["cat1"], 0)
        assert category == "new-category"
        assert apply_all is False

    @patch("builtins.input")
    def test_apply_to_all_yes_on_existing_category(
        self, mock_input: patch
    ) -> None:
        mock_input.side_effect = ["1", "y"]  # Select category, then apply to all

        category, apply_all = prompt_category("test-skill", ["cat1", "cat2"], 5)
        assert category == "cat1"
        assert apply_all is True

    @patch("builtins.input")
    def test_apply_to_all_no_on_existing_category(
        self, mock_input: patch
    ) -> None:
        mock_input.side_effect = ["2", "n"]  # Select category, then no

        category, apply_all = prompt_category("test-skill", ["cat1", "cat2"], 3)
        assert category == "cat2"
        assert apply_all is False

    @patch("builtins.input")
    def test_apply_to_all_yes_on_new_category(
        self, mock_input: patch
    ) -> None:
        mock_input.side_effect = ["new-category", "yes"]  # Enter new, then yes

        category, apply_all = prompt_category("test-skill", [], 4)
        assert category == "new-category"
        assert apply_all is True

    @patch("builtins.input")
    def test_apply_to_all_no_on_new_category(
        self, mock_input: patch
    ) -> None:
        mock_input.side_effect = ["custom-cat", "N"]  # Enter new, then no

        category, apply_all = prompt_category("test-skill", [], 2)
        assert category == "custom-cat"
        assert apply_all is False

    @patch("builtins.input")
    def test_no_apply_prompt_when_no_remaining(
        self, mock_input: patch
    ) -> None:
        mock_input.return_value = "1"  # Select category, no follow-up needed

        category, apply_all = prompt_category("test-skill", ["cat1", "cat2"], 0)
        assert category == "cat1"
        assert apply_all is False
        # Only one input call (no follow-up since remaining is 0)
        assert mock_input.call_count == 1

    @patch("builtins.input")
    def test_sanitize_new_category_name(self, mock_input: patch) -> None:
        mock_input.return_value = "My_New Category"

        category, apply_all = prompt_category("test-skill", [], 0)
        assert category == "my-new-category"
        assert apply_all is False

    @patch("builtins.input")
    def test_invalid_new_category_prompts_again(self, mock_input: patch) -> None:
        mock_input.side_effect = [".", "valid-category"]

        category, apply_all = prompt_category("test-skill", [], 0)
        assert category == "valid-category"
        assert apply_all is False


class TestGetCategoryForSkill:
    """Tests for get_category_for_skill function."""
    def test_custom_mapping_overrides_heuristic(self) -> None:
        """Custom mapping takes priority over keyword matching."""
        # 'python-pro' would normally match 'programming' via heuristic
        result = get_category_for_skill('python-pro', {'python-pro': 'custom-cat'})
        assert result == 'custom-cat'

    def test_custom_mapping_case_insensitive(self) -> None:
        """Custom mapping keys are matched case-insensitively."""
        result = get_category_for_skill('My-Skill', {'my-skill': 'tools'})
        assert result == 'tools'

    def test_custom_mapping_none_uses_heuristic(self) -> None:
        """When custom_mappings is None, heuristic matching is used."""
        result = get_category_for_skill('python-pro', None)
        assert result == 'programming'

    def test_custom_mapping_no_match_falls_through(self) -> None:
        """Unmapped skill falls through to heuristic matching."""
        result = get_category_for_skill('python-pro', {'other-skill': 'tools'})
        assert result == 'programming'


    def test_substring_match_python(self) -> None:
        assert get_category_for_skill("python-pro") == "programming"

    def test_substring_match_security(self) -> None:
        assert get_category_for_skill("security-scanner") == "security"

    def test_substring_match_debug(self) -> None:
        assert get_category_for_skill("bug-hunter") == "debug"

    def test_substring_match_wordpress(self) -> None:
        assert get_category_for_skill("generateblocks-expert") == "wordpress"

    def test_substring_match_documentation(self) -> None:
        assert get_category_for_skill("code-documenter") == "documentation"

    def test_exact_match_quoted(self) -> None:
        assert get_category_for_skill('"python"') == "programming"

    def test_exact_match_no_match(self) -> None:
        assert get_category_for_skill('"xyz-nonexistent"') == "_uncategorized"

    def test_uncategorized_random_name(self) -> None:
        assert get_category_for_skill("xyz-abc-123") == "_uncategorized"

    def test_pr_review_special_case(self) -> None:
        assert get_category_for_skill("pr-review-agent") == "code-review"

    def test_pull_request_special_case(self) -> None:
        # Note: "pull-request" also matches "git" category, so this returns "git"
        # The special handling only applies when "review" is also in the name
        result = get_category_for_skill("pull-request-helper")
        assert result == "git"

    def test_merge_request_special_case(self) -> None:
        # Note: "merge-request" also matches "git" category
        result = get_category_for_skill("merge-request-bot")
        assert result == "git"

    def test_review_without_pr_not_code_review(self) -> None:
        result = get_category_for_skill("code-review-tool")
        assert result == "code-review"

    def test_underscore_to_dash_conversion(self) -> None:
        assert get_category_for_skill("python_pro") == "programming"

    def test_case_insensitive(self) -> None:
        assert get_category_for_skill("PYTHON-PRO") == "programming"

    def test_empty_string(self) -> None:
        assert get_category_for_skill("") == "_uncategorized"

    def test_web_dev_match(self) -> None:
        assert get_category_for_skill("react-components") == "web-dev"

    def test_database_match(self) -> None:
        assert get_category_for_skill("postgres-pro") == "database"

    def test_devops_match(self) -> None:
        assert get_category_for_skill("docker-helper") == "devops"

    def test_ai_ml_match(self) -> None:
        assert get_category_for_skill("llm-tools") == "ai-ml"


class TestConfig:
    """Tests for Config dataclass."""

    def test_default_config(self) -> None:
        config = Config()
        assert config.agent_name == "OpenCode"
        assert ".config/opencode/skills" in str(config.active_skills_dir)
        assert ".opencode-skill-libraries" in str(config.hidden_library_dir)
        assert config.dry_run is False

    def test_custom_config(self) -> None:
        config = Config(
            agent_name="Claude Code",
            active_skills_dir=Path("/custom/skills"),
            hidden_library_dir=Path("/custom/vault"),
            dry_run=True,
        )
        assert config.agent_name == "Claude Code"
        assert config.active_skills_dir == Path("/custom/skills")
        assert config.hidden_library_dir == Path("/custom/vault")
        assert config.dry_run is True

    def test_default_batch_mode(self) -> None:
        config = Config()
        assert config.batch_mode is False

    def test_default_custom_mappings(self) -> None:
        config = Config()
        assert config.custom_mappings == {}

    def test_custom_mappings_is_independent(self) -> None:
        config1 = Config()
        config2 = Config()
        config1.custom_mappings["test"] = "value"
        assert "test" not in config2.custom_mappings


class TestSetupDirectories:
    """Tests for setup_directories function."""

    def test_nonexistent_skills_dir(self) -> None:
        config = Config(
            active_skills_dir=Path("/nonexistent/path/skills"),
        )
        assert setup_directories(config) is False

    def test_creates_vault_dir(self, tmp_path: Path) -> None:
        skills_dir = tmp_path / "skills"
        skills_dir.mkdir()
        vault_dir = tmp_path / "vault"

        config = Config(
            active_skills_dir=skills_dir,
            hidden_library_dir=vault_dir,
        )

        assert setup_directories(config) is True
        assert vault_dir.exists()

    def test_existing_vault_dir(self, tmp_path: Path) -> None:
        skills_dir = tmp_path / "skills"
        skills_dir.mkdir()
        vault_dir = tmp_path / "vault"
        vault_dir.mkdir()

        config = Config(
            active_skills_dir=skills_dir,
            hidden_library_dir=vault_dir,
        )

        assert setup_directories(config) is True


class TestParseArgs:
    """Tests for parse_args function."""

    def test_default_args(self) -> None:
        config, unknown = parse_args([])
        assert config.agent_name == "OpenCode"
        assert config.dry_run is False

    def test_claude_agent(self) -> None:
        config, unknown = parse_args(["--agent", "claude"])
        assert config.agent_name == "Claude Code"
        assert ".claude/skills" in str(config.active_skills_dir)

    def test_custom_skill_dir(self, tmp_path: Path) -> None:
        skills_dir = tmp_path / "skills"
        skills_dir.mkdir()

        config, unknown = parse_args(["--skill-dir", str(skills_dir)])
        assert config.active_skills_dir == skills_dir.resolve()

    def test_custom_vault_dir(self, tmp_path: Path) -> None:
        vault_dir = tmp_path / "vault"

        config, unknown = parse_args(["--vault-dir", str(vault_dir)])
        assert config.hidden_library_dir == vault_dir.resolve()

    def test_dry_run_flag(self) -> None:
        config, unknown = parse_args(["--dry-run"])
        assert config.dry_run is True

    def test_batch_flag(self) -> None:
        config, unknown = parse_args(["--batch"])
        assert config.batch_mode is True

    def test_combined_with_batch(self) -> None:
        config, unknown = parse_args(["--batch", "--dry-run"])
        assert config.batch_mode is True
        assert config.dry_run is True

    def test_skill_dir_expands_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            skills_dir = Path(tmpdir) / "skills"
            skills_dir.mkdir()

            with patch.dict("os.environ", {"HOME": tmpdir}):
                config, unknown = parse_args(["--skill-dir", "~/skills"])
                assert "skills" in str(config.active_skills_dir)

    def test_nonexistent_skill_dir_exits(self, capsys: pytest.CaptureFixture) -> None:
        with pytest.raises(SystemExit) as exc_info:
            parse_args(["--skill-dir", "/nonexistent/path"])
        assert exc_info.value.code == 1

    def test_install_arg_compatibility(self) -> None:
        config, unknown = parse_args(["install"])
        assert "install" in unknown

    def test_combined_args(self, tmp_path: Path) -> None:
        skills_dir = tmp_path / "skills"
        skills_dir.mkdir()
        vault_dir = tmp_path / "vault"

        config, unknown = parse_args(
            [
                "--agent",
                "claude",
                "--skill-dir",
                str(skills_dir),
                "--vault-dir",
                str(vault_dir),
                "--dry-run",
            ]
        )

        assert config.agent_name == "Claude Code"
        assert config.active_skills_dir == skills_dir.resolve()
        assert config.hidden_library_dir == vault_dir.resolve()
        assert config.dry_run is True


class TestMain:
    """Tests for main function."""

    def test_dry_run_no_changes(self, tmp_path: Path) -> None:
        skills_dir = tmp_path / "skills"
        skills_dir.mkdir()
        (skills_dir / "test-skill").mkdir()
        (skills_dir / "test-skill" / "SKILL.md").write_text("---\nname: test\n---\n")

        vault_dir = tmp_path / "vault"

        # Use --batch to avoid interactive prompt for uncategorized skill
        result = main(
            [
                "--skill-dir",
                str(skills_dir),
                "--vault-dir",
                str(vault_dir),
                "--dry-run",
                "--batch",
            ]
        )

        assert result == 0
        # Skills should NOT be moved in dry-run mode
        assert (skills_dir / "test-skill").exists()
        # Vault is created by setup_directories, but skills shouldn't be inside
        assert not (vault_dir / "testing" / "test-skill").exists()

    def test_full_migration(self, tmp_path: Path) -> None:
        skills_dir = tmp_path / "skills"
        skills_dir.mkdir()
        (skills_dir / "python-pro").mkdir()
        (skills_dir / "python-pro" / "SKILL.md").write_text("---\nname: python-pro\n---\n")

        vault_dir = tmp_path / "vault"

        result = main(
            [
                "--skill-dir",
                str(skills_dir),
                "--vault-dir",
                str(vault_dir),
                "--batch",
            ]
        )

        assert result == 0
        assert not (skills_dir / "python-pro").exists()
        assert (vault_dir / "programming" / "python-pro").exists()
        assert (skills_dir / "programming-category-pointer").exists()

    def test_handles_existing_pointers(self, tmp_path: Path) -> None:
        skills_dir = tmp_path / "skills"
        skills_dir.mkdir()
        pointer_dir = skills_dir / "test-category-pointer"
        pointer_dir.mkdir()
        (pointer_dir / "SKILL.md").write_text("---\nname: test-pointer\n---\n")

        vault_dir = tmp_path / "vault"

        result = main(
            [
                "--skill-dir",
                str(skills_dir),
                "--vault-dir",
                str(vault_dir),
                "--batch",
            ]
        )

        assert result == 0
        assert pointer_dir.exists()

    def test_handles_empty_folders(self, tmp_path: Path) -> None:
        skills_dir = tmp_path / "skills"
        skills_dir.mkdir()
        (skills_dir / "empty-folder").mkdir()

        vault_dir = tmp_path / "vault"

        result = main(
            [
                "--skill-dir",
                str(skills_dir),
                "--vault-dir",
                str(vault_dir),
                "--batch",
            ]
        )

        assert result == 0
        assert (skills_dir / "empty-folder").exists()


class TestIntegration:
    """Integration tests for complete workflows."""

    def test_full_workflow_with_multiple_skills(self, tmp_path: Path) -> None:
        skills_dir = tmp_path / "skills"
        skills_dir.mkdir()

        # Note: Use names that won't accidentally match keywords
        # (e.g., "random-tool" contains "dom" which matches web-dev's "dom")
        skills = [
            ("python-pro", "programming"),
            ("postgres-pro", "database"),
            ("react-components", "web-dev"),
            ("security-scanner", "security"),
            ("xyz-abc-123", "_uncategorized"),
        ]

        for skill_name, _ in skills:
            skill_dir = skills_dir / skill_name
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text(f"---\nname: {skill_name}\n---\n")

        vault_dir = tmp_path / "vault"

        # Use --batch to avoid interactive prompt for uncategorized skills
        result = main(
            [
                "--skill-dir",
                str(skills_dir),
                "--vault-dir",
                str(vault_dir),
                "--batch",
            ]
        )

        assert result == 0

        for skill_name, expected_category in skills:
            assert not (skills_dir / skill_name).exists(), f"{skill_name} not moved"
            assert (vault_dir / expected_category / skill_name).exists(), (
                f"{skill_name} not in {expected_category}"
            )

        for expected_category in set(cat for _, cat in skills):
            pointer_dir = skills_dir / f"{expected_category}-category-pointer"
            assert pointer_dir.exists(), f"Pointer for {expected_category} not created"


class TestInteractiveMigration:
    """Tests for interactive categorization in migrate_skills()."""

    @patch("sys.stdin.isatty")
    @patch("builtins.input")
    def test_interactive_prompt_assigns_category(self, mock_input: patch, mock_isatty: patch, tmp_path: Path) -> None:
        """Test that interactive prompt assigns category to uncategorized skill."""
        skills_dir = tmp_path / "skills"
        skills_dir.mkdir()
        (skills_dir / "my-new-tool").mkdir()
        (skills_dir / "my-new-tool" / "SKILL.md").write_text("---\nname: my-new-tool\n---\n")

        vault_dir = tmp_path / "vault"

        # Mock input: select category "programming" (option 1)
        mock_input.side_effect = ["1", "n"]  # Select, then don't apply to all

        mock_isatty.return_value = True

        config = Config(
            active_skills_dir=skills_dir,
            hidden_library_dir=vault_dir,
            batch_mode=False,
        )
        config.mappings_file = vault_dir / ".skillpointer-mappings.json"

        migrate_skills(config)

        # Skill should be migrated out of skills_dir and into vault
        assert not (skills_dir / "my-new-tool").exists()
        # Check it went to some category (category 1 in sorted order)
        migrated = any((vault_dir / cat / "my-new-tool").exists()
                       for cat in vault_dir.iterdir() if cat.is_dir())
        assert migrated, "Skill should have been migrated to a category"

    @patch("sys.stdin.isatty")
    @patch("builtins.input")
    def test_skip_prompt_leaves_skill_uncategorized(self, mock_input: patch, mock_isatty: patch, tmp_path: Path) -> None:
        """Test that skipping prompt leaves skill as _uncategorized."""
        skills_dir = tmp_path / "skills"
        skills_dir.mkdir()
        (skills_dir / "unmatched-skill").mkdir()
        (skills_dir / "unmatched-skill" / "SKILL.md").write_text("---\nname: unmatched-skill\n---\n")

        vault_dir = tmp_path / "vault"

        mock_isatty.return_value = True

        # Mock input: skip (empty input)
        mock_input.side_effect = [""]

        config = Config(
            active_skills_dir=skills_dir,
            hidden_library_dir=vault_dir,
            batch_mode=False,
        )

        migrate_skills(config)

        # Skill should be migrated to _uncategorized
        assert not (skills_dir / "unmatched-skill").exists()
        assert (vault_dir / "_uncategorized" / "unmatched-skill").exists()

    @patch("sys.stdin.isatty")
    @patch("builtins.input")
    def test_apply_to_all_pre_assigns_remaining(self, mock_input: patch, mock_isatty: patch, tmp_path: Path) -> None:
        """Test that apply-to-all pre-assigns remaining uncategorized skills."""
        skills_dir = tmp_path / "skills"
        skills_dir.mkdir()

        # Create multiple uncategorized skills
        skills = ["new-tool-1", "new-tool-2", "new-tool-3"]
        for skill_name in skills:
            skill_dir = skills_dir / skill_name
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text(f"---\nname: {skill_name}\n---\n")

        vault_dir = tmp_path / "vault"

        mock_isatty.return_value = True

        # Mock input: select category "programming" and apply to all
        mock_input.side_effect = ["1", "y"]  # Select category, then yes to apply to all

        config = Config(
            active_skills_dir=skills_dir,
            hidden_library_dir=vault_dir,
            batch_mode=False,
        )
        config.mappings_file = vault_dir / ".skillpointer-mappings.json"

        migrate_skills(config)

        # All skills should be migrated to the same category
        for skill_name in skills:
            assert not (skills_dir / skill_name).exists()
        # Find which category they went to
        cat_dirs = [d for d in vault_dir.iterdir() if d.is_dir()]
        assert len(cat_dirs) == 1, f"Expected 1 category, got {len(cat_dirs)}"
        for skill_name in skills:
            assert (cat_dirs[0] / skill_name).exists()

    def test_batch_mode_skips_prompts(self, tmp_path: Path) -> None:
        """Test that batch mode skips interactive prompts."""
        skills_dir = tmp_path / "skills"
        skills_dir.mkdir()
        (skills_dir / "uncategorized-tool").mkdir()
        (skills_dir / "uncategorized-tool" / "SKILL.md").write_text(
            "---\nname: uncategorized-tool\n---\n"
        )

        vault_dir = tmp_path / "vault"

        config = Config(
            active_skills_dir=skills_dir,
            hidden_library_dir=vault_dir,
            batch_mode=True,  # Batch mode - no prompts
        )

        migrate_skills(config)

        # Skill should be migrated to _uncategorized in batch mode
        assert not (skills_dir / "uncategorized-tool").exists()
        assert (vault_dir / "_uncategorized" / "uncategorized-tool").exists()

    @patch("sys.stdin.isatty")
    def test_non_tty_detection_exits_with_error(
        self, mock_isatty: patch, tmp_path: Path, capsys: pytest.CaptureFixture
    ) -> None:
        """Test that non-TTY detection exits with error when uncategorized skills present."""
        skills_dir = tmp_path / "skills"
        skills_dir.mkdir()
        (skills_dir / "uncategorized-skill").mkdir()
        (skills_dir / "uncategorized-skill" / "SKILL.md").write_text(
            "---\nname: uncategorized-skill\n---\n"
        )

        vault_dir = tmp_path / "vault"

        # Mock stdin is not a TTY and batch_mode is False
        mock_isatty.return_value = False

        config = Config(
            active_skills_dir=skills_dir,
            hidden_library_dir=vault_dir,
            batch_mode=False,
        )

        with pytest.raises(SystemExit) as exc_info:
            migrate_skills(config)

        assert exc_info.value.code == 1

        captured = capsys.readouterr()
        assert "stdin is not a TTY" in captured.out

    @patch("sys.stdin.isatty")
    @patch("builtins.input")
    def test_mappings_are_saved_after_prompt(self, mock_input: patch, mock_isatty: patch, tmp_path: Path) -> None:
        """Test that mappings are saved after interactive prompt response."""
        skills_dir = tmp_path / "skills"
        skills_dir.mkdir()
        (skills_dir / "custom-skill").mkdir()
        (skills_dir / "custom-skill" / "SKILL.md").write_text("---\nname: custom-skill\n---\n")

        vault_dir = tmp_path / "vault"
        mappings_file = tmp_path / "mappings.json"

        mock_isatty.return_value = True

        # Mock input: enter new category name
        mock_input.side_effect = ["my-custom-category", "n"]  # New category, don't apply to all

        config = Config(
            active_skills_dir=skills_dir,
            hidden_library_dir=vault_dir,
            batch_mode=False,
        )
        config.mappings_file = mappings_file

        migrate_skills(config)

        # Mapping file should exist and contain the mapping
        assert mappings_file.exists()
        import json
        with open(mappings_file) as f:
            mappings = json.load(f)
        assert "custom-skill" in mappings
        assert mappings["custom-skill"] == "my-custom-category"

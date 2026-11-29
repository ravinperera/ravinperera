import tempfile
import unittest
from pathlib import Path

from scripts.validate_profile import validate


class ValidateProfileTests(unittest.TestCase):
    def test_valid_markdown_and_fenced_example_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "docs").mkdir()
            (root / "docs" / "guide.md").write_text("# Guide\n", encoding="utf-8")
            (root / "README.md").write_text(
                "# Profile\n\n[Guide](docs/guide.md)\n\n```md\n[Example](missing.md)\n```\n",
                encoding="utf-8",
            )

            self.assertEqual(validate(root), [])

    def test_missing_relative_link_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text("[Missing](docs/missing.md)\n", encoding="utf-8")

            errors = validate(root)

            self.assertEqual(len(errors), 1)
            self.assertIn("missing local link target 'docs/missing.md'", errors[0])

    def test_existing_local_image_passes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "docs").mkdir()
            (root / "docs" / "architecture.png").write_bytes(b"image fixture")
            (root / "README.md").write_text(
                "![Architecture](docs/architecture.png)\n", encoding="utf-8"
            )

            self.assertEqual(validate(root), [])

    def test_missing_local_image_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text(
                "![](docs/missing.png)\n", encoding="utf-8"
            )

            errors = validate(root)

            self.assertEqual(len(errors), 1)
            self.assertIn("missing local link target 'docs/missing.png'", errors[0])

    def test_image_link_cannot_escape_repository(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            root = parent / "repo"
            root.mkdir()
            (parent / "outside.png").write_bytes(b"image fixture")
            (root / "README.md").write_text(
                "![Outside](../outside.png)\n", encoding="utf-8"
            )

            errors = validate(root)

            self.assertEqual(len(errors), 1)
            self.assertIn("link target escapes repository '../outside.png'", errors[0])

    def test_image_inside_fenced_example_is_ignored(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text(
                "```md\n![Example](docs/missing.png)\n```\n", encoding="utf-8"
            )

            self.assertEqual(validate(root), [])

    def test_relative_link_cannot_escape_repository(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            root = parent / "repo"
            root.mkdir()
            (parent / "outside.md").write_text("# Outside\n", encoding="utf-8")
            (root / "README.md").write_text("[Outside](../outside.md)\n", encoding="utf-8")

            errors = validate(root)

            self.assertEqual(len(errors), 1)
            self.assertIn("link target escapes repository '../outside.md'", errors[0])

    def test_angle_bracket_links_with_spaces_and_optional_titles_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "docs").mkdir()
            (root / "docs" / "my guide.md").write_text("# Guide\n", encoding="utf-8")

            for link in (
                "[Guide](<docs/my guide.md>)",
                '[Guide](<docs/my guide.md> "Project guide")',
            ):
                with self.subTest(link=link):
                    (root / "README.md").write_text(link + "\n", encoding="utf-8")
                    self.assertEqual(validate(root), [])

    def test_missing_angle_bracket_link_with_spaces_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text(
                "[Missing](<docs/missing guide.md>)\n", encoding="utf-8"
            )

            errors = validate(root)

            self.assertEqual(len(errors), 1)
            self.assertIn("missing local link target 'docs/missing guide.md'", errors[0])

    def test_angle_bracket_link_with_spaces_cannot_escape_repository(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            root = parent / "repo"
            root.mkdir()
            (parent / "outside file.md").write_text("# Outside\n", encoding="utf-8")
            (root / "README.md").write_text(
                '[Outside](<../outside file.md> "Outside")\n', encoding="utf-8"
            )

            errors = validate(root)

            self.assertEqual(len(errors), 1)
            self.assertIn("link target escapes repository '../outside file.md'", errors[0])

    def test_long_backtick_fence_ignores_short_closer(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text(
                "````markdown\n"
                "[inside](missing-inside.md)\n"
                "```\n"
                "[still inside](missing-after-short.md)\n"
                "````\n"
                "[outside](missing-outside.md)\n",
                encoding="utf-8",
            )

            errors = validate(root)

            self.assertEqual(len(errors), 1)
            self.assertIn("missing-outside.md", errors[0])

    def test_long_tilde_fence_allows_longer_closer(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text(
                "~~~~markdown\n"
                "[inside](missing-inside.md)\n"
                "~~~~~\n"
                "[outside](missing-outside.md)\n",
                encoding="utf-8",
            )

            errors = validate(root)

            self.assertEqual(len(errors), 1)
            self.assertIn("missing-outside.md", errors[0])

    def test_closing_fence_with_suffix_text_does_not_close(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text(
                "```markdown\n"
                "```not-a-closer\n"
                "[inside](missing-inside.md)\n"
                "```\n"
                "[outside](missing-outside.md)\n",
                encoding="utf-8",
            )

            errors = validate(root)

            self.assertEqual(len(errors), 1)
            self.assertIn("missing-outside.md", errors[0])

    def test_symlinked_readme_is_rejected_before_reading(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            root = parent / "repo"
            root.mkdir()
            outside = parent / "outside.md"
            outside.write_bytes(b"\xff")
            readme = root / "README.md"
            for target in (outside, parent / "missing.md"):
                with self.subTest(target=target.name):
                    readme.symlink_to(target)
                    self.assertEqual(validate(root), ["README.md: symlinked Markdown source"])
                    readme.unlink()

    def test_symlinked_markdown_under_docs_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            root = parent / "repo"
            (root / "docs").mkdir(parents=True)
            readme = root / "README.md"
            readme.write_text("# Profile\n", encoding="utf-8")
            outside = parent / "outside.md"
            outside.write_bytes(b"\xff")
            link = root / "docs" / "guide.md"
            for target in (outside, readme, parent / "missing.md"):
                with self.subTest(target=target.name):
                    link.symlink_to(target)
                    self.assertEqual(validate(root), ["docs/guide.md: symlinked Markdown source"])
                    link.unlink()

    def test_symlinked_docs_directory_is_rejected_before_traversal(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            root = parent / "repo"
            root.mkdir()
            (root / "README.md").write_text("# Profile\n", encoding="utf-8")
            outside = parent / "outside"
            outside.mkdir()
            (outside / "guide.md").write_bytes(b"\xff")
            docs = root / "docs"
            for target in (outside, parent / "missing"):
                with self.subTest(target=target.name):
                    docs.symlink_to(target, target_is_directory=True)
                    self.assertEqual(validate(root), ["docs: symlinked Markdown directory"])
                    docs.unlink()

    def test_text_hygiene_failures_are_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text("# Profile  ", encoding="utf-8")

            errors = validate(root)

            self.assertTrue(any("trailing whitespace" in error for error in errors))
            self.assertTrue(any("missing final newline" in error for error in errors))


if __name__ == "__main__":
    unittest.main()

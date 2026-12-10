"""Regression checks for documentation links and repository path validation."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

spec = importlib.util.spec_from_file_location(
    "dryv_docs_check", Path(__file__).resolve().parents[1] / "checks/docs.py"
)
assert spec is not None and spec.loader is not None
docs = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = docs
spec.loader.exec_module(docs)


class DocsChecks(unittest.TestCase):
    def test_plain_markdown_and_real_links(self) -> None:
        with TemporaryDirectory() as directory:
            page = Path(directory) / "page.md"
            (page.parent / "target.md").touch()
            self.assertEqual(
                docs.check_links(page, "# Page\n[Target](target.md#section)\n"), []
            )

    def test_reports_missing_links_and_current_repository_paths(self) -> None:
        messages = [
            item.message
            for item in docs.check_links(
                docs.DOCS / "README.md",
                "[Missing](missing.md) `source/sdk/missing.py` `examples/missing.yaml`",
            )
        ]
        self.assertEqual(
            messages,
            [
                "broken link: missing.md",
                "referenced path does not exist: source/sdk/missing.py",
                "referenced path does not exist: examples/missing.yaml",
            ],
        )

    def test_skips_fenced_examples_and_external_urls(self) -> None:
        self.assertEqual(
            docs.check_links(
                docs.DOCS / "README.md",
                "[Web](https://example.com)\n```md\n[Example](missing.md)\n`source/missing`\n```\n",
            ),
            [],
        )


if __name__ == "__main__":
    unittest.main()

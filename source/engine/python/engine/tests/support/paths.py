"""Stable repository paths for tests, independent of test module depth."""

from pathlib import Path

ENGINE_ROOT = Path(__file__).resolve().parents[2]
REPOSITORY_ROOT = ENGINE_ROOT.parents[3]
SOURCE_ROOT = ENGINE_ROOT / "src" / "dryv" / "engine"
FIXTURES_ROOT = ENGINE_ROOT / "tests" / "fixtures"
DOCS_ROOT = REPOSITORY_ROOT / "docs"
EXAMPLES_ROOT = REPOSITORY_ROOT / "sdk" / "_examples"
SCHEMAS_ROOT = REPOSITORY_ROOT / "source" / "schemas"

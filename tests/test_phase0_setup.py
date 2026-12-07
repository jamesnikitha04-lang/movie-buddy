"""Phase 0 smoke tests verifying environment, free-only dependencies, and secrets hygiene."""

import importlib.util
from pathlib import Path

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parent.parent


def test_required_directories_exist() -> None:
    for folder in ("src", "scripts", "tests", "data", "docs", "chroma_db"):
        assert (ROOT_DIR / folder).is_dir(), f"Missing folder: {folder}"


def test_gitignore_hides_env() -> None:
    gitignore = (ROOT_DIR / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in gitignore.splitlines()
    assert ".venv/" in gitignore.splitlines()


def test_dotenv_loads_without_error() -> None:
    env_example = ROOT_DIR / ".env.example"
    assert env_example.is_file()
    load_dotenv(ROOT_DIR / ".env")


def test_core_free_packages_importable() -> None:
    for pkg in ("openpyxl", "fastembed", "chromadb", "groq", "dotenv", "fastapi", "uvicorn"):
        assert importlib.util.find_spec(pkg) is not None, f"Package not installed: {pkg}"


def test_heavy_prohibited_packages_not_installed() -> None:
    for prohibited in ("torch", "sentence_transformers"):
        assert importlib.util.find_spec(prohibited) is None, f"Prohibited heavy package installed: {prohibited}"

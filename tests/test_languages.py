from pathlib import Path

import pytest

from repomaid.languages import detect_main_language


def test_detect_main_language_ignores_dependencies_and_git(tmp_path: Path) -> None:
    repository = tmp_path / "repo"
    (repository / ".git").mkdir(parents=True)
    (repository / "src").mkdir()
    (repository / "src" / "main.py").write_text("print('hello')\n" * 20, encoding="utf-8")
    (repository / "src" / "utils.py").write_text("def helper():\n    pass\n" * 10, encoding="utf-8")
    (repository / "src" / "native.c").write_text("int main(void) { return 0; }\n", encoding="utf-8")
    (repository / "node_modules" / "pkg").mkdir(parents=True)
    (repository / "node_modules" / "pkg" / "index.js").write_bytes(b"x" * 10000)
    (repository / ".git" / "hooks").mkdir()
    (repository / ".git" / "hooks" / "script.sh").write_bytes(b"x" * 10000)

    assert detect_main_language(repository) == "Python"


@pytest.mark.parametrize(
    ("filename", "content", "expected"),
    [
        ("main.c", "int main(void) { return 0; }\n", "C"),
        ("main.cpp", "int main() { return 0; }\n", "C++"),
        ("main.rs", "fn main() {}\n", "Rust"),
        ("app.ts", "const value: number = 1;\n", "TypeScript"),
    ],
)
def test_detect_main_language_common_extensions(
    tmp_path: Path, filename: str, content: str, expected: str
) -> None:
    repository = tmp_path / "repo"
    repository.mkdir()
    (repository / filename).write_text(content, encoding="utf-8")

    assert detect_main_language(repository) == expected


def test_detect_main_language_returns_empty_for_unknown_extensions(tmp_path: Path) -> None:
    repository = tmp_path / "repo"
    repository.mkdir()
    (repository / "README").write_text("hello\n", encoding="utf-8")

    assert detect_main_language(repository) == ""

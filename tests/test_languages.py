import subprocess
from pathlib import Path

import pytest

from repomaid.languages import detect_main_language


def _init_git_repo(repository: Path) -> None:
    repository.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", str(repository)], check=True, capture_output=True)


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


def test_detect_main_language_respects_gitignore(tmp_path: Path) -> None:
    repository = tmp_path / "repo"
    _init_git_repo(repository)
    (repository / ".gitignore").write_text("/build/\n", encoding="utf-8")
    (repository / "lib").mkdir()
    (repository / "lib" / "main.dart").write_text("void main() {}\n" * 20, encoding="utf-8")
    (repository / "build").mkdir()
    (repository / "build" / "generated.h").write_text("int x;\n" * 2000, encoding="utf-8")

    assert detect_main_language(repository) == "Dart"


def test_detect_main_language_respects_gitattributes(tmp_path: Path) -> None:
    repository = tmp_path / "repo"
    _init_git_repo(repository)
    (repository / ".gitattributes").write_text(
        "\n".join(
            [
                "ios/Frameworks/** linguist-vendored vendored",
                "generated/** linguist-generated",
                "docs/** linguist-documentation",
                "tools/ignored.c -linguist-detectable",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (repository / "lib").mkdir()
    (repository / "lib" / "main.dart").write_text("void main() {}\n" * 20, encoding="utf-8")
    (repository / "ios" / "Frameworks").mkdir(parents=True)
    (repository / "ios" / "Frameworks" / "synth.h").write_text("int x;\n" * 1000, encoding="utf-8")
    (repository / "generated").mkdir()
    (repository / "generated" / "gen.c").write_text("int y;\n" * 1000, encoding="utf-8")
    (repository / "docs").mkdir()
    (repository / "docs" / "sample.js").write_text("const a = 1;\n" * 1000, encoding="utf-8")
    (repository / "tools").mkdir()
    (repository / "tools" / "ignored.c").write_text("int z;\n" * 1000, encoding="utf-8")

    assert detect_main_language(repository) == "Dart"


def test_detect_main_language_gitattributes_detectable_overrides_vendored(tmp_path: Path) -> None:
    repository = tmp_path / "repo"
    _init_git_repo(repository)
    (repository / ".gitattributes").write_text(
        "\n".join(
            [
                "custom/** linguist-vendored",
                "custom/keep.rs linguist-detectable=true",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (repository / "custom").mkdir()
    (repository / "custom" / "skip.c").write_text("int x;\n" * 1000, encoding="utf-8")
    (repository / "custom" / "keep.rs").write_text("fn main() {}\n" * 50, encoding="utf-8")
    (repository / "src").mkdir()
    (repository / "src" / "app.py").write_text("print(1)\n", encoding="utf-8")

    assert detect_main_language(repository) == "Rust"

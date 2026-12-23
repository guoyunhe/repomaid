from __future__ import annotations

from os import scandir
from pathlib import Path

from repomaid.repositories import DEPENDENCY_FOLDER_NAMES

EXTENSION_LANGUAGES = {
    # C / C++
    ".c": "C",
    ".h": "C",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".c++": "C++",
    ".hpp": "C++",
    ".hh": "C++",
    ".hxx": "C++",
    ".h++": "C++",
    # Python
    ".py": "Python",
    ".pyi": "Python",
    ".pyw": "Python",
    # TypeScript / JavaScript
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".mts": "TypeScript",
    ".cts": "TypeScript",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    # Systems / JVM / .NET
    ".rs": "Rust",
    ".go": "Go",
    ".zig": "Zig",
    ".nim": "Nim",
    ".java": "Java",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".scala": "Scala",
    ".groovy": "Groovy",
    ".cs": "C#",
    ".fs": "F#",
    ".fsx": "F#",
    ".swift": "Swift",
    ".m": "Objective-C",
    ".mm": "Objective-C++",
    ".dart": "Dart",
    # Web / scripting
    ".rb": "Ruby",
    ".php": "PHP",
    ".pl": "Perl",
    ".pm": "Perl",
    ".lua": "Lua",
    ".sh": "Shell",
    ".bash": "Shell",
    ".zsh": "Shell",
    ".fish": "Shell",
    ".r": "R",
    ".jl": "Julia",
    ".ex": "Elixir",
    ".exs": "Elixir",
    ".erl": "Erlang",
    ".hs": "Haskell",
    ".ml": "OCaml",
    ".mli": "OCaml",
    ".clj": "Clojure",
    ".cljs": "Clojure",
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".sass": "Sass",
    ".less": "Less",
    ".vue": "Vue",
    ".svelte": "Svelte",
    ".sql": "SQL",
    ".asm": "Assembly",
    ".s": "Assembly",
}


def _should_skip_directory(name: str) -> bool:
    return name.startswith(".") or name in DEPENDENCY_FOLDER_NAMES


def detect_main_language(repository: Path) -> str:
    """Detect the dominant programming language by file extension and total bytes."""
    totals: dict[str, int] = {}
    counts: dict[str, int] = {}

    def visit(directory: Path) -> None:
        try:
            with scandir(directory) as entries:
                children = list(entries)
        except OSError:
            return

        for entry in children:
            try:
                if entry.is_dir(follow_symlinks=False):
                    if not _should_skip_directory(entry.name):
                        visit(Path(entry.path))
                elif entry.is_file(follow_symlinks=False):
                    extension = Path(entry.name).suffix.lower()
                    language = EXTENSION_LANGUAGES.get(extension)
                    if language is None:
                        continue
                    size = entry.stat(follow_symlinks=False).st_size
                    totals[language] = totals.get(language, 0) + size
                    counts[language] = counts.get(language, 0) + 1
            except OSError:
                continue

    visit(repository)
    if not totals:
        return ""
    return min(
        totals,
        key=lambda language: (
            -totals[language],
            -counts.get(language, 0),
            language.casefold(),
            language,
        ),
    )

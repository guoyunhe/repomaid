from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

DOMAIN = "me.guoyunhe.repomaid"
SUPPORTED_LANGUAGES = ("zh_CN", "zh_TW")


class CustomBuildHook(BuildHookInterface):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._temp_dir: tempfile.TemporaryDirectory[str] | None = None

    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        root = Path(self.root)
        force_include: dict[str, str] = build_data.setdefault("force_include", {})

        for lang in SUPPORTED_LANGUAGES:
            mo_rel = f"po/{lang}/LC_MESSAGES/{DOMAIN}.mo"
            po_rel = f"po/{lang}/LC_MESSAGES/{DOMAIN}.po"
            target = f"repomaid/locale/{lang}/LC_MESSAGES/{DOMAIN}.mo"
            mo_path = root / mo_rel
            if mo_path.is_file():
                force_include[mo_rel] = target
                continue
            if version == "editable":
                continue

            po_path = root / po_rel
            if not po_path.is_file():
                raise FileNotFoundError(f"Translation catalog not found: {po_path}")

            if self._temp_dir is None:
                self._temp_dir = tempfile.TemporaryDirectory(prefix="repomaid-mo-")
            if str(root) not in sys.path:
                sys.path.insert(0, str(root))
            from repomaid.i18n import compile_po_to_mo

            compiled_mo = Path(self._temp_dir.name) / lang / "LC_MESSAGES" / f"{DOMAIN}.mo"
            compile_po_to_mo(po_path, compiled_mo)
            force_include[str(compiled_mo)] = target

    def finalize(self, version: str, build_data: dict[str, Any], artifact_path: str) -> None:
        if self._temp_dir is not None:
            self._temp_dir.cleanup()
            self._temp_dir = None

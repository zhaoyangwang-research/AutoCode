from __future__ import annotations

import importlib.util
import inspect
import logging
import sys
from typing import Any
from pathlib import Path
from types import ModuleType
from config.config import Config
from config.loader import get_config_dir
from tools.base import Tool
from tools.registry import ToolRegistry


logger = logging.getLogger(__name__)


class ToolDiscoveryManager:
    def __init__(self, config: Config, registry: ToolRegistry) -> None:
        self.config = config
        self.registry = registry

    def _load_tool_module(self, file_path: Path) -> Any:
        module_name = f"discovered_tool_{file_path.stem}"
        spec = importlib.util.spec_from_file_location(module_name, file_path)

        if spec is None or spec.loader is None:
            raise ImportError(f"Could not load a module spec from {file_path}")

        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(module_name, None)
            raise

        return module

    def _find_tool_classes(self, module: Any) -> list[Tool]:
        tools: list[Tool] = []

        for name in dir(module):
            obj = getattr(module, name)
            if (
                inspect.isclass(obj)
                and issubclass(obj, Tool)
                and obj is not Tool
                and obj.__module__ == module.__name__
            ): 
                tools.append(obj)
        return tools

    def discover_from_directory(self, directory: Path) -> None:
        tool_dir = directory / ".ai-agent" / "tools"
        if not tool_dir.is_dir() or not tool_dir.is_dir():
            return

        for py_file in sorted(tool_dir.glob("*.py")):
            try:
                if py_file.name.startswith("__"):
                    continue
                module = self._load_tool_module(py_file)
                for tool_class in self._find_tool_classes(module):
                    self.registry.register(tool_class(self.config))
            except Exception:
                logger.exception("Failed to load custom tools from %s", py_file)

    def discover_all(self) -> None:
        directories = [self.config.cwd, get_config_dir()]
        seen: set[Path] = set()
        for directory in directories:
            if directory in seen:
                continue
            seen.add(directory)
            self.discover_from_directory(directory)

"""
Import helper for tests that import from hyphenated skill directories.

Python cannot parse absolute imports like `from skills.alphaear-reporter.scripts.foo`
because the hyphen in `alphaear-reporter` is interpreted as the subtraction operator.
This module sets up a synthetic package namespace and re-exports the needed symbols
so test files can use normal import syntax.
"""

import sys
import types
from pathlib import Path

_ROOT_DIR = Path(__file__).resolve().parent.parent
_SKILLS_DIR = _ROOT_DIR / "skills"
_SCRIPTS_DIR = _SKILLS_DIR / "alphaear-reporter" / "scripts"

# Set up synthetic package if not already done
_pkg_name = "alphaear_reporter"
if _pkg_name not in sys.modules:
    _pkg = types.ModuleType(_pkg_name)
    _pkg.__path__ = [str(_SKILLS_DIR / "alphaear-reporter")]
    sys.modules[_pkg_name] = _pkg

    _scripts_pkg = types.ModuleType(f"{_pkg_name}.scripts")
    _scripts_pkg.__path__ = [str(_SCRIPTS_DIR)]
    sys.modules[f"{_pkg_name}.scripts"] = _scripts_pkg

    # Add paths to sys.path
    for _d in (_ROOT_DIR, _SCRIPTS_DIR):
        if str(_d) not in sys.path:
            sys.path.insert(0, str(_d))

# Re-export commonly used symbols (mapped from underscore to hyphen namespace)
from alphaear_reporter.scripts.report_generator import ReportGenerator
from alphaear_reporter.scripts.report_cli import generate_report_cli
from alphaear_reporter.scripts.report_api import ReportAPI
from alphaear_reporter.scripts.report_agent import ReportAgent
from alphaear_reporter.scripts.utils.database_manager import DatabaseManager
from alphaear_reporter.scripts.utils.llm.default_client import DefaultLLMClient
from alphaear_reporter.scripts.utils.llm.router import ModelRouter

__all__ = [
    "ReportGenerator",
    "generate_report_cli",
    "ReportAPI",
    "ReportAgent",
    "DatabaseManager",
    "DefaultLLMClient",
    "ModelRouter",
]

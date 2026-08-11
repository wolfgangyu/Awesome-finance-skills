"""
Test configuration for the Awesome-finance-skills project.

Sets up synthetic package namespaces for skills with hyphenated directory names,
which cannot be imported using standard Python absolute imports (hyphen is
parsed as a subtraction operator in module names).
"""

import sys
import types
from pathlib import Path

_ROOT_DIR = Path(__file__).resolve().parent.parent
_SKILLS_DIR = _ROOT_DIR / "skills"

# List of skills with hyphenated directory names
_HYPHENATED_SKILLS = ["alphaear-reporter"]

for _skill_name in _HYPHENATED_SKILLS:
    _underscore_name = _skill_name.replace("-", "_")
    if _underscore_name not in sys.modules:
        # Create synthetic package
        _pkg = types.ModuleType(_underscore_name)
        _skill_dir = _SKILLS_DIR / _skill_name
        _pkg.__path__ = [str(_skill_dir)]
        sys.modules[_underscore_name] = _pkg

        # Also set as attribute on parent package for patch compatibility
        _parent_name = _underscore_name.rsplit(".", 1)[0]
        if _parent_name in sys.modules:
            setattr(sys.modules[_parent_name], _underscore_name.rsplit(".", 1)[-1], _pkg)

        # Create scripts sub-package
        _scripts_dir = _skill_dir / "scripts"
        _scripts_pkg = types.ModuleType(f"{_underscore_name}.scripts")
        _scripts_pkg.__path__ = [str(_scripts_dir)]
        sys.modules[f"{_underscore_name}.scripts"] = _scripts_pkg
        setattr(_pkg, "scripts", _scripts_pkg)

        # Add skill scripts dir to sys.path for sub-module resolution
        if str(_scripts_dir) not in sys.path:
            sys.path.insert(0, str(_scripts_dir))

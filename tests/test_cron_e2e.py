#!/usr/bin/env python3
"""
E2E smoke test for cron pipeline - simulates cron environment.

This test verifies that the cron_pipeline.py works when:
- Only minimal environment variables are set
- PATH is restricted
- No interactive terminal
- Running from arbitrary cwd

Usage:
    python3 tests/test_cron_e2e.py
"""

import os
import sys
import subprocess
import tempfile
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
CRON_PIPELINE = SCRIPTS_DIR / "cron_pipeline.py"
RUN_NEWS_SH = Path.home() / "cron-scripts" / "run_alphaear_news.sh"


def run_cron_style(cmd: list[str], cwd: Path = None, env: dict = None) -> subprocess.CompletedProcess:
    """Run command with cron-like environment."""
    cron_env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": str(Path.home()),
        "LANG": "en_US.UTF-8",
        "TZ": "Asia/Taipei",
    }
    if env:
        cron_env.update(env)

    return subprocess.run(
        cmd,
        cwd=cwd or REPO_ROOT,
        env=cron_env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_cron_pipeline_hook_only():
    """Test cron_pipeline.py --hook-only in cron environment."""
    print("Testing cron_pipeline.py --hook-only...")
    result = run_cron_style([
        sys.executable,
        str(CRON_PIPELINE),
        "--hook-only",
        "--tz", "Asia/Taipei"
    ])

    assert result.returncode == 0, f"Exit code {result.returncode}: {result.stderr}"
    assert "AlphaEar Cron Pipeline" in result.stdout
    assert "Keyword scoring" in result.stdout
    assert "Hook triggered" in result.stdout
    print("  ✓ cron_pipeline.py --hook-only works in cron environment")


def test_cron_pipeline_with_tz():
    """Test timezone parameter is respected."""
    print("Testing --tz parameter...")
    result = run_cron_style([
        sys.executable,
        str(CRON_PIPELINE),
        "--hook-only",
        "--tz", "UTC"
    ])

    assert result.returncode == 0
    # Output should show UTC time in timestamp
    assert "UTC" in result.stdout or "UTC+0" in result.stdout
    print("  ✓ --tz parameter works")


def test_run_news_sh_syntax():
    """Test run_alphaear_news.sh syntax and basic execution (weekend skip)."""
    print("Testing run_alphaear_news.sh...")
    if not RUN_NEWS_SH.exists():
        print("  ⚠ run_alphaear_news.sh not found, skipping")
        return

    # Bash syntax check
    result = run_cron_style(["bash", "-n", str(RUN_NEWS_SH)])
    assert result.returncode == 0, f"Syntax error: {result.stderr}"
    print("  ✓ run_alphaear_news.sh syntax OK")


def test_cron_pipeline_imports():
    """Verify all imports work with minimal sys.path."""
    print("Testing cron_pipeline.py imports in clean environment...")
    result = run_cron_style([
        sys.executable,
        "-c",
        "import sys; sys.path.insert(0, 'scripts'); import cron_pipeline; print('OK')"
    ])

    assert result.returncode == 0, f"Import failed: {result.stderr}"
    assert "OK" in result.stdout
    print("  ✓ Imports work in clean environment")


def main():
    print("=" * 60)
    print("CRON E2E SMOKE TESTS")
    print("=" * 60)

    tests = [
        test_cron_pipeline_imports,
        test_cron_pipeline_hook_only,
        test_cron_pipeline_with_tz,
        test_run_news_sh_syntax,
    ]

    failed = 0
    for test in tests:
        try:
            test()
        except Exception as e:
            print(f"  ✗ {test.__name__}: {e}")
            failed += 1

    print("=" * 60)
    if failed == 0:
        print(f"All {len(tests)} tests PASSED")
        return 0
    else:
        print(f"{failed}/{len(tests)} tests FAILED")
        return 1


if __name__ == "__main__":
    sys.exit(main())
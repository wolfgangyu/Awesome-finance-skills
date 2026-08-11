import pytest
import json
import sys
import types
from pathlib import Path
from unittest.mock import patch, MagicMock, AsyncMock, call

# The reporter skill directory contains a hyphen which breaks Python imports.
# Set up the synthetic package BEFORE importing anything from the skill.
_SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "skills" / "alphaear-reporter" / "scripts"
_ROOT_DIR = _SCRIPTS_DIR.parent.parent

if "alphaear_reporter" not in sys.modules:
    _pkg_name = "alphaear_reporter"
    _pkg = types.ModuleType(_pkg_name)
    _pkg.__path__ = [str(_SCRIPTS_DIR.parent)]
    sys.modules[_pkg_name] = _pkg
    _scripts_pkg = types.ModuleType(f"{_pkg_name}.scripts")
    _scripts_pkg.__path__ = [str(_SCRIPTS_DIR)]
    sys.modules[f"{_pkg_name}.scripts"] = _scripts_pkg

    for _d in (_ROOT_DIR, _SCRIPTS_DIR):
        if str(_d) not in sys.path:
            sys.path.insert(0, str(_d))

from alphaear_reporter.scripts.report_cli import generate_report_cli


@pytest.mark.asyncio
async def test_cli_basic_functionality():
    """Test CLI basic functionality"""
    # 準備測試參數
    args = MagicMock()
    args.signals = json.dumps([
        {"title": "測試訊號", "content": "測試內容", "ticker": "2330.TW"}
    ])
    args.market = "tw"
    args.output = "line"
    args.no_llm = True
    args.debug = False

    # Mock ReportGenerator
    with patch("alphaear_reporter.scripts.report_cli.ReportGenerator") as mock_generator_class:
        mock_generator = MagicMock()
        mock_generator_class.return_value = mock_generator
        mock_generator.generate_report = AsyncMock(return_value={
            "markdown": "# 測試報告",
            "json": {"title": "測試報告"},
            "line_friendly": "【測試報告】"
        })

        # 執行並捕獲輸出
        with patch('builtins.print') as mock_print:
            await generate_report_cli(args)
            mock_print.assert_called_once_with("【測試報告】")


@pytest.mark.asyncio
async def test_cli_json_output():
    """Test CLI JSON output"""
    args = MagicMock()
    args.signals = json.dumps([{"title": "測試", "content": "內容", "ticker": "2330.TW"}])
    args.market = "tw"
    args.output = "json"
    args.no_llm = True

    with patch("alphaear_reporter.scripts.report_cli.ReportGenerator") as mock_generator_class:
        mock_generator = MagicMock()
        mock_generator_class.return_value = mock_generator
        mock_generator.generate_report = AsyncMock(return_value={
            "markdown": "# 測試",
            "json": {"title": "測試報告"},
            "line_friendly": "【測試】"
        })

        with patch('builtins.print') as mock_print:
            await generate_report_cli(args)
            mock_print.assert_called_once()
            output = mock_print.call_args[0][0]
            assert "測試報告" in output


@pytest.mark.asyncio
async def test_cli_error_handling():
    """Test CLI error handling"""
    args = MagicMock()
    args.signals = "invalid json"
    args.market = "tw"
    args.output = "line"
    args.no_llm = True

    with patch('sys.exit') as mock_exit:
        with patch('builtins.print') as mock_print:
            await generate_report_cli(args)
            mock_exit.assert_called_once_with(1)
            mock_print.assert_called_once()
            assert "JSON 解析錯誤" in mock_print.call_args[0][0]


@pytest.mark.asyncio
async def test_cli_market_parameter():
    """Test CLI market parameter handling"""
    args = MagicMock()
    args.signals = json.dumps([{"title": "測試", "content": "內容", "ticker": "AAPL"}])
    args.market = "us"
    args.output = "markdown"
    args.no_llm = True

    with patch("alphaear_reporter.scripts.report_cli.ReportGenerator") as mock_generator_class:
        mock_generator = MagicMock()
        mock_generator_class.return_value = mock_generator
        mock_generator.generate_report = AsyncMock(return_value={
            "markdown": "# US Report",
            "json": {},
            "line_friendly": ""
        })

        with patch('builtins.print') as mock_print:
            await generate_report_cli(args)
            mock_print.assert_called_once_with("# US Report")
            mock_generator_class.assert_called_once()
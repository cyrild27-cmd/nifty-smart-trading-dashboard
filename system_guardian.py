
"""
SYSTEM GUARDIAN v1
-----------------
Read-only repository auditor for the NIFTY Smart Trading Dashboard.

What it checks:
1. Required project and seven-engine files.
2. Python syntax.
3. Local project imports and missing dependencies.
4. Test-file availability.
5. Basic signal and risk safety rules.
6. Optional automated pytest execution.
7. Markdown and JSON audit reports.

IMPORTANT:
- This program does not edit, delete, or repair project files.
- It does not place orders or connect to a broker.
- A GREEN code audit does not prove that live market data is correct.
"""

from __future__ import annotations

import ast
import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


GUARDIAN_VERSION = "1.0.0"

ENGINE_MAP = {
    "1. Market Intelligence": [
        "market_data.py",
        "Market_Regime.py",
    ],
    "2. Technical Intelligence": [
        "technical_analysis.py",
        "multi_timeframe_engine.py",
        "chart_engine.py",
    ],
    "3. Derivatives Intelligence": [
        "futures_engine.py",
        "options_engine.py",
    ],
    "4. News and Global Intelligence": [
        "market_news.py",
    ],
    "5. Risk Intelligence": [
        "risk_engine.py",
    ],
    "6. Strategy and Validation": [
        "Backtesting_Engine.py",
        "Paper_trading.py",
        "trade_journal.py",
    ],
    "7. Combined Intelligence": [
    "signal_engine.py",
    "combined_intelligence_engine.py",
    ],
}

CORE_FILES = [
    "app_rebuilt.py",
    "market_data.py",
    "signal_engine.py",
    "risk_engine.py",
    "timestamp_utils.py",
    "data_quality_engine.py",
    "automated_validation_engine.py",
]

TEST_PREFIXES = ("test_",)
IGNORED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
}


class Guardian:
    def __init__(self, root=None):
        self.root = Path(root or Path(__file__).resolve().parent)
        self.root = self.root.resolve()
        self.checks = []
        self.errors = []
        self.warnings = []
        self.py_files = []
        self.module_names = set()

    def add(self, category, name, status, detail):
        item = {
            "category": category,
            "name": name,
            "status": status,
            "detail": str(detail),
        }
        self.checks.append(item)

        if status == "RED":
            self.errors.append(item)
        elif status == "AMBER":
            self.warnings.append(item)

    def discover_python_files(self):
        found = []

        for path in self.root.rglob("*.py"):
            if any(part in IGNORED_DIRS for part in path.parts):
                continue
            found.append(path)

        self.py_files = sorted(found)
        self.module_names = {
            path.stem for path in self.py_files
        }

        self.add(
            "Repository",
            "Python file discovery",
            "GREEN" if found else "RED",
            f"Found {len(found)} Python files.",
        )

    def check_core_files(self):
        for filename in CORE_FILES:
            exists = (self.root / filename).is_file()

            self.add(
                "Core files",
                filename,
                "GREEN" if exists else "RED",
                "Required file exists."
                if exists else
                "Required project file is missing.",
            )

    def check_engines(self):
        for engine, files in ENGINE_MAP.items():
            present = []
            missing = []

            for filename in files:
                if (self.root / filename).is_file():
                    present.append(filename)
                else:
                    missing.append(filename)

            if not missing:
                status = "GREEN"
                detail = "All listed modules exist."
            else:
                status = "AMBER"
                detail = (
                    "Missing modules: " + ", ".join(missing)
                )

            self.add(
                "Seven-engine inventory",
                engine,
                status,
                detail,
            )

    def check_syntax(self):
        for path in self.py_files:
            try:
                source = path.read_text(
                    encoding="utf-8-sig"
                )
                compile(source, str(path), "exec")
                ast.parse(source, filename=str(path))

                self.add(
                    "Syntax",
                    str(path.relative_to(self.root)),
                    "GREEN",
                    "Python syntax is valid.",
                )

            except (SyntaxError, UnicodeError, OSError) as exc:
                self.add(
                    "Syntax",
                    str(path.relative_to(self.root)),
                    "RED",
                    f"{type(exc).__name__}: {exc}",
                )

    def check_local_imports(self):
        """
        Detect missing imports that refer to project-local modules.
        Does not execute imported modules.
        """

        for path in self.py_files:
            try:
                source = path.read_text(encoding="utf-8-sig")
                tree = ast.parse(source, filename=str(path))
            except Exception:
                continue

            for node in ast.walk(tree):
                imported = []

                if isinstance(node, ast.Import):
                    imported = [
                        alias.name.split(".")[0]
                        for alias in node.names
                    ]

                elif isinstance(node, ast.ImportFrom):
                    if node.level == 0 and node.module:
                        imported = [
                            node.module.split(".")[0]
                        ]

                for module in imported:
                    if module in self.module_names:
                        continue

                    # Ignore standard library and third-party imports.
                    # Only flag a missing import if a matching local
                    # Python file or package directory is expected.
                    local_file = self.root / f"{module}.py"
                    local_dir = self.root / module

                    if local_file.exists() or local_dir.exists():
                        continue

                    # A module referenced by a project import may be
                    # a missing local dependency. Report conservatively.
                    known_project_modules = {
                        "market_data",
                        "signal_engine",
                        "combined_intelligence_engine",
                        "risk_engine",
                        "futures_engine",
                        "options_engine",
                        "technical_analysis",
                        "timestamp_utils",
                        "data_quality_engine",
                        "automated_validation_engine",
                        "market_news",
                        "multi_timeframe_engine",
                        "chart_engine",
                        "performance_engine",
                    }

                    if module in known_project_modules:
                        self.add(
                            "Local imports",
                            f"{path.name} -> {module}",
                            "RED",
                            "Project-local module is not present.",
                        )

    def check_test_files(self):
        tests = [
            path for path in self.root.rglob("test_*.py")
            if not any(
                part in IGNORED_DIRS for part in path.parts
            )
        ]

        if tests:
            self.add(
                "Testing",
                "Test discovery",
                "GREEN",
                f"Found {len(tests)} test files.",
            )
        else:
            self.add(
                "Testing",
                "Test discovery",
                "RED",
                "No test_*.py files were found.",
            )

    def check_signal_safety(self):
        path = self.root / "signal_engine.py"

        if not path.is_file():
            self.add(
                "Signal safety",
                "Signal engine",
                "RED",
                "signal_engine.py is missing.",
            )
            return

        try:
            tree = ast.parse(
                path.read_text(encoding="utf-8-sig")
            )
        except Exception as exc:
            self.add(
                "Signal safety",
                "Signal engine parsing",
                "RED",
                str(exc),
            )
            return

        risk_default_found = False

        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef,
                                      ast.AsyncFunctionDef)):
                continue

            if node.name != "generate_signal":
                continue

            args = node.args.args
            defaults = node.args.defaults
            offset = len(args) - len(defaults)

            for index, arg in enumerate(args):
                if arg.arg != "risk_ok":
                    continue

                default_index = index - offset

                if 0 <= default_index < len(defaults):
                    default = defaults[default_index]
                    if (
                        isinstance(default, ast.Constant)
                        and default.value is True
                    ):
                        risk_default_found = True

        if risk_default_found:
            self.add(
                "Signal safety",
                "Explicit risk approval",
                "RED",
                "generate_signal() defaults risk_ok to True. "
                "Risk approval should fail closed.",
            )
        else:
            self.add(
                "Signal safety",
                "Explicit risk approval",
                "GREEN",
                "No unsafe True default was detected. "
                "Review the actual risk integration as well.",
            )

    def check_futures_timestamp_usage(self):
        path = self.root / "futures_engine.py"

        if not path.is_file():
            self.add(
                "Timestamp safety",
                "Futures timestamps",
                "AMBER",
                "futures_engine.py is unavailable.",
            )
            return

        try:
            source = path.read_text(encoding="utf-8-sig")
        except OSError as exc:
            self.add(
                "Timestamp safety",
                "Futures timestamps",
                "AMBER",
                str(exc),
            )
            return

        uses_shared_helper = (
            "timestamp_utils" in source
            and "to_ist_series" in source
        )

        if uses_shared_helper:
            self.add(
                "Timestamp safety",
                "Futures timestamps",
                "GREEN",
                "Shared IST timestamp helper appears to be used.",
            )
        else:
            self.add(
                "Timestamp safety",
                "Futures timestamps",
                "AMBER",
                "Shared IST timestamp helper was not detected. "
                "Review timezone handling manually.",
            )

    def run_tests(self, timeout=180):
        pytest_available = False

        try:
            import pytest  # noqa: F401
            pytest_available = True
        except Exception:
            pytest_available = False

        if not pytest_available:
            self.add(
                "Automated tests",
                "Pytest",
                "AMBER",
                "pytest is not installed in this environment.",
            )
            return None

        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "-q",
                ],
                cwd=str(self.root),
                capture_output=True,
                text=True,
                timeout=timeout,
            )

            output = (
                (result.stdout or "")
                + "\n"
                + (result.stderr or "")
            ).strip()

            self.add(
                "Automated tests",
                "Full pytest suite",
                "GREEN" if result.returncode == 0 else "RED",
                output[-5000:] or
                f"pytest exit code: {result.returncode}",
            )

            return result.returncode

        except subprocess.TimeoutExpired:
            self.add(
                "Automated tests",
                "Full pytest suite",
                "AMBER",
                f"Tests exceeded {timeout} seconds.",
            )
            return None

        except Exception as exc:
            self.add(
                "Automated tests",
                "Full pytest suite",
                "RED",
                f"{type(exc).__name__}: {exc}",
            )
            return None

    def run(self, run_tests=False):
        if not self.root.is_dir():
            raise NotADirectoryError(self.root)

        self.discover_python_files()
        self.check_core_files()
        self.check_engines()
        self.check_syntax()
        self.check_local_imports()
        self.check_test_files()
        self.check_signal_safety()
        self.check_futures_timestamp_usage()

        if run_tests:
            self.run_tests()

        red_count = len(self.errors)
        amber_count = len(self.warnings)

        if red_count:
            overall = "RED"
        elif amber_count:
            overall = "AMBER"
        else:
            overall = "GREEN"

        return {
            "guardian_version": GUARDIAN_VERSION,
            "created_at_utc": datetime.now(
                timezone.utc
            ).isoformat(),
            "repository": str(self.root),
            "overall_status": overall,
            "summary": {
                "python_files": len(self.py_files),
                "checks": len(self.checks),
                "red": red_count,
                "amber": amber_count,
                "green": sum(
                    1 for item in self.checks
                    if item["status"] == "GREEN"
                ),
            },
            "checks": self.checks,
        }


def write_reports(report, output_dir):
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)

    json_path = output / "guardian_report.json"
    md_path = output / "GUARDIAN_REPORT.md"

    json_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    lines = [
        "# System Guardian Audit Report",
        "",
        f"**Guardian version:** {report['guardian_version']}",
        f"**Overall status:** {report['overall_status']}",
        f"**Created (UTC):** {report['created_at_utc']}",
        "",
        "## Summary",
        "",
        f"- Python files: {report['summary']['python_files']}",
        f"- Checks: {report['summary']['checks']}",
        f"- GREEN: {report['summary']['green']}",
        f"- AMBER: {report['summary']['amber']}",
        f"- RED: {report['summary']['red']}",
        "",
        "## Findings",
        "",
    ]

    for item in report["checks"]:
        lines.extend([
            f"### [{item['status']}] {item['category']}: "
            f"{item['name']}",
            "",
            item["detail"],
            "",
        ])

    lines.extend([
        "## Important limitation",
        "",
        "This report is a static and optional test audit. "
        "It does not prove live Upstox connectivity, market-data "
        "accuracy, strategy profitability, or production readiness. "
        "A human review and paper-trading validation remain necessary.",
        "",
    ])

    md_path.write_text("\n".join(lines), encoding="utf-8")

    return json_path, md_path


def main():
    parser = argparse.ArgumentParser(
        description="Read-only NIFTY dashboard System Guardian"
    )

    parser.add_argument(
        "--root",
        default=str(Path(__file__).resolve().parent),
        help="Project root directory.",
    )

    parser.add_argument(
        "--run-tests",
        action="store_true",
        help="Run the full pytest suite after static checks.",
    )

    parser.add_argument(
        "--output",
        default="guardian_reports",
        help="Directory for JSON and Markdown reports.",
    )

    args = parser.parse_args()

    guardian = Guardian(args.root)
    report = guardian.run(run_tests=args.run_tests)

    json_path, md_path = write_reports(
        report,
        Path(args.root) / args.output,
    )

    print("=" * 55)
    print("SYSTEM GUARDIAN", GUARDIAN_VERSION)
    print("=" * 55)
    print("Overall status:", report["overall_status"])
    print("Python files:", report["summary"]["python_files"])
    print("GREEN:", report["summary"]["green"])
    print("AMBER:", report["summary"]["amber"])
    print("RED:", report["summary"]["red"])
    print()
    print("Reports created:")
    print(json_path)
    print(md_path)
    print()
    print("Guardian does not modify project code.")

    if report["overall_status"] == "RED":
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

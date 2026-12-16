
import ast
import json
import re
import subprocess

from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from app.main import app


BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent

OUTPUT = ROOT / "docs" / "S07_PLATFORM_INVENTORY.json"


def relative_path(path):
    return path.relative_to(BACKEND).as_posix()


def parse_python(path):
    source = path.read_text(encoding="utf-8-sig")
    return ast.parse(source), source


def git_value(*args):

    return subprocess.check_output(
        ["git", *args],
        cwd=ROOT,
        text=True,
    ).strip()


def collect_api_operations():

    operations = []

    for path, methods in app.openapi()["paths"].items():

        for method, operation in methods.items():

            if method.lower() not in {
                "get", "post", "put", "patch",
                "delete", "head", "options"
            }:
                continue

            operations.append({
                "method": method.upper(),
                "path": path,
                "tags": operation.get("tags", []),
                "summary": operation.get("summary"),
                "operation_id": operation.get(
                    "operationId"
                ),
                "security": operation.get(
                    "security", []
                ),
            })

    return operations


def collect_backend_modules():

    modules = []

    for directory in sorted(
        (BACKEND / "app").iterdir()
    ):

        if not directory.is_dir():
            continue

        if directory.name.startswith("_"):
            continue

        files = sorted(directory.rglob("*.py"))

        modules.append({
            "module": directory.name,
            "python_files": len(files),

            "models": [
                relative_path(path)
                for path in files
                if path.name == "models.py"
            ],

            "routers": [
                relative_path(path)
                for path in files
                if path.name.endswith("router.py")
            ],

            "services": [
                relative_path(path)
                for path in files
                if path.name.endswith("service.py")
            ],
        })

    return modules


def collect_frontend_functions():

    modules = []

    for path in sorted(
        (BACKEND / "demo").rglob("*.py")
    ):

        tree, source = parse_python(path)

        functions = []

        for node in ast.walk(tree):

            if not isinstance(
                node,
                (ast.FunctionDef, ast.AsyncFunctionDef),
            ):
                continue

            functions.append({
                "name": node.name,
                "line": node.lineno,
                "end_line": node.end_lineno,
            })

        modules.append({
            "file": relative_path(path),
            "lines": len(source.splitlines()),
            "functions": functions,
        })

    return modules


def collect_tests():

    tests = []

    for path in sorted(
        (BACKEND / "tests").rglob("test_*.py")
    ):

        tree, _ = parse_python(path)

        methods = [
            node.name
            for node in ast.walk(tree)
            if isinstance(
                node,
                (ast.FunctionDef, ast.AsyncFunctionDef),
            )
            and node.name.startswith("test_")
        ]

        tests.append({
            "file": relative_path(path),

            "integration": (
                "integration"
                in path.relative_to(BACKEND).parts
            ),

            "test_method_count": len(methods),
            "test_methods": methods,
        })

    return tests


def collect_lifecycle_rules():

    rules = []

    for path in sorted(
        (BACKEND / "app").rglob("*.py")
    ):

        tree, source = parse_python(path)

        for node in ast.walk(tree):

            if not isinstance(
                node,
                (ast.FunctionDef, ast.AsyncFunctionDef),
            ):
                continue

            name = node.name.lower()

            relevant = (
                "transition" in name
                or name in {
                    "set_final_decision",
                    "validate_ranking_completeness",
                    "generate_committee_ranking",
                    "submit_evaluation_report",
                    "submit_application",
                }
            )

            if relevant:

                rules.append({
                    "file": relative_path(path),
                    "function": node.name,
                    "line": node.lineno,
                    "end_line": node.end_lineno,
                    "source": ast.get_source_segment(
                        source, node
                    ),
                })

    return rules


def collect_ai_files():

    directory = BACKEND / "app" / "ai"

    return [
        relative_path(path)
        for path in sorted(
            directory.rglob("*.py")
        )
    ]


def collect_benchmark_inventory():

    directory = BACKEND / "ai_benchmark"

    if not directory.exists():
        return []

    return [
        {
            "file": relative_path(path),
            "size_bytes": path.stat().st_size,
        }
        for path in sorted(directory.rglob("*"))

        if path.is_file()

        and path.suffix.lower() in {
            ".py", ".json", ".jsonl",
            ".csv", ".md", ".zip",
        }

        and "__pycache__" not in path.parts
    ]


def collect_benchmark_coverage():

    directory = (
        BACKEND / "ai_benchmark" / "results"
    )

    groups = defaultdict(list)

    if not directory.exists():
        return []

    for path in sorted(directory.rglob("*.json")):

        parts = path.relative_to(directory).parts

        if len(parts) != 4:
            continue

        test_name, provider, model, filename = parts

        match = re.match(
            r"(.+)_run_(\d+)_",
            filename,
        )

        if not match:
            continue

        groups[(provider, model)].append({
            "test": test_name,
            "case": match.group(1),
            "run_number": int(match.group(2)),
        })

    coverage = []

    for (provider, model), records in sorted(
        groups.items()
    ):

        unique_runs = {
            (
                item["test"],
                item["case"],
                item["run_number"],
            )
            for item in records
        }

        coverage.append({
            "provider": provider,
            "model_directory": model,
            "result_files": len(records),

            "unique_test_case_runs": len(
                unique_runs
            ),

            "repeated_run_labels": (
                len(records) - len(unique_runs)
            ),

            "test_categories": dict(
                sorted(
                    Counter(
                        item["test"]
                        for item in records
                    ).items()
                )
            ),

            "run_combinations": [
                {
                    "test": test,
                    "case": case,
                    "run_number": run,
                }
                for test, case, run in sorted(
                    unique_runs
                )
            ],
        })

    return coverage


def main():

    operations = collect_api_operations()
    backend_modules = collect_backend_modules()
    frontend_modules = collect_frontend_functions()
    tests = collect_tests()
    lifecycle_rules = collect_lifecycle_rules()
    ai_files = collect_ai_files()

    benchmark_inventory = (
        collect_benchmark_inventory()
    )

    benchmark_coverage = (
        collect_benchmark_coverage()
    )

    tags = Counter(
        tag
        for operation in operations
        for tag in operation["tags"]
    )

    inventory = {
        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "repository": {
            "branch": git_value(
                "branch", "--show-current"
            ),

            "commit": git_value(
                "rev-parse", "HEAD"
            ),
        },

        "summary": {
            "api_operations": len(operations),

            "backend_modules": len(
                backend_modules
            ),

            "frontend_modules": len(
                frontend_modules
            ),

            "test_files": len(tests),

            "declared_test_methods": sum(
                test["test_method_count"]
                for test in tests
            ),

            "lifecycle_functions": len(
                lifecycle_rules
            ),

            "ai_python_files": len(ai_files),

            "benchmark_files": len(
                benchmark_inventory
            ),

            "api_operations_by_tag": dict(
                sorted(tags.items())
            ),
        },

        "api_operations": operations,
        "backend_modules": backend_modules,
        "frontend_modules": frontend_modules,
        "tests": tests,
        "lifecycle_rules": lifecycle_rules,
        "ai_files": ai_files,

        "benchmark_inventory":
            benchmark_inventory,

        "benchmark_coverage":
            benchmark_coverage,
    }

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT.write_text(
        json.dumps(
            inventory,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print("=" * 60)
    print("S07 PLATFORM INVENTORY")
    print("=" * 60)

    print(
        "Branch:",
        inventory["repository"]["branch"],
    )

    print(
        "Commit:",
        inventory["repository"]["commit"],
    )

    for name, value in inventory[
        "summary"
    ].items():

        if not isinstance(value, dict):
            print(f"{name}: {value}")

    print("\nBenchmark coverage:")

    for group in benchmark_coverage:

        print(
            f"  {group['provider']} | "
            f"{group['model_directory']}"
        )

        print(
            f"    Files: "
            f"{group['result_files']}"
        )

        print(
            f"    Unique runs: "
            f"{group['unique_test_case_runs']}"
        )

        print(
            f"    Repeated run labels: "
            f"{group['repeated_run_labels']}"
        )

    print(f"\nInventory file: {OUTPUT}")

    print("\nS07 PLATFORM INVENTORY: COMPLETE")


if __name__ == "__main__":
    main()

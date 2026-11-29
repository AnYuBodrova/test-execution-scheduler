from pathlib import Path

from .models import Test


def discover_tests(tests_path):
    """Discover test files beneath a directory."""
    path = Path(tests_path)

    if not path.exists():
        raise FileNotFoundError(f"Path {tests_path} does not exist")

    if not path.is_dir():
        raise NotADirectoryError(f"Path {tests_path} is not a directory")

    tests = []

    test_files = sorted(set(path.rglob("test_*.py")) | set(path.rglob("*_test.py")))

    for file_path in test_files:
        test_name = file_path.stem
        test = Test(name=test_name, path=str(file_path.resolve()))
        tests.append(test)

    return tests

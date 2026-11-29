from pathlib import Path

from scheduler.discovery import discover_tests


def test_discover_tests(tmp_path):
    test_dir = tmp_path / "tests"
    test_dir.mkdir()

    (test_dir / "test_example1.py").touch()
    (test_dir / "example_test2.py").touch()
    (test_dir / "example3_test.py").touch()

    discovered_tests = discover_tests(str(test_dir))

    discovered_test_names = {test.name for test in discovered_tests}
    expected_test_names = {"test_example1", "example3_test"}

    assert discovered_test_names == expected_test_names

import sys

from scheduler.cli import main


def test_cli_returns_zero_for_passing_test(tmp_path, monkeypatch):
    test_file = tmp_path / "test_pass.py"
    test_file.write_text("def test_pass():\n    assert True\n")
    monkeypatch.setattr(
        sys,
        "argv",
        ["scheduler", "--tests_path", str(tmp_path)],
    )

    assert main() == 0


def test_cli_returns_nonzero_for_failing_test(tmp_path, monkeypatch):
    test_file = tmp_path / "test_fail.py"
    test_file.write_text("def test_fail():\n    assert False\n")
    monkeypatch.setattr(
        sys,
        "argv",
        ["scheduler", "--tests_path", str(tmp_path)],
    )

    assert main() == 1

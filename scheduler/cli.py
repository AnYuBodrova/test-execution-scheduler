from argparse import ArgumentParser

from .discovery import discover_tests
from .models import ExecutionStatus
from .scheduler import Scheduler
from .worker import Worker


def main():
    """Run the scheduler from command-line arguments."""
    parser = ArgumentParser()
    parser.add_argument("--tests_path", required=True)
    args = parser.parse_args()

    path = args.tests_path

    tests = discover_tests(path)

    if not tests:
        print(f"No test files found in {path}")
        return 0

    scheduler = Scheduler(tests, [Worker()], tests_path=path)
    scheduler.run()

    results = scheduler.get_execution_results()

    for test_id, status in results.items():
        test = scheduler.tests_by_id[test_id]
        execution = scheduler.executions[test_id]
        unsuccessful_attempt_statuses = {
            ExecutionStatus.ERROR,
            ExecutionStatus.FAILED,
            ExecutionStatus.TIMEOUT,
        }
        if status in unsuccessful_attempt_statuses:
            if execution.attempts:
                print(execution.attempts[-1].error_message)
        print(f"{test.name}: {status.value}")

    print(f"\nTotal execution time: {scheduler.duration:.2f} seconds")

    unsuccessful_statuses = {
        ExecutionStatus.FAILED,
        ExecutionStatus.ERROR,
        ExecutionStatus.TIMEOUT,
        ExecutionStatus.SKIPPED,
        ExecutionStatus.UNASSIGNABLE,
    }
    return (
        1 if any(status in unsuccessful_statuses for status in results.values()) else 0
    )

import subprocess
import sys
import time

from .dependency_graph import DependencyGraph
from .models import ExecutionStatus, TestAttempt, TestExecution, WorkerStatus


class Scheduler:
    """Coordinate test dependencies, workers, attempts, and retries."""

    def __init__(self, tests, workers=None, max_retries=None, tests_path=None):
        self.tests = tests
        self.graph = DependencyGraph(tests)
        self.executions = {}
        self.workers = (
            {} if workers is None else {worker.id: worker for worker in workers}
        )
        self.tests_by_id = self.graph.tests_by_id
        self.max_retries = 2 if max_retries is None else max_retries
        self.duration = None
        self.tests_path = tests_path

        if type(self.max_retries) is not int or self.max_retries < 0:
            raise ValueError("max_retries should be non-negative integer")

    def create_executions(self):
        """Initialize execution records and reset worker availability."""
        self.executions = {}
        for worker in self.workers.values():
            worker.release()

        for test in self.tests:
            execution = TestExecution(test.id)
            if not test.enabled or test.deleted:
                execution.skip()
            self.executions[execution.test_id] = execution

    def get_execution_results(self):
        """Return a mapping of test IDs to execution statuses."""
        execution_results = {}
        for execution in self.executions.values():
            execution_results[execution.test_id] = execution.status
        return execution_results

    def skip_blocked_tests(self):
        """Skip tests whose dependencies did not complete successfully."""
        skipped_tests = self.graph.get_skipped_tests(
            self.tests,
            self.get_execution_results(),
        )

        for test in skipped_tests:
            self.executions[test.id].skip()

    def find_available_worker(self, test):
        """Return an idle worker compatible with the test operating systems."""
        for worker in self.workers.values():
            if worker.status == WorkerStatus.IDLE and set(worker.os) & set(test.os):
                return worker

        return None

    def assign_execution(self, test):
        """Assign a test execution to a compatible idle worker."""
        execution = self.executions[test.id]

        if execution.worker_id is not None:
            return False

        worker = self.find_available_worker(test)

        if worker is None:
            return False

        execution.assigned(worker.id)
        worker.assign(execution)

        return True

    def schedule_ready_tests(self):
        """Assign all currently ready tests to available workers."""
        execution_results = self.get_execution_results()
        ready_tests = self.graph.get_ready_tests(self.tests, execution_results)

        assigned_tests = []

        for test in ready_tests:
            if self.assign_execution(test):
                assigned_tests.append(self.executions[test.id])

        return assigned_tests

    def get_worker(self, worker_id):
        """Return the worker with the given ID."""
        return self.workers.get(worker_id)

    def should_retry(self, execution):
        """Return whether an unsuccessful execution has retries remaining."""
        try:
            attempt = execution.attempts[-1]
        except IndexError:
            raise ValueError("Cannot retry execution without any attempts")

        status = attempt.status

        if status not in {
            ExecutionStatus.FAILED,
            ExecutionStatus.ERROR,
            ExecutionStatus.TIMEOUT,
        }:
            return False

        test = self.tests_by_id[execution.test_id]

        if test.max_retries is not None:
            retries = test.max_retries
        else:
            retries = self.max_retries

        # One initial attempt plus the configured number of retries is allowed.
        if len(execution.attempts) > retries:
            return False

        return True

    def start_execution(self, test):
        """Create and start an attempt for an assigned test."""
        execution = self.executions[test.id]

        if execution.status != ExecutionStatus.ASSIGNED:
            return False

        attempt = TestAttempt()

        attempt.worker_id = execution.worker_id
        execution.attempts.append(attempt)
        attempt.start()
        execution.start()

        return True

    def finish_execution(self, test, status, error_message=None):
        """Finish an attempt, scheduling a retry or a terminal status."""
        execution = self.executions[test.id]

        if execution.status != ExecutionStatus.RUNNING:
            return False

        attempt = execution.attempts[-1]
        worker = self.get_worker(execution.worker_id)

        if worker is None:
            return False

        attempt.finish(status, error_message)

        if self.should_retry(execution):
            execution.status = ExecutionStatus.WAITING
        else:
            execution.finish(status)

        worker.release()
        execution.worker_id = None

        return True

    def execute_test(self, test):
        """Run a test file with pytest and return its status and error."""
        execution = self.executions[test.id]

        if execution.status != ExecutionStatus.RUNNING:
            return False

        error = None

        try:
            result = subprocess.run(
                [sys.executable, "-m", "pytest", test.path],
                capture_output=True,
                text=True,
                timeout=test.timeout,
                cwd=self.tests_path,
            )

            if result.returncode == 0:
                status = ExecutionStatus.PASSED
            elif result.returncode == 1:
                status = ExecutionStatus.FAILED
                error = result.stdout + result.stderr
            else:
                status = ExecutionStatus.ERROR
                error = result.stdout + result.stderr

        except subprocess.TimeoutExpired as e:
            status = ExecutionStatus.TIMEOUT
            error = f"Test execution timed out: {e}"

        except (
            OSError,
            subprocess.SubprocessError,
            UnicodeError,
            ValueError,
        ) as e:
            status = ExecutionStatus.ERROR
            error = str(e)

        return status, error

    def run(self):
        """Execute all schedulable tests until they reach terminal states."""
        start_time = time.perf_counter()

        if self.graph.has_cycles(self.tests):
            raise ValueError("Test dependency graph contains a cycle")

        self.create_executions()

        while True:
            self.skip_blocked_tests()

            assigned = self.schedule_ready_tests()

            if not assigned:
                unassigned = False

                for test in self.tests:
                    execution = self.executions[test.id]

                    if execution.status == ExecutionStatus.WAITING:
                        execution.status = ExecutionStatus.UNASSIGNABLE
                        unassigned = True

                if unassigned:
                    finish_time = time.perf_counter()
                    self.duration = finish_time - start_time
                    raise RuntimeError("Could not assign tests")

                break

            for execution in assigned:
                test = self.tests_by_id[execution.test_id]

                self.start_execution(test)

                status, error = self.execute_test(test)

                self.finish_execution(test, status, error)

        finish_time = time.perf_counter()
        self.duration = finish_time - start_time

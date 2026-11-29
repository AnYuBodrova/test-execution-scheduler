from datetime import datetime
from enum import Enum


class ExecutionStatus(str, Enum):
    """Define lifecycle and attempt states."""

    WAITING = "WAITING"
    ASSIGNED = "ASSIGNED"
    RUNNING = "RUNNING"
    PASSED = "PASSED"
    FAILED = "FAILED"
    ERROR = "ERROR"
    TIMEOUT = "TIMEOUT"
    SKIPPED = "SKIPPED"
    UNASSIGNABLE = "UNASSIGNABLE"


class WorkerStatus(str, Enum):
    """Define worker availability states."""

    IDLE = "IDLE"
    BUSY = "BUSY"


class OperatingSystem(str, Enum):
    """Define the operating systems supported by test workers."""

    LINUX = "Linux"
    WINDOWS = "Windows"


class Test:
    """Define a test and its execution requirements."""

    __test__ = False

    _next_id = 1

    def __init__(
        self,
        name,
        path=None,
        os=None,
        dependencies=None,
        timeout=None,
        enabled=None,
        max_retries=None,
    ):
        self.id = Test._next_id
        Test._next_id += 1
        self.name = name
        self.path = path
        if os is None:
            self.os = [OperatingSystem.LINUX, OperatingSystem.WINDOWS]
        elif isinstance(os, (str, OperatingSystem)):
            self.os = [OperatingSystem(os)]
        else:
            self.os = [OperatingSystem(value) for value in os]
        self.dependencies = [] if dependencies is None else list(dependencies)
        self.timeout = 600 if timeout is None else timeout
        self.enabled = True if enabled is None else enabled
        self.deleted = False
        self.max_retries = max_retries

        if self.max_retries is not None:
            if type(self.max_retries) is not int or self.max_retries < 0:
                raise ValueError("max_retries should be non-negative integer")

    def disable(self):
        """Prevent the test from being scheduled."""
        self.enabled = False

    def enable(self):
        """Allow the test to be scheduled."""
        self.enabled = True

    def delete(self):
        """Mark the test as deleted."""
        self.deleted = True


class TestExecution:
    """Track the lifecycle and attempts for one test."""

    __test__ = False

    _next_id = 1

    def __init__(self, test_id):
        self.id = TestExecution._next_id
        TestExecution._next_id += 1
        self.test_id = test_id
        self.status = ExecutionStatus.WAITING
        self.worker_id = None
        self.attempts = []

    def assigned(self, worker_id):
        """Record assignment to a worker."""
        self.worker_id = worker_id
        self.status = ExecutionStatus.ASSIGNED

    def start(self):
        """Mark the test execution as running."""
        self.status = ExecutionStatus.RUNNING

    def finish(self, status):
        """Set the final execution status."""
        self.status = ExecutionStatus(status)

    def skip(self):
        """Mark the test execution as skipped."""
        self.status = ExecutionStatus.SKIPPED


class TestAttempt:
    """Track timing and outcome for one execution attempt."""

    __test__ = False

    _next_id = 1

    def __init__(self):
        self.id = TestAttempt._next_id
        TestAttempt._next_id += 1
        self.status = ExecutionStatus.WAITING
        self.worker_id = None
        self.started_at = None
        self.finished_at = None
        self.duration = None
        self.error_message = None

    def start(self):
        """Mark the attempt as running and record its start time."""
        self.status = ExecutionStatus.RUNNING
        self.started_at = datetime.now()

    def finish(self, status, error_message=None):
        """Record the attempt outcome and elapsed duration."""
        self.status = ExecutionStatus(status)
        self.error_message = error_message
        self.finished_at = datetime.now()
        self.duration = self.finished_at - self.started_at

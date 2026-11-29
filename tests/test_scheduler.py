import pytest

from scheduler.models import (
    ExecutionStatus,
    OperatingSystem,
    Test,
    WorkerStatus,
)
from scheduler.scheduler import Scheduler
from scheduler.worker import Worker


def test_skip_blocked_tests():
    test_a = Test("A")
    test_b = Test("B", dependencies=[test_a.id])
    test_c = Test("C", dependencies=[test_b.id])
    test_d = Test("D")

    scheduler = Scheduler([test_a, test_b, test_c, test_d])
    scheduler.create_executions()

    a_exec = scheduler.executions[test_a.id]
    a_exec.start()
    a_exec.finish(ExecutionStatus.FAILED)

    scheduler.skip_blocked_tests()

    assert scheduler.executions[test_a.id].status == ExecutionStatus.FAILED
    assert scheduler.executions[test_b.id].status == ExecutionStatus.SKIPPED
    assert scheduler.executions[test_c.id].status == ExecutionStatus.SKIPPED
    assert scheduler.executions[test_d.id].status == ExecutionStatus.WAITING


def test_skip_blocked_tests_multiple_dependencies():
    test_a = Test("A")
    test_b = Test("B")
    test_c = Test("C", dependencies=[test_a.id, test_b.id])
    test_d = Test("D", dependencies=[test_c.id])

    tests = [test_a, test_b, test_c, test_d]
    scheduler = Scheduler(tests)

    scheduler.create_executions()

    a_exec = scheduler.executions[test_a.id]
    a_exec.start()
    a_exec.finish(ExecutionStatus.PASSED)

    b_exec = scheduler.executions[test_b.id]
    b_exec.start()
    b_exec.finish(ExecutionStatus.FAILED)

    scheduler.skip_blocked_tests()

    assert scheduler.executions[test_a.id].status == ExecutionStatus.PASSED
    assert scheduler.executions[test_b.id].status == ExecutionStatus.FAILED
    assert scheduler.executions[test_c.id].status == ExecutionStatus.SKIPPED
    assert scheduler.executions[test_d.id].status == ExecutionStatus.SKIPPED


def test_get_execution_results():
    test_a = Test("A")
    test_b = Test("B")

    scheduler = Scheduler([test_a, test_b])
    scheduler.create_executions()

    a_exec = scheduler.executions[test_a.id]
    a_exec.start()
    a_exec.finish(ExecutionStatus.PASSED)

    execution_results = scheduler.get_execution_results()

    assert execution_results == {
        test_a.id: ExecutionStatus.PASSED,
        test_b.id: ExecutionStatus.WAITING,
    }


def test_create_executions():
    test_a = Test("A")
    test_b = Test("B", dependencies=[test_a.id])
    test_c = Test("C", dependencies=[test_b.id])
    test_d = Test("D")

    tests = [test_a, test_b, test_c, test_d]
    scheduler = Scheduler(tests)

    scheduler.create_executions()

    assert len(scheduler.executions) == len(tests)

    for test in tests:
        execution = scheduler.executions[test.id]
        assert execution.test_id == test.id
        assert execution.status == ExecutionStatus.WAITING
        assert execution.worker_id is None
        assert execution.attempts == []


@pytest.mark.parametrize(
    "worker_os, test_os, worker_status, expected",
    [
        (
            [OperatingSystem.LINUX, OperatingSystem.WINDOWS],
            [OperatingSystem.LINUX],
            WorkerStatus.IDLE,
            True,
        ),
        ([OperatingSystem.LINUX], [OperatingSystem.WINDOWS], WorkerStatus.IDLE, False),
        (
            [OperatingSystem.LINUX, OperatingSystem.WINDOWS],
            [OperatingSystem.WINDOWS],
            WorkerStatus.IDLE,
            True,
        ),
        ([OperatingSystem.LINUX], [OperatingSystem.LINUX], WorkerStatus.BUSY, False),
        (
            [OperatingSystem.LINUX, OperatingSystem.WINDOWS],
            [OperatingSystem.LINUX, OperatingSystem.WINDOWS],
            WorkerStatus.IDLE,
            True,
        ),
    ],
)
def test_find_available_worker(worker_os, test_os, worker_status, expected):
    test = Test("A", os=test_os)
    worker = Worker(os=worker_os, status=worker_status)

    scheduler = Scheduler([test], workers=[worker])

    result = scheduler.find_available_worker(test)

    if expected:
        assert result == worker
    else:
        assert result is None


def test_assign_execution_positive():
    test = Test("A", os=[OperatingSystem.LINUX])
    worker = Worker(os=[OperatingSystem.LINUX], status=WorkerStatus.IDLE)

    scheduler = Scheduler([test], workers=[worker])
    scheduler.create_executions()

    assert scheduler.assign_execution(test)

    assert worker.current_execution is scheduler.executions[test.id]
    assert worker.status == WorkerStatus.BUSY


def test_assign_execution_negative():
    test = Test("A", os=[OperatingSystem.LINUX])
    worker = Worker(os=[OperatingSystem.WINDOWS], status=WorkerStatus.IDLE)

    scheduler = Scheduler([test], workers=[worker])
    scheduler.create_executions()

    assert not scheduler.assign_execution(test)

    assert scheduler.executions[test.id].status == ExecutionStatus.WAITING
    assert scheduler.executions[test.id].worker_id is None
    assert worker.status == WorkerStatus.IDLE


def test_schedule_ready_tests_multiple_workers():
    test_a = Test("A", os=[OperatingSystem.LINUX])
    test_b = Test("B", os=[OperatingSystem.LINUX])

    worker_1 = Worker(os=[OperatingSystem.LINUX])
    worker_2 = Worker(os=[OperatingSystem.LINUX])

    scheduler = Scheduler([test_a, test_b], workers=[worker_1, worker_2])
    scheduler.create_executions()
    result_execution = scheduler.schedule_ready_tests()

    assert scheduler.executions[test_a.id].worker_id == worker_1.id
    assert scheduler.executions[test_b.id].worker_id == worker_2.id
    assert scheduler.executions[test_a.id].status == ExecutionStatus.ASSIGNED
    assert scheduler.executions[test_b.id].status == ExecutionStatus.ASSIGNED
    assert worker_1.status == WorkerStatus.BUSY
    assert worker_2.status == WorkerStatus.BUSY
    assert result_execution == [
        scheduler.executions[test_a.id],
        scheduler.executions[test_b.id],
    ]


def test_schedule_ready_tests_insufficient_workers():
    test_a = Test("A", os=[OperatingSystem.LINUX])
    test_b = Test("B", os=[OperatingSystem.LINUX])

    worker = Worker(os=[OperatingSystem.LINUX])

    scheduler = Scheduler([test_a, test_b], workers=[worker])
    scheduler.create_executions()
    result_execution = scheduler.schedule_ready_tests()

    assert scheduler.executions[test_a.id].worker_id == worker.id
    assert scheduler.executions[test_a.id].status == ExecutionStatus.ASSIGNED
    assert scheduler.executions[test_b.id].worker_id is None
    assert scheduler.executions[test_b.id].status == ExecutionStatus.WAITING
    assert worker.status == WorkerStatus.BUSY
    assert result_execution == [scheduler.executions[test_a.id]]


def test_schedule_ready_tests_incompatible_os():
    test_a = Test("A", os=[OperatingSystem.LINUX])
    test_b = Test("B", os=[OperatingSystem.WINDOWS])

    worker = Worker(os=[OperatingSystem.LINUX])

    scheduler = Scheduler([test_a, test_b], workers=[worker])
    scheduler.create_executions()
    result_execution = scheduler.schedule_ready_tests()

    assert scheduler.executions[test_a.id].worker_id is not None
    assert scheduler.executions[test_a.id].status == ExecutionStatus.ASSIGNED
    assert scheduler.executions[test_b.id].worker_id is None
    assert scheduler.executions[test_b.id].status == ExecutionStatus.WAITING
    assert worker.status == WorkerStatus.BUSY
    assert result_execution == [scheduler.executions[test_a.id]]


def test_schedule_ready_tests_does_not_assign_execution_twice():
    test = Test("A", os=[OperatingSystem.WINDOWS])
    worker = Worker(os=[OperatingSystem.WINDOWS])

    scheduler = Scheduler([test], [worker])
    scheduler.create_executions()
    result_execution = scheduler.schedule_ready_tests()

    assert scheduler.executions[test.id].worker_id == worker.id
    assert scheduler.executions[test.id].status == ExecutionStatus.ASSIGNED
    assert worker.status == WorkerStatus.BUSY
    assert result_execution == [scheduler.executions[test.id]]

    result_repeated_execution = scheduler.schedule_ready_tests()
    assert scheduler.executions[test.id].worker_id == worker.id
    assert scheduler.executions[test.id].status == ExecutionStatus.ASSIGNED
    assert worker.status == WorkerStatus.BUSY
    assert result_repeated_execution == []

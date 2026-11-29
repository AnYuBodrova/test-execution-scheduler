import textwrap
from pathlib import Path

import pytest

import scheduler.scheduler as scheduler_module
from scheduler.models import (
    ExecutionStatus,
    Test,
    WorkerStatus,
)
from scheduler.scheduler import Scheduler
from scheduler.worker import Worker


def test_scheduler_start_finish_execution():
    test = Test("A")
    worker = Worker()

    scheduler = Scheduler([test], [worker])

    scheduler.create_executions()

    assert scheduler.assign_execution(test)
    assert scheduler.start_execution(test)

    assert scheduler.executions[test.id].status == ExecutionStatus.RUNNING
    assert scheduler.executions[test.id].worker_id == worker.id
    assert worker.status == WorkerStatus.BUSY
    assert worker.current_execution is scheduler.executions[test.id]

    assert scheduler.finish_execution(test, ExecutionStatus.PASSED)

    assert scheduler.executions[test.id].status == ExecutionStatus.PASSED
    assert scheduler.executions[test.id].worker_id is None
    assert worker.status == WorkerStatus.IDLE
    assert worker.current_execution is None


def test_scheduler_reschedules_after_execution():
    test_a = Test("A")
    test_b = Test("B")
    test_c = Test("C")

    worker_1 = Worker()
    worker_2 = Worker()

    scheduler = Scheduler([test_a, test_b, test_c], [worker_1, worker_2])

    scheduler.create_executions()

    assigned = scheduler.schedule_ready_tests()

    assert len(assigned) == 2
    assert assigned[0] is scheduler.executions[test_a.id]
    assert assigned[1] is scheduler.executions[test_b.id]

    assert scheduler.executions[test_a.id].worker_id == worker_1.id
    assert scheduler.executions[test_b.id].worker_id == worker_2.id

    assert scheduler.start_execution(test_a)

    assert scheduler.executions[test_a.id].status == ExecutionStatus.RUNNING
    assert worker_1.status == WorkerStatus.BUSY
    assert worker_1.current_execution is scheduler.executions[test_a.id]

    assert scheduler.finish_execution(test_a, ExecutionStatus.PASSED)

    assert scheduler.executions[test_a.id].status == ExecutionStatus.PASSED
    assert scheduler.executions[test_a.id].worker_id is None
    assert worker_1.status == WorkerStatus.IDLE
    assert worker_1.current_execution is None

    second_assigned = scheduler.schedule_ready_tests()

    assert len(second_assigned) == 1
    assert second_assigned[0] is scheduler.executions[test_c.id]

    assert scheduler.executions[test_c.id].worker_id == worker_1.id
    assert scheduler.executions[test_b.id].worker_id == worker_2.id


def test_scheduler_run_executes_pytest_files(tmp_path):
    pass_file = tmp_path / "test_pass.py"
    fail_file = tmp_path / "test_fail.py"

    pass_file.write_text(textwrap.dedent("""
        def test_pass_example():
            assert True
    """))

    fail_file.write_text(textwrap.dedent("""
        def test_fail_example():
            assert False
    """))

    test_pass = Test("Pass", path=str(pass_file))
    test_fail = Test("Fail", path=str(fail_file))

    worker = Worker()
    scheduler = Scheduler([test_pass, test_fail], [worker])

    scheduler.run()

    assert scheduler.executions[test_pass.id].status == ExecutionStatus.PASSED
    assert scheduler.executions[test_fail.id].status == ExecutionStatus.FAILED

    assert worker.status == WorkerStatus.IDLE
    assert worker.current_execution is None


def test_scheduler_run_respects_dependencies(tmp_path):
    a_file = tmp_path / "test_a.py"
    b_file = tmp_path / "test_b.py"

    a_file.write_text(textwrap.dedent("""
        def test_a():
            assert True
    """))

    b_file.write_text(textwrap.dedent("""
        def test_b():
            assert True
    """))

    test_a = Test("A", path=str(a_file))
    test_b = Test("B", path=str(b_file), dependencies=[test_a.id])

    worker = Worker()
    scheduler = Scheduler([test_a, test_b], [worker])

    scheduler.run()

    assert scheduler.executions[test_a.id].status == ExecutionStatus.PASSED
    assert scheduler.executions[test_b.id].status == ExecutionStatus.PASSED

    a_attempt = scheduler.executions[test_a.id].attempts[-1]
    b_attempt = scheduler.executions[test_b.id].attempts[-1]

    assert a_attempt.finished_at <= b_attempt.started_at

    assert worker.status == WorkerStatus.IDLE
    assert worker.current_execution is None


def test_scheduler_skips_dependents_after_fail(tmp_path):
    a_file = tmp_path / "test_a.py"
    b_file = tmp_path / "test_b.py"
    c_file = tmp_path / "test_c.py"

    a_file.write_text(textwrap.dedent("""
        def test_a():
            assert False
    """))

    b_file.write_text(textwrap.dedent("""
        def test_b():
            assert True
    """))

    c_file.write_text(textwrap.dedent("""
        def test_c():
            assert True
    """))

    test_a = Test("A", path=str(a_file))
    test_b = Test("B", path=str(b_file), dependencies=[test_a.id])
    test_c = Test("C", path=str(c_file), dependencies=[test_b.id])

    worker = Worker()
    scheduler = Scheduler([test_a, test_b, test_c], [worker])

    scheduler.run()

    assert scheduler.executions[test_a.id].status == ExecutionStatus.FAILED
    assert scheduler.executions[test_b.id].status == ExecutionStatus.SKIPPED
    assert scheduler.executions[test_c.id].status == ExecutionStatus.SKIPPED

    assert scheduler.executions[test_b.id].attempts == []
    assert scheduler.executions[test_c.id].attempts == []

    assert worker.status == WorkerStatus.IDLE
    assert worker.current_execution is None


def test_scheduler_retries_failed_test(tmp_path):
    counter_file = tmp_path / "counter.txt"
    counter_file.write_text("0")

    retry_file = tmp_path / "test_retry.py"
    retry_file.write_text(textwrap.dedent(f"""
        from pathlib import Path

        def test_retry():
            counter_file = Path({str(counter_file)!r})
            count = int(counter_file.read_text())
            count += 1
            counter_file.write_text(str(count))
            assert count >= 2
    """))

    test = Test("Retry", path=str(retry_file))
    worker = Worker()
    scheduler = Scheduler([test], [worker])

    scheduler.run()

    execution = scheduler.executions[test.id]

    assert execution.status == ExecutionStatus.PASSED
    assert len(execution.attempts) == 2
    assert [attempt.status for attempt in execution.attempts] == [
        ExecutionStatus.FAILED,
        ExecutionStatus.PASSED,
    ]
    assert counter_file.read_text() == "2"
    assert worker.status == WorkerStatus.IDLE
    assert worker.current_execution is None


def test_scheduler_custom_retries_retry_exhausted(tmp_path):
    retry_file = tmp_path / "test_retry.py"
    retry_file.write_text(textwrap.dedent(f"""
         def test_retry():
            assert False
    """))

    test = Test("Retry", path=str(retry_file), max_retries=1)
    worker = Worker()
    scheduler = Scheduler([test], [worker])

    scheduler.run()

    execution = scheduler.executions[test.id]

    assert execution.status == ExecutionStatus.FAILED
    assert len(execution.attempts) == 2
    assert [attempt.status for attempt in execution.attempts] == [
        ExecutionStatus.FAILED,
        ExecutionStatus.FAILED,
    ]
    assert worker.status == WorkerStatus.IDLE
    assert worker.current_execution is None


def test_scheduler_run_can_be_restarted(tmp_path):
    pass_file = tmp_path / "test_pass.py"
    pass_file.write_text(textwrap.dedent("""
        def test_pass():
            assert True
    """))

    test = Test("Pass", path=str(pass_file))
    worker = Worker()
    scheduler = Scheduler([test], [worker])

    scheduler.run()
    scheduler.run()

    execution = scheduler.executions[test.id]
    assert execution.status == ExecutionStatus.PASSED
    assert len(execution.attempts) == 1


def test_scheduler_rejects_circular_dependencies():
    test_a = Test("A")
    test_b = Test("B", dependencies=[test_a.id])
    test_a.dependencies.append(test_b.id)

    scheduler = Scheduler([test_a, test_b], [Worker()])

    with pytest.raises(ValueError, match="cycle"):
        scheduler.run()


def test_subprocess_launch_error_finishes_execution_and_releases_worker(
    monkeypatch,
    tmp_path,
):
    test = Test(
        "LaunchError",
        path=str(tmp_path / "test_missing.py"),
        max_retries=0,
    )
    worker = Worker()
    scheduler = Scheduler([test], [worker])
    scheduler.create_executions()

    assert scheduler.assign_execution(test)
    assert scheduler.start_execution(test)

    def raise_permission_error(*args, **kwargs):
        raise PermissionError("pytest process could not be launched")

    monkeypatch.setattr(
        scheduler_module.subprocess,
        "run",
        raise_permission_error,
    )

    status, error = scheduler.execute_test(test)
    assert status == ExecutionStatus.ERROR
    assert error == "pytest process could not be launched"
    assert scheduler.finish_execution(test, status, error)

    execution = scheduler.executions[test.id]
    assert execution.status == ExecutionStatus.ERROR
    assert execution.attempts[-1].status == ExecutionStatus.ERROR
    assert execution.worker_id is None
    assert worker.status == WorkerStatus.IDLE
    assert worker.current_execution is None

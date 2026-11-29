from scheduler.models import (
    OperatingSystem,
    Test,
    TestExecution,
    WorkerStatus,
)
from scheduler.worker import Worker


def test_init_assign_release():
    worker = Worker(os=OperatingSystem.LINUX)

    assert worker.status == WorkerStatus.IDLE
    assert worker.os == [OperatingSystem.LINUX]
    assert worker.current_execution is None

    test = Test("A")
    execution = TestExecution(test.id)

    worker.assign(execution)

    assert worker.status == WorkerStatus.BUSY
    assert worker.current_execution is execution

    worker.release()

    assert worker.status == WorkerStatus.IDLE
    assert worker.current_execution is None

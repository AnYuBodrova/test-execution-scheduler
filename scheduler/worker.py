from .models import OperatingSystem, WorkerStatus


class Worker:
    """Represent an execution resource and its availability."""

    _next_id = 1

    def __init__(self, os=None, status=None, current_execution=None):
        self.id = Worker._next_id
        Worker._next_id += 1
        if os is None:
            self.os = [OperatingSystem.LINUX, OperatingSystem.WINDOWS]
        elif isinstance(os, (str, OperatingSystem)):
            self.os = [OperatingSystem(os)]
        else:
            self.os = [OperatingSystem(value) for value in os]
        self.status = WorkerStatus.IDLE if status is None else WorkerStatus(status)
        self.current_execution = current_execution

    def assign(self, execution):
        """Assign an execution to this worker."""
        self.current_execution = execution
        self.status = WorkerStatus.BUSY

    def release(self):
        """Release this worker after an execution attempt."""
        self.current_execution = None
        self.status = WorkerStatus.IDLE

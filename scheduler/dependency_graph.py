from collections import deque

from .models import ExecutionStatus


class DependencyGraph:
    """Represent test dependencies and resolve executable or blocked tests."""

    def __init__(self, tests):
        self.dependencies = {}
        self.dependents = {}
        self.tests_by_id = {test.id: test for test in tests}

        if len(self.tests_by_id) != len(tests):
            raise ValueError("Test IDs must be unique")

        for test in tests:
            self.dependents[test.id] = []

        for test in tests:
            self.dependencies[test.id] = test.dependencies
            for dependency in test.dependencies:
                if dependency not in self.tests_by_id:
                    raise ValueError(
                        f"Test {test.id} has unknown dependency {dependency}"
                    )
                self.dependents[dependency].append(test.id)

    def can_execute(self, test_id, execution_results):
        """Return whether every dependency of a test passed."""
        return all(
            execution_results.get(dependency) == ExecutionStatus.PASSED
            for dependency in self.dependencies[test_id]
        )

    def get_ready_tests(self, tests, execution_results):
        """Return enabled, undeleted tests whose dependencies passed."""
        ready_tests = []

        for test in tests:
            status = execution_results.get(test.id)
            waiting = (
                test.id not in execution_results or status == ExecutionStatus.WAITING
            )
            if (
                waiting
                and test.enabled
                and not test.deleted
                and self.can_execute(test.id, execution_results)
            ):
                ready_tests.append(test)

        return ready_tests

    def get_skipped_tests(self, tests, execution_results):
        """Return tests blocked by an unsuccessful dependency."""
        blocked_tests = set()
        failed_statuses = {
            ExecutionStatus.FAILED,
            ExecutionStatus.ERROR,
            ExecutionStatus.TIMEOUT,
            ExecutionStatus.SKIPPED,
            ExecutionStatus.UNASSIGNABLE,
        }
        queue = deque()

        for test in tests:
            if any(
                execution_results.get(dependency) in failed_statuses
                for dependency in self.dependencies[test.id]
            ):
                queue.append(test.id)

        # Traversal is needed because descendants must also be skipped.
        while queue:
            test_id = queue.popleft()
            test = self.tests_by_id[test_id]
            if test in blocked_tests:
                continue

            blocked_tests.add(test)
            queue.extend(self.dependents[test_id])

        return blocked_tests

    def has_cycles(self, tests):
        """Return whether the dependency graph contains a cycle."""
        visited = set()
        visiting = set()

        def dfs(test_id):
            if test_id in visiting:
                return True
            if test_id in visited:
                return False

            visiting.add(test_id)

            for dependency in self.dependencies[test_id]:
                if dfs(dependency):
                    return True

            visiting.remove(test_id)
            visited.add(test_id)

            return False

        for test in tests:
            if test.id not in visited:
                if dfs(test.id):
                    return True

        return False

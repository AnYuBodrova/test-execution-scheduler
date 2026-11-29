# Test Execution Scheduler

## Overview

Test Execution Scheduler is a Python project that discovers pytest files, resolves test dependencies, assigns tests to local workers, executes them with pytest, and reports their final statuses.

The implementation is intentionally small and is intended to demonstrate scheduling concepts for a test infrastructure. It manages in-memory test, worker, and execution state while using subprocesses to run pytest.

## Implemented Features

- Recursive discovery of Python test files matching `test_*.py` or `*_test.py`
- Dependency graph construction, validation, cycle detection, and blocked-test propagation
- Worker assignment based on operating system compatibility
- Sequential test execution through local Python subprocesses
- Execution attempt tracking
- Retries for failed, errored, and timed-out attempts
- Per-test timeout and retry overrides
- Execution timing and final CLI status reporting
- Explicit `ExecutionStatus`, `WorkerStatus`, and `OperatingSystem` enums

## Architecture

The project is organized around the following components.

### `Test`

`Test` in `scheduler/models.py` represents a test definition. It stores:

- A generated numeric ID
- A name
- An optional test file path
- Supported operating systems
- Test dependencies
- Timeout
- Enabled and deleted flags
- An optional maximum retry count

The default operating systems are `OperatingSystem.LINUX` and `OperatingSystem.WINDOWS`. The default timeout is 600 seconds, tests are enabled by default, and `max_retries` is `None` unless explicitly set.

### `TestExecution`

`TestExecution` represents the complete lifecycle of one test. It stores the test ID, final execution status, assigned worker ID, and the list of `TestAttempt` objects.

Its status transitions are handled through `assigned()`, `start()`, `finish()`, and `skip()`.

### `TestAttempt`

`TestAttempt` represents one execution attempt. It records:

- Attempt status
- Worker ID
- Start and finish timestamps
- Duration
- Error message

### `Worker`

`Worker` represents a local execution resource. It has an ID, supported operating systems, an availability status, and an optional current execution.

The default worker supports both Linux and Windows. A worker is set to `BUSY` while it is assigned an execution and returns to `IDLE` after the attempt finishes or is released.

### `Scheduler`

`Scheduler` coordinates the complete execution process:

- Builds the dependency graph
- Creates `TestExecution` records
- Finds and assigns compatible idle workers
- Starts attempts
- Runs pytest subprocesses
- Processes retry conditions
- Releases workers
- Marks blocked tests as skipped
- Measures the total execution duration

The global default retry limit is 2. A test-level `max_retries` value overrides this default. Discovery sets no per-test retry limit, so discovered tests use the scheduler's global default.

### `DependencyGraph`

`DependencyGraph` maps tests to their dependencies and dependents. It:

- Validates that dependency IDs exist
- Rejects duplicate test IDs
- Detects cycles using depth-first traversal
- Finds tests whose dependencies have all passed
- Propagates blocked status through dependent tests using breadth-first traversal

### Status Enums

`ExecutionStatus` defines lifecycle states:

- `WAITING`
- `ASSIGNED`
- `RUNNING`
- `PASSED`
- `FAILED`
- `ERROR`
- `TIMEOUT`
- `SKIPPED`
- `UNASSIGNABLE`

`WorkerStatus` defines worker availability:

- `IDLE`
- `BUSY`

`OperatingSystem` defines the supported operating system values:

- `LINUX`, with the external value `"Linux"`
- `WINDOWS`, with the external value `"Windows"`

These enums use string values for compatibility with existing status and operating system representations.

## Execution Flow

1. The CLI receives a tests directory.
2. `discover_tests()` recursively searches it for files matching `test_*.py` or `*_test.py`.
3. Each discovered file becomes a `Test` with its resolved absolute path.
4. `Scheduler` validates the dependency graph and creates one `TestExecution` per test.
5. Disabled or deleted tests are marked `SKIPPED`.
6. Tests whose dependencies failed, errored, timed out, were skipped, or could not be assigned are propagated through `DependencyGraph` and skipped.
7. The scheduler finds enabled, undeleted tests with passed dependencies and no current execution.
8. It assigns each ready test to an `IDLE` worker that supports at least one of the test's operating systems.
9. A `TestAttempt` is created and started.
10. The test file is executed by a subprocess running `python -m pytest <test_path>`.
11. A return code of 0 produces `PASSED`, return code 1 produces `FAILED`, and other return codes produce `ERROR`.
12. Subprocess timeouts produce `TIMEOUT`. Launch and subprocess-related exceptions produce `ERROR`.
13. When a failed, errored, or timed-out attempt is eligible for a retry, `finish_execution()` sets the `TestExecution` status back to `WAITING`.
14. The scheduler releases the worker and sets it back to `IDLE`, making it available for other assignments.
15. The test can be assigned to any compatible available worker. A retry is not guaranteed to use the same worker.
16. `start_execution()` creates a new `TestAttempt` for the retry and starts the next attempt.
17. After retries are exhausted, the final attempt status becomes the overall execution status.
18. The scheduler continues until no further assignments are possible. Tests that remain `WAITING` are marked `UNASSIGNABLE` and cause `RuntimeError`.

Execution is sequential: although the scheduler assigns a batch of ready tests, it starts and waits for each assigned test in the batch before continuing.

## Dependency Resolution

A test is ready when:

- It is enabled and not deleted
- It is waiting or has not yet created an execution record
- Every direct dependency has status `PASSED`

A test is skipped when a direct dependency has status `FAILED`, `ERROR`, `TIMEOUT`, `SKIPPED`, or `UNASSIGNABLE`. The same status is propagated to all transitive dependents.

`can_execute()` checks all direct dependencies by evaluating every dependency ID with `ExecutionStatus.PASSED`; all dependencies must pass for the test to become ready.

`get_skipped_tests()` uses breadth-first traversal implemented with `collections.deque` to propagate blocking through subsequent dependent tests. `has_cycles()` uses depth-first search to detect cycles in the dependency graph.

The dependency graph rejects unknown dependency IDs and circular dependencies.

## Retry and Timeout Handling

The retry limit is:

- The test's `max_retries` value, if it is not `None`
- Otherwise, the `Scheduler.max_retries` value

The scheduler default is 2 retries, for up to three total attempts. Retries apply only to `FAILED`, `ERROR`, and `TIMEOUT` statuses.

The timeout is the test's `timeout` value, defaulting to 600 seconds. It is passed to `subprocess.run()` and applies to each attempt. A timeout produces `TIMEOUT` and includes timeout details in the attempt's error message.

## CLI Usage

The CLI requires a directory containing discovered test files:

```bash
python -m scheduler --tests_path tests
```

For example, with a directory such as `tests/`:

```text
tests/
├── test_api.py
├── test_calculator.py
└── nested/
    └── test_utils.py
```

The CLI creates one local worker and runs the scheduler. It prints the error message from the final unsuccessful attempt where available, then prints each test name and final status:

```text
test_api: PASSED
test_calculator: FAILED

Total execution time: 1.23 seconds
```

The process exits with:

- `0` when no tests are found or no unsuccessful status is reported
- `1` when a result is `FAILED`, `ERROR`, `TIMEOUT`, `SKIPPED`, or `UNASSIGNABLE`

`SKIPPED` is currently an unsuccessful status to the CLI. The project does not implement a separate mechanism for an intentionally skipped test that is treated as successful.

In the current implementation, tests with `enabled=False` or `deleted=True` are assigned `SKIPPED` by `Scheduler.create_executions()`, just like tests skipped because a dependency failed. Both cases cause the overall CLI run to return exit code `1`.

This is a known current limitation. A planned future improvement is to distinguish intentionally disabled or deleted tests from dependency-blocked tests, so intentionally disabled tests do not cause the overall test run to fail.

The CLI does not expose retry, timeout, worker, or operating system options as command-line arguments.

## Test Discovery

`discover_tests()` recursively searches the supplied directory with `Path.rglob()`:

- `test_*.py`
- `*_test.py`

Files matching both patterns are deduplicated. Discovered tests receive:

- Their file stem as the test name
- Their resolved absolute path as the test path
- The default timeout, operating systems, and retry configuration

The implementation does not infer dependencies or metadata from pytest source files.

## Project Structure

```text
.
├── scheduler/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py
│   ├── dependency_graph.py
│   ├── discovery.py
│   ├── models.py
│   ├── scheduler.py
│   └── worker.py
├── tests/
│   ├── test_cli.py
│   ├── test_dependencies.py
│   ├── test_discovery.py
│   ├── test_scheduler.py
│   ├── test_scheduler_integration.py
│   └── test_worker.py
└── README.md
```

## Configuration Options

The implemented constructors expose the following options:

| Component | Option | Default |
|---|---|---|
| `Test` | `os` | Linux and Windows |
| `Test` | `timeout` | 600 seconds |
| `Test` | `enabled` | `True` |
| `Test` | `dependencies` | Empty list |
| `Test` | `max_retries` | `None`; uses the scheduler default |
| `Worker` | `os` | Linux and Windows |
| `Worker` | `status` | `WorkerStatus.IDLE` |
| `Scheduler` | `max_retries` | 2 |
| `Scheduler` | `workers` | Empty mapping when omitted, or the provided workers |
| `Scheduler` | `tests_path` | `None` |

Per-test and scheduler options are available through the Python API. The CLI only exposes `--tests_path`.

## Current Limitations

- Test discovery depends on filename patterns: `test_*.py` and `*_test.py`.
- Test definitions and execution metadata are not loaded from CSV or JSON test plans.
- Test dependencies, operating systems, timeouts, and retries cannot be supplied to discovered CLI tests through external test plan files.
- Execution is sequential rather than parallel.
- Workers are local Python resources used to represent assignment and availability; they do not execute on remote machines.
- Distributed worker discovery and communication are not implemented.
- Worker OS values are represented, but OS compatibility does not launch tests in real isolated operating-system environments.
- Execution results and attempt history are held only in memory and are not persisted between runs.
- There is no execution history database or report export.
- The CLI supports one local worker and does not accept worker configuration.
- The CLI has no logging, scheduling-policy, or external configuration options.
- The CLI treats all `SKIPPED` tests as failures. Disabled or deleted tests are not distinguished from tests skipped because a dependency failed.
- The scheduler raises `RuntimeError("Could not assign tests")` when it cannot assign a waiting test.
- The scheduler currently reports pytest subprocess output through attempt error messages, but it does not provide a separate structured execution report.

## Future Development

The following features are planned improvements, not implemented capabilities:

- Loading structured test plans from CSV and JSON files
- Supporting external test metadata for dependencies, operating system requirements, timeouts, enabled state, deletion state, and retry settings
- Separating test definition and configuration more clearly from scheduling and execution
- Concurrent execution across multiple workers
- Remote worker support and distributed task assignment
- Worker health monitoring and failure recovery
- Persistent execution history and structured reporting
- Distinguishing intentionally disabled or deleted tests from dependency-blocked tests, so intentionally disabled tests do not cause the overall run to fail
- Improved CLI configuration and logging
- Configurable scheduling policies and extensibility

## Running Tests

From the project directory:

```bash
python -m pytest
```

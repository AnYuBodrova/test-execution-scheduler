import pytest

from scheduler.dependency_graph import DependencyGraph
from scheduler.models import ExecutionStatus, Test

test_a = Test("A")
test_b = Test("B", dependencies=[test_a.id])
test_c = Test("C")

tests_case_1 = [test_a, test_b, test_c]
results_case_1 = {}
expected_case_1 = [test_a, test_c]

test_d = Test("D")
test_e = Test("E", dependencies=[test_d.id])

tests_case_2 = [test_d, test_e]
results_case_2 = {test_d.id: ExecutionStatus.PASSED}
expected_case_2_ready = [test_e]
expected_case_2_skipped = set()

test_f = Test("F")
test_g = Test("G", dependencies=[test_f.id])

tests_case_3 = [test_f, test_g]
results_case_3 = {test_f.id: ExecutionStatus.RUNNING}
expected_case_3 = []

test_h = Test("H")
test_i = Test("I", dependencies=[test_h.id])

tests_case_4 = [test_h, test_i]
results_case_4 = {test_h.id: ExecutionStatus.FAILED}
expected_case_4_ready = []
expected_case_4_skipped = {test_i}

test_j = Test("J", enabled=False)

tests_case_5 = [test_j]
results_case_5 = {}
expected_case_5 = []

test_k = Test("K")
test_k.delete()

tests_case_6 = [test_k]
results_case_6 = {}
expected_case_6 = []

test_l = Test("L")
test_m = Test("M", dependencies=[test_l.id])

tests_case_7 = [test_l, test_m]
results_case_7 = {test_l.id: ExecutionStatus.ERROR}
expected_case_7 = {test_m}

test_n = Test("N")
test_o = Test("O", dependencies=[test_n.id])

tests_case_8 = [test_n, test_o]
results_case_8 = {test_n.id: ExecutionStatus.SKIPPED}
expected_case_8 = {test_o}

test_p = Test("P")
test_r = Test("R", dependencies=[test_p.id])
test_s = Test("S", dependencies=[test_r.id])
test_t = Test("T", dependencies=[test_s.id])

tests_case_9 = [test_p, test_r, test_s, test_t]
results_case_9 = {test_p.id: ExecutionStatus.ERROR}
expected_case_9 = {test_r, test_s, test_t}


@pytest.mark.parametrize(
    "tests, execution_results, ready_tests",
    [
        (tests_case_1, results_case_1, expected_case_1),
        (tests_case_2, results_case_2, expected_case_2_ready),
        (tests_case_3, results_case_3, expected_case_3),
        (tests_case_4, results_case_4, expected_case_4_ready),
        (tests_case_5, results_case_5, expected_case_5),
        (tests_case_6, results_case_6, expected_case_6),
    ],
)
def test_get_ready_tests(tests, execution_results, ready_tests):
    graph = DependencyGraph(tests)

    assert graph.get_ready_tests(tests, execution_results) == ready_tests


@pytest.mark.parametrize(
    "tests, execution_results, skipped_tests",
    [
        (tests_case_2, results_case_2, expected_case_2_skipped),
        (tests_case_4, results_case_4, expected_case_4_skipped),
        (tests_case_7, results_case_7, expected_case_7),
        (tests_case_8, results_case_8, expected_case_8),
        (tests_case_9, results_case_9, expected_case_9),
    ],
)
def test_get_skipped_tests(tests, execution_results, skipped_tests):
    graph = DependencyGraph(tests)

    assert graph.get_skipped_tests(tests, execution_results) == skipped_tests


def test_has_cycles():
    test_a = Test("A")
    test_b = Test("B", dependencies=[test_a.id])
    test_a.dependencies.append(test_b.id)

    tests = [test_a, test_b]
    graph = DependencyGraph(tests)

    assert graph.has_cycles(tests)


def test_has_no_cycles():
    test_a = Test("A")
    test_b = Test("B", dependencies=[test_a.id])
    test_c = Test("C", dependencies=[test_a.id])
    test_d = Test("D", dependencies=[test_b.id, test_c.id])

    tests = [test_a, test_b, test_c, test_d]
    graph = DependencyGraph(tests)

    assert not graph.has_cycles(tests)


def test_unknown_dependency():
    test_a = Test("A", dependencies=[999])

    with pytest.raises(ValueError, match="unknown dependency"):
        DependencyGraph([test_a])

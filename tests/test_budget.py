from submitfit.core.budget import BudgetItem, allocate


def test_no_limits_keeps_sizes():
    a = allocate([BudgetItem(0, 500), BudgetItem(1, 900)], None, None)
    assert a.targets == {0: 500, 1: 900} and a.feasible


def test_per_file_cap_only():
    a = allocate([BudgetItem(0, 500), BudgetItem(1, 900)], None, 700)
    assert a.targets == {0: 500, 1: 700}


def test_everything_fits_under_total():
    a = allocate([BudgetItem(0, 100), BudgetItem(1, 200)], 1000, None)
    assert a.targets == {0: 100, 1: 200} and a.feasible


def test_total_is_never_exceeded_and_is_fully_used():
    items = [BudgetItem(i, s) for i, s in enumerate([5_000_000, 3_000_000, 800_000, 12_000_000])]
    a = allocate(items, 6_000_000, None)
    assert a.feasible
    assert sum(a.targets.values()) <= 6_000_000
    assert sum(a.targets.values()) >= 6_000_000 - 4  # rounding only


def test_proportional_to_size_with_equal_priority():
    a = allocate([BudgetItem(0, 4_000_000), BudgetItem(1, 2_000_000)], 3_000_000)
    assert abs(a.targets[0] - 2_000_000) < 5 and abs(a.targets[1] - 1_000_000) < 5


def test_priority_gets_larger_share():
    a = allocate([BudgetItem(0, 2_000_000, weight=2.6), BudgetItem(1, 2_000_000, weight=0.6)], 2_000_000)
    assert a.targets[0] > a.targets[1] * 3
    assert sum(a.targets.values()) <= 2_000_000


def test_small_file_capped_at_its_size_and_surplus_redistributed():
    # The critical file's weighted share (≈1.86 MB) exceeds its own size: it is capped at
    # 1 MB (no compression needed) and the surplus flows to the other file.
    a = allocate([BudgetItem(0, 1_000_000, weight=2.6), BudgetItem(1, 10_000_000)], 9_000_000)
    assert a.targets[0] == 1_000_000
    assert a.targets[1] == 8_000_000


def test_weight_scales_kept_fraction():
    a = allocate([BudgetItem(0, 100_000, weight=2.6), BudgetItem(1, 10_000_000)], 2_000_000)
    kept_critical = a.targets[0] / 100_000
    kept_normal = a.targets[1] / 10_000_000
    assert abs(kept_critical / kept_normal - 2.6) < 0.01


def test_floors_are_respected():
    a = allocate([BudgetItem(0, 10_000_000, floor=10), BudgetItem(1, 1_000_000, floor=600_000)], 2_000_000)
    assert a.targets[1] >= 600_000
    assert sum(a.targets.values()) <= 2_000_000


def test_infeasible_when_floors_exceed_budget():
    a = allocate([BudgetItem(0, 5_000_000, floor=3_000_000), BudgetItem(1, 5_000_000, floor=3_000_000)], 4_000_000)
    assert not a.feasible
    assert a.shortfall == 2_000_000
    assert sum(a.targets.values()) <= 4_000_000


def test_incompressible_files_are_fixed_and_reduce_budget():
    a = allocate([BudgetItem(0, 1_000_000, compressible=False), BudgetItem(1, 5_000_000)], 3_000_000)
    assert a.targets[0] == 1_000_000
    assert a.targets[1] == 2_000_000


def test_incompressible_over_per_file_limit_is_infeasible():
    a = allocate([BudgetItem(0, 3_000_000, compressible=False)], None, 2_000_000)
    assert not a.feasible


def test_combined_total_and_per_file():
    items = [BudgetItem(0, 9_000_000), BudgetItem(1, 9_000_000), BudgetItem(2, 300_000)]
    a = allocate(items, 5_000_000, 2_000_000)
    assert all(t <= 2_000_000 for t in a.targets.values())
    assert a.targets[2] == 300_000
    assert sum(a.targets.values()) <= 5_000_000

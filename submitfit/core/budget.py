"""Shared-budget allocation.

Given several files and a combined size limit, decide how many bytes each file may use.

Model
-----
* Files that cannot be compressed (``compressible=False``) are fixed at their size.
* Every compressible file has a *cap* (``min(original size, per-file limit)``) — there is no
  point giving a file more than it already uses — and a *floor*, a rough estimate of the
  smallest size we can reach.
* The remaining budget is split in proportion to ``priority weight × original size``
  (bigger and more important files get more), then clamped to [floor, cap]. Bytes freed by
  clamping are redistributed among the files that are still unclamped ("water filling").

The compression engine re-runs the allocation after every finished file with the bytes
actually left over, so slack from files that compressed better than expected flows to the
files still waiting.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class BudgetItem:
    key: int
    size: int
    weight: float = 1.0
    floor: int = 0
    compressible: bool = True


@dataclass
class Allocation:
    targets: dict[int, int]
    feasible: bool
    shortfall: int = 0  # bytes by which the floors/fixed sizes exceed the budget


def allocate(items: list[BudgetItem], total: int | None, per_file: int | None = None) -> Allocation:
    caps: dict[int, int] = {}
    floors: dict[int, int] = {}
    for it in items:
        cap = it.size if per_file is None else min(it.size, per_file)
        caps[it.key] = max(0, cap)
        floors[it.key] = max(0, min(it.floor, caps[it.key]))

    targets: dict[int, int] = {}
    fixed = [it for it in items if not it.compressible]
    flexible = [it for it in items if it.compressible]
    for it in fixed:
        targets[it.key] = it.size

    if total is None:
        for it in flexible:
            targets[it.key] = caps[it.key]
        feasible = all(per_file is None or it.size <= per_file for it in fixed)
        return Allocation(targets, feasible)

    remaining = total - sum(it.size for it in fixed)
    fixed_ok = all(per_file is None or it.size <= per_file for it in fixed)

    if sum(caps[it.key] for it in flexible) <= remaining:
        for it in flexible:
            targets[it.key] = caps[it.key]
        return Allocation(targets, fixed_ok and remaining >= 0, max(0, -remaining))

    floor_sum = sum(floors[it.key] for it in flexible)
    if floor_sum > remaining:
        # Cannot satisfy every floor. Still produce usable targets: split what is left in
        # proportion to the floors so every file gets *something* to aim for.
        usable = max(remaining, 0)
        for it in flexible:
            share = usable * floors[it.key] / floor_sum if floor_sum else 0
            targets[it.key] = max(1, int(share))
        return Allocation(targets, False, floor_sum - usable)

    active = list(flexible)
    budget = remaining
    while active:
        demand = sum(it.weight * max(caps[it.key], 1) for it in active)
        shares = {it.key: budget * it.weight * max(caps[it.key], 1) / demand for it in active}
        clamped = []
        for it in active:
            s = shares[it.key]
            if s >= caps[it.key]:
                targets[it.key] = caps[it.key]
                clamped.append(it)
            elif s < floors[it.key]:
                targets[it.key] = floors[it.key]
                clamped.append(it)
        if not clamped:
            for it in active:
                targets[it.key] = int(shares[it.key])
            break
        for it in clamped:
            budget -= targets[it.key]
            active.remove(it)

    # Integer rounding can only lose bytes, never exceed; hand the remainder to the largest.
    spent = sum(targets[it.key] for it in flexible)
    spare = remaining - spent
    if spare > 0:
        for it in sorted(flexible, key=lambda i: -caps[i.key]):
            room = caps[it.key] - targets[it.key]
            if room > 0:
                add = min(room, spare)
                targets[it.key] += add
                spare -= add
            if spare <= 0:
                break
    return Allocation(targets, fixed_ok)

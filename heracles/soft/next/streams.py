"""Compose straight-line verified handoffs into counted stream loops.

The stream contract is in bytes. Regions must be disjoint when at least
one writes; two read-only inputs may coincide. A symbolic offset is
relative to the start of this view, not necessarily the allocation.
"""
from dataclasses import dataclass
from itertools import combinations


@dataclass(frozen=True)
class Region:
    allocation: str
    begin: int
    size: int
    stride: int
    write: bool = False


class Streams:
    def __init__(self, trips, **regions):
        self.regions = regions
        self.cursor = dict.fromkeys(regions, 0)
        self.trips = trips
        assert 0 < trips <= 65536
        for a in regions.values():
            assert 0 <= a.begin and a.stride > 0 and a.size >= a.stride*trips
        for a, b in combinations(regions.values(), 2):
            if a.allocation == b.allocation and (a.write or b.write):
                assert a.begin+a.size <= b.begin or b.begin+b.size <= a.begin

    def consume(self, name, count=1, write=False):
        a = self.regions[name]
        offset = self.cursor[name]
        assert a.write == write and count > 0 and (a.begin+offset) % 2 == 0
        assert offset + count*a.stride <= a.size
        self.cursor[name] += count*a.stride
        return tuple(range(offset//a.stride, self.cursor[name]//a.stride))

    def edge(self, done):
        assert 0 < done <= self.trips
        assert all(self.cursor[k] == done*a.stride for k, a in self.regions.items())


def back_edge(n):
    """DBRA seeded with n-1, returns word 0xffff. Does not set flags."""
    assert 1 <= n <= 65536
    return (n-1)*10+14

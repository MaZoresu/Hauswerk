"""Gemeinsame pytest-Optionen.

--shard=K/N teilt die Tests gleichmäßig auf N parallel laufende Aufträge auf (K = 1..N), z. B. in der GitHub-Prüfung
die Panel-Klicktests auf drei Läufer. Ohne die Option laufen alle Tests wie bisher.
"""
from __future__ import annotations

import pytest


def pytest_addoption(parser):
    parser.addoption("--shard", default=None, help="K/N: nur jeden N-ten Test ab K ausführen")


def pytest_collection_modifyitems(config, items):
    shard = config.getoption("--shard")
    if not shard:
        return
    k, n = (int(x) for x in shard.split("/"))
    if not (1 <= k <= n):
        raise pytest.UsageError("--shard erwartet K/N mit 1 ≤ K ≤ N")
    keep, drop = [], []
    for i, item in enumerate(items):
        (keep if i % n == k - 1 else drop).append(item)
    if drop:
        config.hook.pytest_deselected(items=drop)
    items[:] = keep

"""Shared pytest configuration."""


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "solidedge: needs a real Solid Edge installation (set PYSOLIDEDGE_LIVE=1)"
    )

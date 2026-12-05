"""Tests for the command-line interface that need no Solid Edge."""

from __future__ import annotations

from pathlib import Path

import pytest

import pysolidedge
from pysolidedge import cli
from pysolidedge.exceptions import NotConnectedError


def test_version_flag(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as info:
        cli.main(["--version"])
    assert info.value.code == 0
    assert pysolidedge.__version__ in capsys.readouterr().out


def test_command_is_required() -> None:
    with pytest.raises(SystemExit) as info:
        cli.main([])
    assert info.value.code == 2


def test_info_without_solid_edge(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    def not_running() -> None:
        raise NotConnectedError("Solid Edge is not running.")

    monkeypatch.setattr(cli.SolidEdge, "attach", staticmethod(not_running))
    assert cli.main(["info"]) == 0
    assert "not running" in capsys.readouterr().out


def test_expand_finds_documents_in_folders(tmp_path: Path) -> None:
    for name in ("a.par", "b.asm", "c.dft", "notes.txt"):
        (tmp_path / name).write_text("")
    single = tmp_path / "single.psm"
    found = cli._expand([tmp_path, single])
    assert [p.name for p in found] == ["a.par", "b.asm", "c.dft", "single.psm"]


def test_export_with_nothing_to_do(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["export", str(tmp_path)]) == 1
    assert "No Solid Edge documents" in capsys.readouterr().err

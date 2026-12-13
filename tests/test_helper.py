import importlib.util
import json
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

path = str(Path(__file__).parent.parent / "helper" / "awgbot-helper")
loader = SourceFileLoader("awgbot_helper", path)
helper = importlib.util.module_from_spec(importlib.util.spec_from_loader("awgbot_helper", loader))
loader.exec_module(helper)


def test_allowed_commands():
    assert helper.build(["list"]) == (["list", "--json"], False)
    assert helper.build(["add", "phone", "7d"]) == (["add", "phone", "--expires=7d", "--json"], True)
    assert helper.build(["remove", "phone"]) == (["remove", "phone", "--yes", "--json"], True)


@pytest.mark.parametrize("args", [
    [], ["restore", "x"], ["modify", "a", "DNS", "1.1.1.1"], ["uninstall"], ["list", "--json"],
    ["add", "-x"], ["add", "a b"], ["add", "../etc"], ["add", "a;id"], ["add", "a\n"],
    ["add", "имя"], ["add", "a" * 64], ["add", "ok", "99y"], ["remove", "a", "b"],
    ["remove", "--yes"], ["restart", "now"],
])
def test_refused(args):
    with pytest.raises(helper.Refused):
        helper.build(args)


def test_files(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(helper, "AWG_DIR", str(tmp_path))
    (tmp_path / "phone.conf").write_text("[Interface]\n[Peer]\n")
    assert helper.main(["files", "phone"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    (tmp_path / "secret").write_text("[Peer] secret")
    (tmp_path / "link.conf").symlink_to(tmp_path / "secret")
    assert helper.main(["files", "link"]) == 1
    assert helper.main(["files", "../phone"]) == 2

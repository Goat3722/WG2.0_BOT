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
    assert helper.build(["check"]) == (["check", "--json"], False)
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


def test_fast_reads(tmp_path, monkeypatch):
    conf = tmp_path / "awg0.conf"
    conf.write_text("[Interface]\nPrivateKey = secret\n\n[Peer]\n#_Name = b\nPublicKey = KB\nAllowedIPs = 10.9.9.3/32\n"
                    "\n[Peer]\n#_Name = a\nPublicKey = KA\nAllowedIPs = 10.9.9.2/32\n")
    (tmp_path / "a.conf").write_text("[Interface]\nPrivateKey = k\nAddress = 10.9.9.2/32\n[Peer]\n")
    (tmp_path / "expiry").mkdir()
    (tmp_path / "expiry" / "a").write_text("1797000000\n")
    (tmp_path / "expiry" / "b").write_text("junk\n")
    monkeypatch.setattr(helper, "AWG_DIR", str(tmp_path))
    monkeypatch.setattr(helper, "SERVER_CONF", str(conf))
    monkeypatch.setattr(helper, "awg_show", lambda what: "priv\tpub\t1\toff\n"
                        "KA\t(none)\t1.2.3.4:5\t10.9.9.2/32\t100\t7\t8\toff\nXX\t-\t-\t-\t1\t1\t1\toff\n")
    assert helper.read_list() == [{"name": "a", "ip": "10.9.9.2", "expires_at": 1797000000},
                                  {"name": "b", "ip": "?", "expires_at": None}]
    assert helper.read_stats() == [{"name": "a", "rx": 7, "tx": 8, "last_handshake": 100}]
    assert "secret" not in str(helper.read_list() + helper.read_stats())

"""Чистый установщик для другого человека: только код, без ключей, клиентов и настроек."""
import base64
import io
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PARTS = ("bot", "helper", "deploy", "webapp", "requirements.txt", "README.md", "domain.sh",
         "update.sh", "VERSION", "CHANGELOG.md")


def _clean(info: tarfile.TarInfo):
    if "__pycache__" in info.name or not (info.isfile() or info.isdir()):
        return None
    info.uid = info.gid = 0
    info.uname = info.gname = "root"
    return info


def installer(root: Path = ROOT) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for part in PARTS:
            tar.add(root / part, arcname="code/" + part, filter=_clean)
    header = (root / "deploy" / "selfextract.sh").read_text().replace("__MODE__", "install")
    return header.encode() + base64.encodebytes(buf.getvalue())

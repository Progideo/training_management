"""Prepare a disposable import directory. No package installer or build hooks."""

import hashlib
import io
import json
import tarfile
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REV = "d2df1f63948a5ea38ccb7a7cc541ddfc19bd35b8"


def fetch(url):
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read(16 * 1024 * 1024)


def checked(data, digest):
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Dependency digest mismatch")
    return data


def prepare(dest):
    dest.mkdir()
    hashes = json.loads((HERE / "sources.json").read_text())
    source = fetch("https://codeload.github.com/OpenLearningNet/lti1p3platform/tar.gz/" + REV)
    with tarfile.open(fileobj=io.BytesIO(source), mode="r:gz") as archive:
        for item in archive:
            name = item.name.partition("/")[2]
            if name in hashes and item.isfile():
                target = dest / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(checked(archive.extractfile(item).read(), hashes.pop(name)))
    if hashes:
        raise ValueError("Incomplete platform sources")
    # CI-only metadata for the verified source tree, never a distributable wheel.
    info = dest / "lti1p3platform-0.1.8+neopro.1.gd2df1f6.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Metadata-Version: 2.1\nName: lti1p3platform\nVersion: 0.1.8+neopro.1.gd2df1f6\n")
    for filename, digest in json.loads((HERE / "wheels.json").read_text()).items():
        if filename.startswith("lti1p3platform-"):
            continue
        project, version = filename.split("-")[:2]
        index = json.loads(fetch(f"https://pypi.org/pypi/{project}/{version}/json"))
        (url,) = [item["url"] for item in index["urls"] if item["filename"] == filename]
        if not url.startswith("https://files.pythonhosted.org/"):
            raise ValueError("Unexpected origin")
        with zipfile.ZipFile(io.BytesIO(checked(fetch(url), digest))) as wheel:
            wheel.extractall(dest)

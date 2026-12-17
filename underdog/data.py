"""Banking77 data: download at a pinned revision, verify checksums, load rows and labels.

uv run python -m underdog.data
"""

import hashlib
import json
import urllib.request
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
REPO = "PolyAI/banking77"
REVISION = "1846984189f2bc0ac51c6fc3a600fa9e1714e0c6"
FILES = {
    "train": (
        "data/train-00000-of-00001.parquet",
        "8dc89b87a188509c42cce5a086e8f7c1ff4a225bdd9ae3f23e6cdfa5806e363a",
    ),
    "test": (
        "data/test-00000-of-00001.parquet",
        "1f40f777c33f0edfa6c530ff84fe2878db6490838c12d22d036f626948905341",
    ),
}


def labels() -> list[str]:
    return json.loads((DATA / "labels.json").read_text())


def path(split: str) -> Path:
    return DATA / f"banking77-{split}.parquet"


def sha256(file: Path) -> str:
    return hashlib.sha256(file.read_bytes()).hexdigest()


def download(split: str) -> Path:
    remote, expected = FILES[split]
    dest = path(split)
    if not dest.exists() or sha256(dest) != expected:
        url = f"https://huggingface.co/datasets/{REPO}/resolve/{REVISION}/{remote}"
        urllib.request.urlretrieve(url, dest)
    if (actual := sha256(dest)) != expected:
        dest.unlink()
        raise ValueError(f"{split}: checksum {actual} does not match {expected}")
    return dest


def load(split: str, limit: int | None = None) -> list[dict]:
    rows = pq.read_table(path(split)).to_pylist()
    return rows[:limit] if limit else rows


if __name__ == "__main__":
    for split in FILES:
        print(f"{split}: {download(split)}")

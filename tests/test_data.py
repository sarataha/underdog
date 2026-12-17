import pytest

from underdog import data


def test_files_are_pinned_to_a_revision_and_checksum():
    assert len(data.REVISION) == 40
    for remote, checksum in data.FILES.values():
        assert remote.endswith(".parquet")
        assert len(checksum) == 64


def test_download_rejects_a_wrong_checksum(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "DATA", tmp_path)
    monkeypatch.setitem(data.FILES, "test", ("data/test.parquet", "0" * 64))
    monkeypatch.setattr(data.urllib.request, "urlretrieve", lambda url, dest: dest.write_bytes(b"tampered"))
    with pytest.raises(ValueError, match="checksum"):
        data.download("test")
    assert not data.path("test").exists()

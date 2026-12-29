from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import pytest
from validate_release import compare_zip, sums


def _sample(path, prefix, data=b"light", include=True, extra=None):
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        archive.writestr(prefix + "design/film.svg", data)
        if include:
            archive.writestr(prefix + "README.md", b"Instructions")
        if extra is not None:
            archive.writestr(extra, b"extra")


def test_zip_can_be_repacked(tmp_path):
    local = tmp_path / "local.zip"
    public = tmp_path / "tag.zip"
    _sample(local, "Sunpost/")
    with ZipFile(public, "w") as archive:
        archive.writestr("Sunpost-tag/", b"")
        archive.writestr("Sunpost-tag/README.md", b"Instructions")
        archive.writestr("Sunpost-tag/design/", b"")
        archive.writestr("Sunpost-tag/design/film.svg", b"light")
    assert compare_zip(local, public) == 2


@pytest.mark.parametrize(
    "change",
    [
        {"data": b"night"},
        {"include": False},
        {"extra": "tag/scratch.txt"},
        {"extra": "tag/../film.svg"},
        {"extra": "elsewhere/"},
    ],
)
def test_zip_detects_changes(tmp_path, change):
    local = tmp_path / "local.zip"
    public = tmp_path / "tag.zip"
    _sample(local, "Sunpost/")
    _sample(public, "tag/", **change)
    with pytest.raises(ValueError):
        compare_zip(local, public)


def test_zip_rejects_symlink_even_if_bytes_match(tmp_path):
    local = tmp_path / "local.zip"
    public = tmp_path / "tag.zip"
    _sample(local, "Sunpost/")
    link = ZipInfo("tag/README.md")
    link.create_system = 3
    link.external_attr = 0o120777 << 16
    with ZipFile(public, "w") as archive:
        archive.writestr("tag/design/film.svg", b"light")
        archive.writestr(link, b"Instructions")
    with pytest.raises(ValueError, match="symlink"):
        compare_zip(local, public)


def test_duplicate_manifest_row():
    row = b"0" * 64 + b"  plan.json\n"
    with pytest.raises(ValueError):
        sums(row * 2)

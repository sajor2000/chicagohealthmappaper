import hashlib
import json
import stat
import zipfile
from pathlib import Path

import pytest
from typer.testing import CliRunner

import chicagohealthmap.sources.first_party as first_party
from chicagohealthmap.cli import app


def _write_zip(path: Path, members: list[tuple[str, bytes]]) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in members:
            archive.writestr(name, content)


@pytest.mark.parametrize("member_name", ["/absolute.md", "../traversal.md"])
def test_inspect_zip_rejects_absolute_and_traversal_members(
    tmp_path: Path, member_name: str
) -> None:
    archive = tmp_path / "unsafe.zip"
    _write_zip(archive, [(member_name, b"unsafe")])

    with pytest.raises(first_party.ArchiveSafetyError):
        first_party.inspect_zip(archive)


def test_inspect_zip_rejects_symlink_members(tmp_path: Path) -> None:
    archive = tmp_path / "symlink.zip"
    link = zipfile.ZipInfo("link.md")
    link.create_system = 3
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(archive, "w") as destination:
        destination.writestr(link, "target.md")

    with pytest.raises(first_party.ArchiveSafetyError):
        first_party.inspect_zip(archive)


def test_inspect_zip_rejects_duplicate_member_destinations(tmp_path: Path) -> None:
    archive = tmp_path / "duplicate.zip"
    with zipfile.ZipFile(archive, "w") as destination:
        destination.writestr("page.md", b"first")
        with pytest.warns(UserWarning, match="Duplicate name"):
            destination.writestr("page.md", b"second")

    with pytest.raises(first_party.ArchiveSafetyError, match="duplicate"):
        first_party.inspect_zip(archive)


def test_extract_zip_verified_never_overwrites_different_bytes(tmp_path: Path) -> None:
    archive = tmp_path / "safe.zip"
    _write_zip(archive, [("site/page.md", b"archived")])
    extracted = tmp_path / "extracted"
    destination = extracted / "site/page.md"
    destination.parent.mkdir(parents=True)
    destination.write_bytes(b"local conflict")

    with pytest.raises(first_party.ArchiveSafetyError, match="different bytes"):
        first_party.extract_zip_verified(archive, extracted)

    assert destination.read_bytes() == b"local conflict"


def test_archive_report_retains_archive_hashes_and_deduplicates_glossary_content(
    tmp_path: Path,
) -> None:
    glossary = b"# Data glossary\nCanonical methods evidence.\n"
    first = tmp_path / "first.zip"
    second = tmp_path / "second.zip"
    _write_zip(
        first,
        [
            ("capture-a/chicagohealthmap.com_data-glossary.md", glossary),
            ("capture-a/chicagohealthmap.com_about.md", b"# About\n"),
        ],
    )
    _write_zip(
        second,
        [("capture-b/chicagohealthmap.com_data-glossary.md", glossary)],
    )

    report = first_party.inspect_website_archives((first, second))

    expected_archive_hashes = {
        hashlib.sha256(first.read_bytes()).hexdigest(),
        hashlib.sha256(second.read_bytes()).hexdigest(),
    }
    assert {record.sha256 for record in report.archives} == expected_archive_hashes
    assert len(report.members) == 3
    assert len(report.duplicate_contents) == 1
    duplicate = report.duplicate_contents[0]
    assert duplicate.member_sha256 == hashlib.sha256(glossary).hexdigest()
    assert duplicate.canonical_member_path.endswith(
        "capture-a/chicagohealthmap.com_data-glossary.md"
    )
    assert duplicate.duplicate_member_path.endswith(
        "capture-b/chicagohealthmap.com_data-glossary.md"
    )
    assert duplicate.canonical_archive_sha256 in expected_archive_hashes
    assert duplicate.duplicate_archive_sha256 in expected_archive_hashes


def test_preserve_website_archives_cli_copies_extracts_and_persists_inventory(
    tmp_path: Path,
) -> None:
    glossary = b"# Data glossary\n"
    first = tmp_path / "first.zip"
    second = tmp_path / "second.zip"
    _write_zip(
        first,
        [
            ("capture-a/chicagohealthmap.com_data-glossary.md", glossary),
            ("capture-a/chicagohealthmap.com_about.md", b"# About\n"),
        ],
    )
    _write_zip(
        second,
        [("capture-b/chicagohealthmap.com_data-glossary.md", glossary)],
    )
    original_bytes = {archive.name: archive.read_bytes() for archive in (first, second)}

    result = CliRunner().invoke(
        app,
        [
            "sources",
            "preserve-website-archives",
            "--archive",
            str(first),
            "--archive",
            str(second),
            "--snapshot-date",
            "2026-07-13",
        ],
        env={"CHICAGOHEALTHMAP_ROOT": str(tmp_path)},
    )

    assert result.exit_code == 0, result.output
    assert "Archive records: 2" in result.stdout
    assert "Website members: 3" in result.stdout
    assert "Duplicate content records: 1" in result.stdout
    snapshot = tmp_path / "sources/first_party/chicagohealthmap/snapshots/2026-07-13"
    assert {
        path.name: path.read_bytes() for path in (snapshot / "original").iterdir()
    } == original_bytes
    assert (
        snapshot / "extracted/capture-a/chicagohealthmap.com_about.md"
    ).read_bytes() == b"# About\n"
    inventory = json.loads((snapshot / "archive_inventory.json").read_text())
    assert len(inventory["archives"]) == 2
    assert len(inventory["members"]) == 3
    assert len(inventory["duplicate_contents"]) == 1
    assert {archive.name: archive.read_bytes() for archive in (first, second)} == original_bytes


def test_preservation_rejects_an_archive_changed_after_initial_inspection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive = tmp_path / "capture.zip"
    _write_zip(archive, [("capture/page.md", b"initial")])
    original_copy = first_party.SnapshotWriter.copy_file

    def copy_then_change(writer: first_party.SnapshotWriter, source: Path, relative_path: str):
        copied = original_copy(writer, source, relative_path)
        _write_zip(source, [("capture/page.md", b"changed")])
        return copied

    monkeypatch.setattr(first_party.SnapshotWriter, "copy_file", copy_then_change)

    with pytest.raises(first_party.ArchiveSafetyError, match="changed during preservation"):
        first_party.preserve_website_archives(
            (archive,), tmp_path / "sources", first_party.date(2026, 7, 13)
        )

    assert not (tmp_path / "sources/first_party/chicagohealthmap/snapshots/2026-07-13").exists()

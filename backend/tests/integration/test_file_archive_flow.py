"""The cloud copy of the receipt files (D083) through the real API and database, with an in-memory archive.

Files are saved on the laptop first and copied to the archive once their reading is over (write-behind); the phone
loads archived photos through a link; a photo whose laptop copy is gone is read from the archive; deleting a
receipt or an account removes both copies; files from before the archive are copied by `app.archive_files`.
"""

import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import archive_files
from app.api.app import create_app
from app.infrastructure.config import Settings
from app.infrastructure.database.connection import user_scoped_connection
from app.infrastructure.storage.local_file_storage import LocalFileStorage
from app.main import build_container
from tests.fakes import FakeReceiptExtractor, InMemoryFileArchive
from tests.integration.accounts import sign_up
from tests.integration.test_receipts_flow import SAMPLE, upload


@pytest.fixture
def archive():
    return InMemoryFileArchive()


@pytest.fixture
def make_client(engine, tmp_path):
    def _make(archive):
        container = build_container(
            Settings(), extractor=FakeReceiptExtractor(SAMPLE), storage=LocalFileStorage(tmp_path), archive=archive
        )
        return TestClient(create_app(container)), container

    return _make


@pytest.fixture
def setup(make_client, archive):
    return make_client(archive)


@pytest.fixture
def client(setup):
    return setup[0]


@pytest.fixture
def sign_in(client, engine):
    emails: list[str] = []

    def _sign_in() -> tuple[dict[str, str], int]:
        email = f"{uuid.uuid4()}@test.local"
        emails.append(email)
        result = sign_up(client, email)
        return {"Authorization": f"Bearer {result['access_token']}"}, result["user"]["id"]

    yield _sign_in

    with engine.begin() as conn:
        for email in emails:
            conn.execute(text("DELETE FROM users WHERE email = :e"), {"e": email})


@pytest.fixture
def alice(sign_in):
    return sign_in()[0]


def laptop_files(tmp_path):
    return sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file())


def test_a_read_receipt_is_copied_to_the_archive_and_its_photo_loads_from_there(client, alice, archive, tmp_path):
    receipt_id = upload(client, alice, b"photo-bytes").json()["id"]

    assert client.get(f"/receipts/{receipt_id}", headers=alice).json()["status"] == "needs_review"
    assert laptop_files(tmp_path) == list(archive.files)  # the same path in both places
    assert archive.files[laptop_files(tmp_path)[0]] == b"photo-bytes"
    link = client.get(f"/receipts/{receipt_id}/photo-link", headers=alice)
    assert link.status_code == 200
    assert link.json() == {"url": f"https://archive.test/{laptop_files(tmp_path)[0]}?sig=x",
                           "expires_at": "2026-12-06T00:00:00Z"}  # fmt: skip


def test_the_copy_starts_only_once_the_reading_is_saved_so_the_scan_never_waits_for_it(client, alice, archive, setup):
    seen: list[str] = []

    def status_when_copied(path):
        user_id = int(path.split("/")[0])
        with setup[1].receipts._uow(user_id) as work:  # as the phone would see it at that moment
            (receipt,) = [r for r in work.receipts.list_all() if r.file_path == path]
        seen.append(receipt.status.value)

    archive.saved_hook = status_when_copied
    upload(client, alice)
    assert seen == ["needs_review"]


def test_a_receipt_the_reader_refuses_is_copied_too(client, alice, archive, setup):
    setup[1].receipts._extractor = FakeReceiptExtractor(None)  # every attempt fails: the receipt is marked failed
    receipt_id = upload(client, alice).json()["id"]
    assert client.get(f"/receipts/{receipt_id}", headers=alice).json()["status"] == "failed"
    assert len(archive.files) == 1
    assert client.get(f"/receipts/{receipt_id}/photo-link", headers=alice).json()["url"]


def test_without_an_archive_the_phone_loads_the_photo_from_the_laptop(make_client, engine):
    client, _ = make_client(None)
    email = f"{uuid.uuid4()}@test.local"
    headers = {"Authorization": f"Bearer {sign_up(client, email)['access_token']}"}
    try:
        receipt_id = upload(client, headers).json()["id"]
        assert client.get(f"/receipts/{receipt_id}/photo-link", headers=headers).json() == {
            "url": None,
            "expires_at": None,
        }
        assert client.get(f"/receipts/{receipt_id}/photo", headers=headers).status_code == 200
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE email = :e"), {"e": email})


def test_a_failed_copy_keeps_the_receipt_and_is_made_later_by_the_script(client, alice, archive, setup, caplog):
    archive.failing = True
    receipt_id = upload(client, alice).json()["id"]

    assert client.get(f"/receipts/{receipt_id}", headers=alice).json()["status"] == "needs_review"
    assert "Could not copy the file of receipt" in caplog.text
    assert client.get(f"/receipts/{receipt_id}/photo-link", headers=alice).json()["url"] is None
    assert client.get(f"/receipts/{receipt_id}/photo", headers=alice).status_code == 200  # from the laptop

    archive.failing = False
    receipts = setup[1].receipts
    listed = receipts.archive_missing_files(copy=False)
    assert archive.files == {}  # listing copies nothing
    assert archive_files.main(["--copy"], container=setup[1]) == 0
    assert sorted(archive.files) == sorted(path for paths in listed.values() for path in paths)
    assert client.get(f"/receipts/{receipt_id}/photo-link", headers=alice).json()["url"]
    assert receipts.archive_missing_files(copy=True) == {}  # nothing is copied twice


def test_a_photo_whose_laptop_copy_is_gone_is_read_from_the_archive(client, alice, archive, tmp_path, caplog):
    receipt_id = upload(client, alice, b"photo-bytes").json()["id"]
    for file in tmp_path.rglob("*.jpg"):
        file.unlink()

    photo = client.get(f"/receipts/{receipt_id}/photo", headers=alice)
    assert (photo.status_code, photo.content) == (200, b"photo-bytes")
    assert "reading the archived copy" in caplog.text


def test_a_photo_gone_from_both_is_a_404(client, alice, archive, tmp_path):
    receipt_id = upload(client, alice).json()["id"]
    for file in tmp_path.rglob("*.jpg"):
        file.unlink()
    archive.files.clear()
    assert client.get(f"/receipts/{receipt_id}/photo", headers=alice).status_code == 404


def test_deleting_a_receipt_removes_both_copies(client, alice, archive, tmp_path):
    receipt_id = upload(client, alice).json()["id"]
    assert archive.files and laptop_files(tmp_path)

    assert client.delete(f"/receipts/{receipt_id}", headers=alice).status_code == 204
    assert archive.files == {}
    assert laptop_files(tmp_path) == []


def test_a_receipt_deleted_while_its_file_is_copied_leaves_no_copy(client, alice, archive, setup, engine):
    def delete_the_receipt(path):
        with user_scoped_connection(engine, int(path.split("/")[0])) as conn:  # as its owner: row security
            deleted = conn.execute(text("DELETE FROM receipts WHERE file_path = :p"), {"p": path})
        assert deleted.rowcount == 1

    archive.saved_hook = delete_the_receipt
    upload(client, alice)
    assert archive.files == {}  # copied, then removed: no receipt points at it


def test_deleting_an_account_removes_its_archived_files_and_no_one_elses(client, sign_in, archive):
    alice, alice_id = sign_in()
    bob, bob_id = sign_in()
    upload(client, alice, b"alice")
    upload(client, bob, b"bob")
    assert archive.user_ids() == sorted([alice_id, bob_id])

    assert client.delete("/auth/me", headers=alice).status_code == 204
    assert archive.user_ids() == [bob_id]


def test_the_orphan_clean_up_finds_archived_files_no_receipt_points_at(client, alice, archive, setup):
    upload(client, alice)
    user_id = archive.user_ids()[0]
    stray = f"{user_id}/{'cd' * 16}.jpg"
    archive.files[stray] = b"left behind"
    archive.age = timedelta(days=2)

    receipts = setup[1].receipts
    assert receipts.find_orphaned_files() == {user_id: [stray]}
    assert receipts.remove_orphaned_files() == {user_id: [stray]}
    assert stray not in archive.files
    assert len(archive.files) == 1  # the receipt's own copy stays


def test_only_the_owner_gets_a_link_and_only_for_a_photo(client, sign_in, archive):
    alice, _ = sign_in()
    bob, _ = sign_in()
    receipt_id = upload(client, alice).json()["id"]
    assert client.get(f"/receipts/{receipt_id}/photo-link", headers=bob).status_code == 404
    assert client.get(f"/receipts/{receipt_id}/photo-link").status_code == 401

    pdf = upload(client, alice, b"%PDF-1.4", "application/pdf").json()
    assert client.get(f"/receipts/{pdf['id']}/photo-link", headers=alice).status_code == 404
    assert any(path.endswith(".pdf") for path in archive.files)  # a PDF is kept in the cloud too, but not shown
    assert client.get("/receipts/999999999/photo-link", headers=alice).json()["detail"] == "Receipt not found"


def test_the_script_refuses_without_an_archive_configured(capsys):
    assert archive_files.main([]) == 1
    assert 'FILE_ARCHIVE is not "azure"' in capsys.readouterr().out

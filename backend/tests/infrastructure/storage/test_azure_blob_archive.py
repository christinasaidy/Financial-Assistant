"""AzureBlobArchive (D083) against httpx.MockTransport: the requests it sends, the SAS it signs, how it reads
Azure's answers, and that no key or signature leaks into an error. Checked live against the real container on
2026-12-05 (save, read, list, link, refused without a link, delete)."""

import base64
import hashlib
import hmac
import urllib.parse
from datetime import UTC, datetime

import httpx
import pytest

from app.infrastructure.storage.azure_blob_archive import (
    CACHE_CONTROL,
    ArchiveFailed,
    AzureBlobArchive,
    parse_connection_string,
)

KEY = base64.b64encode(b"a-test-account-key-of-some-length").decode()
CONNECTION = f"DefaultEndpointsProtocol=https;AccountName=testacct;AccountKey={KEY};EndpointSuffix=core.windows.net"
PATH = "42/" + "0123456789abcdef" * 2 + ".jpg"
NOW = datetime(2026, 12, 5, 14, 30, tzinfo=UTC)


def make(handler, now=NOW):
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    archive = AzureBlobArchive(CONNECTION, "receipts", httpx.Client(transport=httpx.MockTransport(record)), lambda: now)
    return archive, seen


def query(request: httpx.Request) -> dict[str, str]:
    return dict(urllib.parse.parse_qsl(request.url.query.decode()))


def expected_signature(permissions: str, expiry: str, resource: str, kind: str) -> str:
    """Microsoft's service SAS string-to-sign, written out field by field (16 fields, version 2020-12-06 and later),
    independently of the adapter's template."""
    fields = [permissions, "", expiry, resource, "", "", "https", "2022-11-02", kind, "", "", "", "", "", "", ""]
    digest = hmac.new(base64.b64decode(KEY), "\n".join(fields).encode(), hashlib.sha256).digest()
    return base64.b64encode(digest).decode()


def test_save_puts_a_block_blob_with_a_write_only_link_for_that_blob():
    archive, seen = make(lambda request: httpx.Response(201))
    archive.save(PATH, b"photo", "image/jpeg")

    (request,) = seen
    assert (request.method, request.url.host, request.url.path) == ("PUT", "testacct.blob.core.windows.net",
                                                                      f"/receipts/{PATH}")  # fmt: skip
    assert request.content == b"photo"
    assert request.headers["x-ms-blob-type"] == "BlockBlob"
    assert request.headers["content-type"] == "image/jpeg"
    assert request.headers["x-ms-blob-cache-control"] == CACHE_CONTROL
    sas = query(request)
    assert (sas["sp"], sas["sr"], sas["spr"], sas["sv"], sas["se"]) == ("cw", "b", "https", "2022-11-02",
                                                                        "2026-12-05T14:40:00Z")  # fmt: skip
    assert sas["sig"] == expected_signature("cw", "2026-12-05T14:40:00Z", f"/blob/testacct/receipts/{PATH}", "b")


def test_read_returns_the_bytes_and_a_missing_blob_is_file_not_found():
    archive, seen = make(lambda request: httpx.Response(200, content=b"photo"))
    assert archive.read(PATH) == b"photo"
    assert query(seen[0])["sp"] == "r"

    missing, _ = make(lambda request: httpx.Response(404, headers={"x-ms-error-code": "BlobNotFound"}))
    with pytest.raises(FileNotFoundError):
        missing.read(PATH)


def test_delete_accepts_a_blob_already_gone_and_reports_other_failures():
    archive, seen = make(lambda request: httpx.Response(202))
    archive.delete(PATH)
    assert (seen[0].method, query(seen[0])["sp"]) == ("DELETE", "d")

    gone, _ = make(lambda request: httpx.Response(404))
    gone.delete(PATH)  # nothing to remove is fine

    refused, _ = make(lambda request: httpx.Response(403, headers={"x-ms-error-code": "AuthenticationFailed"}))
    with pytest.raises(ArchiveFailed, match="HTTP 403 AuthenticationFailed while deleting"):
        refused.delete(PATH)


def _listing(names, prefixes=(), next_marker=""):
    blobs = "".join(
        f"<Blob><Name>{name}</Name><Properties><Last-Modified>Fri, 05 Dec 2026 10:00:00 GMT</Last-Modified>"
        "</Properties></Blob>"
        for name in names
    )
    blobs += "".join(f"<BlobPrefix><Name>{prefix}</Name></BlobPrefix>" for prefix in prefixes)
    xml = f'<?xml version="1.0" encoding="utf-8"?><EnumerationResults><Blobs>{blobs}</Blobs>'
    return xml + f"<NextMarker>{next_marker}</NextMarker></EnumerationResults>"


def test_list_files_follows_every_page_and_keeps_only_names_the_app_gives():
    other = "42/" + "f" * 32 + ".png"
    pages = {"": _listing([PATH, "42/notes.txt", "42/.partial-" + "a" * 32 + ".jpg"], next_marker="page2"),
             "page2": _listing([other])}  # fmt: skip

    def answer(request):
        assert query(request)["prefix"] == "42/"
        return httpx.Response(200, content=pages[query(request).get("marker", "")].encode())

    archive, seen = make(answer)
    files = archive.list_files(42)
    assert [file.path for file in files] == [PATH, other]
    assert files[0].modified_at == datetime(2026, 12, 5, 10, 0, tzinfo=UTC)
    assert len(seen) == 2
    sas = query(seen[0])
    assert (sas["sp"], sas["sr"], sas["restype"], sas["comp"]) == ("rl", "c", "container", "list")
    assert sas["sig"] == expected_signature("rl", "2026-12-05T14:40:00Z", "/blob/testacct/receipts", "c")


def test_user_ids_are_the_numbered_folders():
    archive, seen = make(lambda request: httpx.Response(200, content=_listing([], ["7/", "42/", "misc/"]).encode()))
    assert archive.user_ids() == [7, 42]
    assert query(seen[0])["delimiter"] == "/"


def test_a_link_is_read_only_and_the_same_within_its_window():
    archive, _ = make(lambda request: httpx.Response(200))
    link = archive.link(PATH)
    sas = query(httpx.Request("GET", link.url))
    assert (sas["sp"], sas["sr"]) == ("r", "b")
    # 14:30 falls in the 12:00-18:00 window, so the link lasts until midnight: 6 to 12 hours from any moment in it.
    assert link.expires_at == datetime(2026, 12, 6, 0, 0, tzinfo=UTC)

    later, _ = make(lambda request: httpx.Response(200), now=datetime(2026, 12, 5, 17, 59, tzinfo=UTC))
    assert later.link(PATH).url == link.url  # the phone's cache keeps the photo
    next_window, _ = make(lambda request: httpx.Response(200), now=datetime(2026, 12, 5, 18, 0, tzinfo=UTC))
    assert next_window.link(PATH).url != link.url


@pytest.mark.parametrize("path", ["../secret.jpg", "42/../7/" + "a" * 32 + ".jpg", "42/photo.jpg", "42/" + "a" * 32 + ".exe"])
def test_only_paths_the_app_gives_are_ever_touched(path):
    archive, seen = make(lambda request: httpx.Response(201))
    with pytest.raises(ValueError):
        archive.save(path, b"x", "image/jpeg")
    with pytest.raises(ValueError):
        archive.link(path)
    assert seen == []


def test_an_unreachable_azure_says_so_without_the_link_in_the_message():
    def fail(request):
        raise httpx.ConnectTimeout(f"timed out reaching {request.url}")

    archive, _ = make(fail)
    with pytest.raises(ArchiveFailed) as raised:
        archive.save(PATH, b"photo", "image/jpeg")
    assert str(raised.value) == "Could not reach Azure Storage (ConnectTimeout)"
    assert raised.value.__cause__ is None and raised.value.__suppress_context__


def test_the_connection_string_gives_the_account_key_and_endpoint():
    assert parse_connection_string(CONNECTION) == ("testacct", KEY, "https://testacct.blob.core.windows.net")
    custom = f"AccountName=dev;AccountKey={KEY};BlobEndpoint=http://127.0.0.1:10000/dev/"
    assert parse_connection_string(custom)[2] == "http://127.0.0.1:10000/dev"
    with pytest.raises(ValueError, match="no AccountName or AccountKey"):
        parse_connection_string("AccountName=x")

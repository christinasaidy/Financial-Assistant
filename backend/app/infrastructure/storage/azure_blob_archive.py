"""The cloud copy of the receipt files in Azure Blob Storage (D083), through its REST API.

Every request carries a service SAS (shared access signature) signed with the storage account key from the
connection string, so the key itself never leaves the backend: a SAS is scoped to one blob or the container, to the
permissions the call needs, to HTTPS, and to a short time. The phone gets read-only SAS links to photos.

Plain httpx, like the backend's other HTTP adapters (Gemini, Resend): five calls (put, get, delete, list, a link)
need no SDK, and tests can answer them with httpx.MockTransport. The signature follows Microsoft's "Create a service
SAS" (version 2022-11-02): https://learn.microsoft.com/en-us/rest/api/storageservices/create-service-sas
"""

import base64
import hashlib
import hmac
import re
import urllib.parse
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree

import httpx

from app.application.receipts.interfaces import FileLink, StoredFile

SAS_VERSION = "2022-11-02"
# Links to photos are cut at these boundaries so every link made within one window is the same URL: the phone's
# image cache then keeps the photo instead of downloading it again for each new signature. A link lives at least one
# window and at most two.
LINK_WINDOW = timedelta(hours=6)
CALL_SAS_LIFETIME = timedelta(minutes=10)  # for the backend's own calls
CACHE_CONTROL = "private, max-age=86400"  # as GET /receipts/{id}/photo: a receipt's photo never changes

# The only names FileStorage gives (a user folder, a random 32-hex-digit name, a receipt extension). Nothing else is
# ever written, read, listed or deleted, so a path can never point anywhere else in the container.
_OWN_PATH = re.compile(r"[0-9]+/[0-9a-f]{32}\.(?:jpg|png|webp|pdf)")
_USER_FOLDER = re.compile(r"([0-9]+)/")
# The service SAS string-to-sign: permissions, start, expiry, resource, policy id, IP range, protocol, version,
# resource kind, snapshot time, encryption scope, then the five response-header overrides. Unused ones stay empty.
_STRING_TO_SIGN = "{permissions}\n\n{expiry}\n{resource}\n\n\nhttps\n{version}\n{kind}\n\n\n\n\n\n\n"


class ArchiveFailed(Exception):
    """Azure refused or failed a call. Carries the status and Azure's error code, never a key or a signature."""


def parse_connection_string(value: str) -> tuple[str, str, str]:
    """(account name, account key, blob endpoint) from the portal's connection string."""
    parts = dict(part.split("=", 1) for part in value.strip().split(";") if "=" in part)
    try:
        account, key = parts["AccountName"], parts["AccountKey"]
    except KeyError:
        raise ValueError("The Azure Storage connection string has no AccountName or AccountKey") from None
    protocol, suffix = parts.get("DefaultEndpointsProtocol", "https"), parts.get("EndpointSuffix", "core.windows.net")
    endpoint = parts.get("BlobEndpoint") or f"{protocol}://{account}.blob.{suffix}"
    return account, key, endpoint.rstrip("/")


class AzureBlobArchive:
    def __init__(
        self,
        connection_string: str,
        container: str,
        client: httpx.Client | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._account, key, self._endpoint = parse_connection_string(connection_string)
        self._key = base64.b64decode(key)
        self._container = container
        self._client = client or httpx.Client(timeout=60)
        self._clock = clock

    # --- FileArchive ---

    def save(self, path: str, content: bytes, content_type: str) -> None:
        headers = {"x-ms-blob-type": "BlockBlob", "Content-Type": content_type, "x-ms-blob-cache-control": CACHE_CONTROL}
        response = self._call("PUT", self._blob_url(path, "cw", self._clock() + CALL_SAS_LIFETIME), content, headers)
        self._expect(response, 201, f"saving {path}")

    def read(self, path: str) -> bytes:
        response = self._call("GET", self._blob_url(path, "r", self._clock() + CALL_SAS_LIFETIME))
        if response.status_code == 404:
            raise FileNotFoundError(path)
        self._expect(response, 200, f"reading {path}")
        return response.content

    def delete(self, path: str) -> None:
        response = self._call("DELETE", self._blob_url(path, "d", self._clock() + CALL_SAS_LIFETIME))
        if response.status_code != 404:
            self._expect(response, 202, f"deleting {path}")

    def user_ids(self) -> list[int]:
        found = set()
        for root in self._list({"delimiter": "/"}):
            for prefix in root.iter("BlobPrefix"):
                if match := _USER_FOLDER.fullmatch(prefix.findtext("Name") or ""):
                    found.add(int(match.group(1)))
        return sorted(found)

    def list_files(self, user_id: int) -> list[StoredFile]:
        files = []
        for root in self._list({"prefix": f"{int(user_id)}/"}):
            for blob in root.iter("Blob"):
                name = blob.findtext("Name") or ""
                modified = blob.findtext("Properties/Last-Modified")
                if _OWN_PATH.fullmatch(name) and modified:
                    files.append(StoredFile(name, parsedate_to_datetime(modified).astimezone(UTC)))
        return sorted(files, key=lambda file: file.path)

    def link(self, path: str) -> FileLink:
        window = LINK_WINDOW.total_seconds()
        window_start = datetime.fromtimestamp(self._clock().timestamp() // window * window, UTC)
        expires = window_start + 2 * LINK_WINDOW
        return FileLink(self._blob_url(path, "r", expires), expires)

    def close(self) -> None:
        self._client.close()

    # --- helpers ---

    def _list(self, params: dict[str, str]) -> Iterator[ElementTree.Element]:
        """Each page of the container's listing (List Blobs returns at most 5,000 names a page)."""
        marker = ""
        while True:
            sas = self._sas("rl", self._clock() + CALL_SAS_LIFETIME, None)
            query = urllib.parse.urlencode({"restype": "container", "comp": "list", **params, "marker": marker})
            response = self._call("GET", f"{self._endpoint}/{self._container}?{query}&{sas}")
            self._expect(response, 200, "listing the archive")
            root = ElementTree.fromstring(response.content)
            yield root
            marker = root.findtext("NextMarker") or ""
            if not marker:
                return

    def _blob_url(self, path: str, permissions: str, expires: datetime) -> str:
        if not _OWN_PATH.fullmatch(path):
            raise ValueError("Not a receipt file path")
        return f"{self._endpoint}/{self._container}/{path}?{self._sas(permissions, expires, path)}"

    def _sas(self, permissions: str, expires: datetime, path: str | None) -> str:
        """A service SAS for one blob (`path`) or the whole container (None), HTTPS only."""
        expiry = expires.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        kind = "b" if path else "c"
        resource = f"/blob/{self._account}/{self._container}" + (f"/{path}" if path else "")
        to_sign = _STRING_TO_SIGN.format(
            permissions=permissions, expiry=expiry, resource=resource, version=SAS_VERSION, kind=kind
        )
        signature = base64.b64encode(hmac.new(self._key, to_sign.encode(), hashlib.sha256).digest()).decode()
        return urllib.parse.urlencode(
            {"sv": SAS_VERSION, "se": expiry, "sr": kind, "sp": permissions, "spr": "https", "sig": signature}
        )

    def _call(
        self, method: str, url: str, content: bytes | None = None, headers: dict[str, str] | None = None
    ) -> httpx.Response:
        try:
            return self._client.request(method, url, content=content, headers=headers)
        except httpx.HTTPError as exc:  # its message holds the URL, so the signature: never passed on
            raise ArchiveFailed(f"Could not reach Azure Storage ({type(exc).__name__})") from None

    @staticmethod
    def _expect(response: httpx.Response, status: int, what: str) -> None:
        if response.status_code != status:
            code = response.headers.get("x-ms-error-code", "")
            raise ArchiveFailed(f"Azure Storage answered HTTP {response.status_code} {code} while {what}".strip())

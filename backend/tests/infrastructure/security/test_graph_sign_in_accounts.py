import uuid

import httpx
import pytest

from app.application.auth.interfaces import SignInsUnavailable
from app.infrastructure.security.graph_sign_in_accounts import GraphSignInAccounts, SignInDeletionFailed

OID = str(uuid.uuid4())


class Microsoft:
    """Answers the token and Graph requests the way a test sets, and records them. `delete_statuses` are used in
    turn (the last one repeats); `in_deleted_items` is what the deleted users list answers."""

    def __init__(self, delete_status=204, token_status=200, in_deleted_items=False, deleted_items_status=None):
        self.delete_statuses = [delete_status]
        self.token_status = token_status
        self.in_deleted_items = in_deleted_items
        self.deleted_items_status = deleted_items_status  # instead of 200 or 404
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.host == "login.microsoftonline.com":
            if self.token_status != 200:
                return httpx.Response(self.token_status, json={"error": "invalid_client", "error_description": "x"})
            return httpx.Response(200, json={"access_token": f"token-{len(self.requests)}", "expires_in": 3599})
        if request.method == "GET":
            status = self.deleted_items_status or (200 if self.in_deleted_items else 404)
            return httpx.Response(status, json={"error": {"code": "Request_Denied", "message": "x"}})
        status = self.delete_statuses.pop(0) if len(self.delete_statuses) > 1 else self.delete_statuses[0]
        return httpx.Response(status, json={"error": {"code": "Request_Denied", "message": "x"}})

    def kinds(self):
        return [r.method for r in self.requests]


@pytest.fixture
def waits():
    return []


def accounts(microsoft, waits=None):
    sleep = waits.append if waits is not None else (lambda _: None)
    return GraphSignInAccounts("tenant", "client", "secret", httpx.Client(transport=httpx.MockTransport(microsoft)),
                               sleep=sleep)  # fmt: skip


def test_deleting_a_user_succeeds():
    microsoft = Microsoft()
    assert accounts(microsoft).delete(OID) is True
    token, delete = microsoft.requests
    assert token.url == "https://login.microsoftonline.com/tenant/oauth2/v2.0/token"
    assert b"grant_type=client_credentials" in token.content and b"graph.microsoft.com%2F.default" in token.content
    assert delete.method == "DELETE" and str(delete.url) == f"https://graph.microsoft.com/v1.0/users/{OID}"
    assert delete.headers["Authorization"] == "Bearer token-1"


def test_a_user_already_in_deleted_users_counts_as_deleted(waits):
    microsoft = Microsoft(delete_status=404, in_deleted_items=True)
    assert accounts(microsoft, waits).delete(OID) is True
    assert str(microsoft.requests[-1].url) == f"https://graph.microsoft.com/v1.0/directory/deletedItems/{OID}"
    assert waits == []


def test_a_user_graph_does_not_see_yet_is_asked_for_again(waits):
    """A sign-up seconds old answered 404 (2026-11-29); a little later it can be deleted."""
    microsoft = Microsoft()
    microsoft.delete_statuses = [404, 404, 204]
    assert accounts(microsoft, waits).delete(OID) is True
    assert microsoft.kinds() == ["POST", "DELETE", "GET", "DELETE", "GET", "DELETE"]
    assert waits == [2, 5]


def test_a_user_microsoft_never_finds_is_not_counted_as_deleted(waits):
    microsoft = Microsoft(delete_status=404)
    assert accounts(microsoft, waits).delete(OID) is False
    assert waits == [2, 5, 8]
    assert microsoft.kinds().count("DELETE") == 4


def test_the_token_is_reused_until_it_expires():
    microsoft = Microsoft()
    graph = accounts(microsoft)
    graph.delete(OID)
    graph.delete(str(uuid.uuid4()))
    assert microsoft.kinds() == ["POST", "DELETE", "DELETE"]


def test_a_refusal_for_this_user_raises_with_microsofts_error_code_only():
    """Another user may still be deleted: not SignInsUnavailable, which would stop the round."""
    with pytest.raises(SignInDeletionFailed, match="403: Request_Denied"):
        accounts(Microsoft(delete_status=403)).delete(OID)


@pytest.mark.parametrize("status", [429, 500, 503])
def test_graph_throttled_or_failing_is_unavailable(status):
    with pytest.raises(SignInsUnavailable, match=str(status)):
        accounts(Microsoft(delete_status=status)).delete(OID)


def test_graph_unreachable_is_unavailable():
    def unreachable(request):
        if request.url.host == "login.microsoftonline.com":
            return httpx.Response(200, json={"access_token": "t", "expires_in": 3599})
        raise httpx.ConnectError("no route", request=request)

    with pytest.raises(SignInsUnavailable, match="ConnectError"):
        accounts(unreachable).delete(OID)


def test_the_token_endpoint_unreachable_is_unavailable():
    def unreachable(request):
        raise httpx.ConnectTimeout("slow", request=request)

    with pytest.raises(SignInsUnavailable, match="ConnectTimeout"):
        accounts(unreachable).delete(OID)


def test_an_unexpected_answer_from_deleted_users_is_not_read_as_not_found(waits):
    """Only a 404 there means "not in deleted users"; anything else must not let the sign-in count as gone."""
    with pytest.raises(SignInDeletionFailed, match="403"):
        accounts(Microsoft(delete_status=404, deleted_items_status=403), waits).delete(OID)
    assert waits == []


def test_a_refused_token_is_unavailable():
    """An expired secret, say: no deletion can work until it is fixed."""
    microsoft = Microsoft(token_status=401)
    with pytest.raises(SignInsUnavailable, match="invalid_client"):
        accounts(microsoft).delete(OID)
    assert microsoft.kinds() == ["POST"]  # nothing sent to Graph


def test_a_rejected_token_is_asked_for_again_next_time():
    microsoft = Microsoft(delete_status=401)
    graph = accounts(microsoft)
    with pytest.raises(SignInsUnavailable):
        graph.delete(OID)
    microsoft.delete_statuses = [204]
    graph.delete(OID)
    assert microsoft.kinds() == ["POST", "DELETE", "POST", "DELETE"]


def test_only_an_object_id_goes_into_the_address():
    microsoft = Microsoft()
    with pytest.raises(ValueError):
        accounts(microsoft).delete("../me")
    assert microsoft.requests == []


def test_the_object_id_goes_into_the_address_in_its_plain_form():
    """uuid.UUID also reads "urn:uuid:{...}" and capitals: the address gets the plain form, not what was passed."""
    microsoft = Microsoft()
    accounts(microsoft).delete("urn:uuid:{" + OID.upper() + "}")
    assert str(microsoft.requests[-1].url) == f"https://graph.microsoft.com/v1.0/users/{OID}"


def test_all_settings_are_required():
    with pytest.raises(ValueError):
        GraphSignInAccounts("tenant", "client", "")

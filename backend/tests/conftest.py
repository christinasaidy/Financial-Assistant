import pytest


@pytest.fixture(autouse=True)
def _no_paid_standard_calls(monkeypatch):
    """Ordinary tests never call Anthropic: the Standard mode is off whatever backend/.env says. A test that needs
    Standard injects a fake model or workflow into build_container instead."""
    monkeypatch.setenv("STANDARD_ASSISTANT_ENABLED", "false")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    # The monthly cap counts every Standard question on the database this month, other test runs' included, so
    # ordinary tests run without it; the cap's own tests set one relative to the database's current spending.
    monkeypatch.setenv("STANDARD_ASSISTANT_MONTHLY_CAP_DOLLARS", "")


@pytest.fixture(autouse=True)
def _no_microsoft_graph_calls(monkeypatch):
    """No test deletes anyone in the real Entra tenant (or may be billed for it): sign-in deletion is off whatever
    backend/.env says. Tests pass a FakeSignInAccounts to AuthService instead."""
    monkeypatch.setenv("ENTRA_DELETION_CLIENT_SECRET", "")


@pytest.fixture(autouse=True)
def _no_real_emails(monkeypatch):
    """No test sends a real email through Resend: summary emails are off whatever backend/.env says. Tests that
    email pass a FakeEmailSender to build_container instead."""
    monkeypatch.setenv("RESEND_API_KEY", "")


@pytest.fixture(autouse=True)
def _no_real_azure_storage(monkeypatch):
    """No test writes to or deletes from the real Azure Storage container: the file archive is off whatever
    backend/.env says (D083). Tests of the archive pass a fake one, or answer AzureBlobArchive with MockTransport."""
    monkeypatch.setenv("FILE_ARCHIVE", "off")
    monkeypatch.setenv("AZURE_STORAGE_CONNECTION_STRING", "")

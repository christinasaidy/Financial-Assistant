from app.domain.shared.errors import DomainError


class InvalidToken(DomainError):
    """The access token is missing, malformed, expired, not issued by our identity provider, or not meant for us."""

    default_message = "Invalid or expired token"


class IdentityProviderUnavailable(DomainError):
    """The keys that check tokens could not be fetched. The token may well be good, so nobody is signed out."""

    default_message = "Sign-in cannot be checked right now. Try again shortly."

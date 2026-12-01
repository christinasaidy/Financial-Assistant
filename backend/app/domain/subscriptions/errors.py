from app.domain.shared.errors import DomainError


class SubscriptionNotFound(DomainError):
    default_message = "Subscription not found"


class InvalidSubscription(DomainError):
    default_message = "The subscription is not valid"


class PaymentAlreadyAnswered(DomainError):
    default_message = "This payment was already answered"

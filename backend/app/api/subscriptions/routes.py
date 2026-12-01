from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.api.container import Container
from app.api.dependencies import get_container, get_current_user_id
from app.api.subscriptions.schemas import (
    PaymentIn,
    PaymentOut,
    SubscriptionIn,
    SubscriptionListOut,
    SubscriptionOut,
)
from app.application.subscriptions.subscription_service import SubscriptionService
from app.domain.subscriptions.subscription import monthly_share

router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])


def _service(container: Container) -> SubscriptionService:
    if container.subscriptions is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Subscriptions are not available")
    return container.subscriptions


@router.get("", response_model=SubscriptionListOut)
def list_subscriptions(
    user_id: int = Depends(get_current_user_id), container: Container = Depends(get_container)
) -> SubscriptionListOut:
    """The user's subscriptions by next payment. Brings them up to date first: a passed payment date moves on, and
    a reminder or the day's question is added to the notifications when it is due."""
    result = _service(container).list(user_id)
    return SubscriptionListOut(
        subscriptions=[
            SubscriptionOut.from_subscription(item, result.monthly_shares[item.id]) for item in result.subscriptions
        ],
        category_id=result.category_id,
        lbp_per_usd=result.lbp_per_usd,
    )


@router.post("", status_code=status.HTTP_201_CREATED, response_model=SubscriptionOut)
def create_subscription(
    body: SubscriptionIn,
    user_id: int = Depends(get_current_user_id),
    container: Container = Depends(get_container),
) -> SubscriptionOut:
    item = _service(container).create(user_id, body.to_values())
    return SubscriptionOut.from_subscription(item, monthly_share(item.amount, item.repeats))


@router.put("/{subscription_id}", response_model=SubscriptionOut)
def update_subscription(
    subscription_id: int,
    body: SubscriptionIn,
    user_id: int = Depends(get_current_user_id),
    container: Container = Depends(get_container),
) -> SubscriptionOut:
    item = _service(container).update(user_id, subscription_id, body.to_values())
    return SubscriptionOut.from_subscription(item, monthly_share(item.amount, item.repeats))


@router.delete("/{subscription_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_subscription(
    subscription_id: int,
    user_id: int = Depends(get_current_user_id),
    container: Container = Depends(get_container),
) -> Response:
    """Removes it. Payments already saved stay, as receipts."""
    _service(container).delete(user_id, subscription_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{subscription_id}/payments", response_model=PaymentOut)
def answer_payment(
    subscription_id: int,
    body: PaymentIn,
    user_id: int = Depends(get_current_user_id),
    container: Container = Depends(get_container),
) -> PaymentOut:
    """The answer to "Did it renew?" for one payment date: `paid` saves it as a receipt, `skipped` saves nothing.
    409 when that date was already answered."""
    receipt_id = _service(container).answer(user_id, subscription_id, body.payment_date, body.answer_value, body.amount)
    return PaymentOut(receipt_id=receipt_id)

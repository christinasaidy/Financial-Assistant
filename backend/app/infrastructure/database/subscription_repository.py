from datetime import date

from sqlalchemy import Connection, Row, text
from sqlalchemy.exc import IntegrityError

from app.domain.shared.currency import Currency
from app.domain.subscriptions.subscription import (
    Answer,
    Payment,
    Repeats,
    Subscription,
    SubscriptionValues,
)

_COLUMNS = "id, name, amount, currency, repeats, next_payment, anchor_day, category_id, remind_days, created_at"


def _subscription(row: Row) -> Subscription:
    return Subscription(
        id=row.id,
        name=row.name,
        amount=row.amount,
        currency=Currency(row.currency),
        repeats=Repeats(row.repeats),
        next_payment=row.next_payment,
        anchor_day=row.anchor_day,
        category_id=row.category_id,
        remind_days=row.remind_days,
        created_at=row.created_at,
    )


def _values(values: SubscriptionValues, anchor_day: int) -> dict[str, object]:
    return {
        "name": values.name,
        "amount": values.amount,
        "currency": Currency(values.currency).value,
        "repeats": Repeats(values.repeats).value,
        "next_payment": values.next_payment,
        "anchor_day": anchor_day,
        "category_id": values.category_id,
        "remind_days": values.remind_days,
    }


class SqlSubscriptionRepository:
    """Works on a connection already scoped to one user; rows are owned by `app_user_id()`."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def list_all(self) -> list[Subscription]:
        rows = self._conn.execute(text(f"SELECT {_COLUMNS} FROM subscriptions ORDER BY next_payment, lower(name), id"))
        return [_subscription(row) for row in rows]

    def get(self, subscription_id: int) -> Subscription | None:
        row = self._conn.execute(
            text(f"SELECT {_COLUMNS} FROM subscriptions WHERE id = :id"), {"id": subscription_id}
        ).one_or_none()
        return _subscription(row) if row else None

    def add(self, values: SubscriptionValues, anchor_day: int) -> Subscription:
        row = self._conn.execute(
            text(
                f"""
                INSERT INTO subscriptions
                    (user_id, name, amount, currency, repeats, next_payment, anchor_day, category_id, remind_days)
                VALUES (app_user_id(), :name, :amount, :currency, :repeats, :next_payment, :anchor_day, :category_id,
                        :remind_days)
                RETURNING {_COLUMNS}
                """
            ),
            _values(values, anchor_day),
        ).one()
        return _subscription(row)

    def update(self, subscription_id: int, values: SubscriptionValues, anchor_day: int) -> Subscription | None:
        row = self._conn.execute(
            text(
                f"""
                UPDATE subscriptions SET name = :name, amount = :amount, currency = :currency, repeats = :repeats,
                    next_payment = :next_payment, anchor_day = :anchor_day, category_id = :category_id,
                    remind_days = :remind_days, updated_at = now()
                WHERE id = :id
                RETURNING {_COLUMNS}
                """
            ),
            _values(values, anchor_day) | {"id": subscription_id},
        ).one_or_none()
        return _subscription(row) if row else None

    def set_next_payment(self, subscription_id: int, next_payment: date) -> None:
        self._conn.execute(
            text("UPDATE subscriptions SET next_payment = :next_payment, updated_at = now() WHERE id = :id"),
            {"id": subscription_id, "next_payment": next_payment},
        )

    def delete(self, subscription_id: int) -> bool:
        return self._conn.execute(text("DELETE FROM subscriptions WHERE id = :id"), {"id": subscription_id}).rowcount > 0

    def payments(self, subscription_id: int, limit: int) -> list[Payment]:
        rows = self._conn.execute(
            text(
                "SELECT p.payment_date, p.answer, p.receipt_id, r.total, r.currency "
                "FROM subscription_payments p LEFT JOIN receipts r ON r.id = p.receipt_id "
                "WHERE p.subscription_id = :id ORDER BY p.payment_date DESC LIMIT :limit"
            ),
            {"id": subscription_id, "limit": limit},
        ).all()
        return [_payment(row) for row in rows]

    def paid_with(self, receipt_id: int) -> int | None:
        return self._conn.execute(
            text("SELECT subscription_id FROM subscription_payments WHERE receipt_id = :id"), {"id": receipt_id}
        ).scalar_one_or_none()

    def paid_receipt_ids(self) -> set[int]:
        rows = self._conn.execute(text("SELECT receipt_id FROM subscription_payments WHERE receipt_id IS NOT NULL"))
        return set(rows.scalars())

    def add_payment(self, subscription_id: int, payment_date: date, answer: Answer, receipt_id: int | None) -> bool:
        # A savepoint, so a second answer for the same date fails alone and the caller decides what that means.
        try:
            with self._conn.begin_nested():
                self._conn.execute(
                    text(
                        """
                        INSERT INTO subscription_payments (user_id, subscription_id, payment_date, answer, receipt_id)
                        VALUES (app_user_id(), :subscription_id, :payment_date, :answer, :receipt_id)
                        """
                    ),
                    {
                        "subscription_id": subscription_id,
                        "payment_date": payment_date,
                        "answer": answer.value,
                        "receipt_id": receipt_id,
                    },
                )
        except IntegrityError:
            return False
        return True

    def answered(self, subscription_id: int, payment_date: date) -> Answer | None:
        value = self._conn.execute(
            text("SELECT answer FROM subscription_payments WHERE subscription_id = :id AND payment_date = :day"),
            {"id": subscription_id, "day": payment_date},
        ).scalar_one_or_none()
        return Answer(value) if value else None


def _payment(row: Row) -> Payment:
    currency = Currency(row.currency) if row.currency else None
    return Payment(row.payment_date, Answer(row.answer), row.receipt_id, row.total, currency)

"""The monthly summary email (look E1, chosen by Christina on 2026-12-01): the Home screen's invoice as an email.

Pure: it turns the month's figures into a subject, an HTML body and a plain-text body, and sends nothing.

Email apps do not load web fonts and many strip <style> blocks, so the HTML is tables with inline styles in the
phone's own fonts, and the ف logo is a cobalt cell with the letter in it (no image to block or to host). Every name
comes from the user's data and is escaped. Figures are formatted here, never worked out: the service passes them in.
"""

import html
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.domain.shared.currency import Currency

SANS = "-apple-system,'SF Pro Text','Helvetica Neue',Helvetica,Arial,sans-serif"
MONO = "Menlo,'SF Mono',Consolas,'Courier New',monospace"
ARABIC = "'Geeza Pro','SF Arabic','Noto Naskh Arabic','Segoe UI',Tahoma,Arial,sans-serif"

# The app's colours (frontend design tokens): the grey page, the paper, ink, the soft greys, cobalt and red.
BG, PAPER, INK, SOFT, CAP, RULE = "#E3E4E6", "#EFEEEB", "#1A1A1A", "#55544F", "#4A4944", "#D3D2CE"
COBALT, RED, TRACK = "#2340C8", "#8E1B14", "#D6D5D1"

# The category inks (D070), as on Home: a shared category's own; a user's own category one of these, always the
# same for the same name (the app's hash); no category, grey.
SHARED_INKS = {
    "Groceries": "#1D6B3F", "Dining": "#A64300", "Transport": "#2340C8", "Subscriptions": "#0E6E73",
    "Utilities": "#55606E", "Health": "#9B2C5E", "Shopping": "#6A3D9A", "Entertainment": "#0F6A9A",
    "Household": "#6B6421",
}  # fmt: skip
OTHER_INK = "#7A7974"
NO_CATEGORY = "Uncategorized"


def category_ink(name: str | None) -> str:
    """The same ink the app gives the category (frontend categoryInk)."""
    if not name or name == NO_CATEGORY:
        return OTHER_INK
    if name in SHARED_INKS:
        return SHARED_INKS[name]
    key = " ".join(name.strip().lower().split())
    value = 0
    for char in key:
        value = (value * 31 + ord(char)) & 0xFFFFFFFF
    inks = list(SHARED_INKS.values())
    return inks[value % len(inks)]


@dataclass(frozen=True)
class BudgetLine:
    category: str
    currency: Currency
    limit: Decimal
    spent: Decimal


@dataclass(frozen=True)
class CategoryLine:
    name: str
    amount_usd: Decimal


@dataclass(frozen=True)
class ShopLine:
    name: str
    receipts: int
    amount_usd: Decimal


@dataclass(frozen=True)
class ComingPayment:
    name: str
    day: date
    amount: Decimal
    currency: Currency


@dataclass(frozen=True)
class MonthSummary:
    """Everything the email shows, worked out by the service exactly as the app's screens work it out."""

    first_name: str | None
    month: date  # the first day
    total_usd: Decimal  # everything converted into dollars, as Home shows it
    paid_usd: Decimal  # the receipts in dollars, as they were
    paid_lbp: Decimal  # the receipts in pounds, as they were
    lbp_per_usd: Decimal  # today's rate, shown as Home shows it
    receipt_count: int
    previous_total_usd: Decimal | None  # the month before, or None when it had no receipts
    budgets: tuple[BudgetLine, ...]
    other_categories: tuple[CategoryLine, ...]  # the month's categories that have no budget, largest first
    shops: tuple[ShopLine, ...]  # where the most was spent, largest first
    coming_up: tuple[ComingPayment, ...]  # the next subscription payments from today


@dataclass(frozen=True)
class RenderedEmail:
    subject: str
    html: str
    text: str


def money(amount: Decimal, currency: Currency = Currency.USD) -> str:
    """$428.13 (always with cents, like a receipt) or 6,350,000 LBP."""
    if currency is Currency.LBP:
        return f"{amount.quantize(Decimal(1), ROUND_HALF_UP):,} LBP"
    cents = amount.quantize(Decimal("0.01"), ROUND_HALF_UP)
    sign = "−" if cents < 0 else ""
    return f"{sign}${abs(cents):,.2f}"


def month_name(month: date) -> str:
    return month.strftime("%B")


def _short_day(day: date) -> str:
    return f"{day.day} {day.strftime('%b')}"


def subject(summary: MonthSummary) -> str:
    return f"Your {month_name(summary.month)} on Fatourati: {money(summary.total_usd)}"


def _change(summary: MonthSummary) -> str | None:
    """"−$38.20 vs October", or None when the month before had nothing to compare with."""
    if summary.previous_total_usd is None:
        return None
    difference = summary.total_usd - summary.previous_total_usd
    before = month_name(date(summary.month.year - (summary.month.month == 1), (summary.month.month - 2) % 12 + 1, 1))
    sign = "+" if difference > 0 else ""
    return f"{sign}{money(difference)} vs {before}"


def _paid_line(summary: MonthSummary) -> str:
    """"$357.18 + 6,350,000 LBP · 89,500", as Home's fine print; one currency alone has no rate."""
    parts = []
    if summary.paid_usd:
        parts.append(money(summary.paid_usd))
    if summary.paid_lbp:
        parts.append(money(summary.paid_lbp, Currency.LBP))
    line = " + ".join(parts)
    if summary.paid_lbp:
        line += f" · {summary.lbp_per_usd.quantize(Decimal(1), ROUND_HALF_UP):,}"
    return line


def _receipts_words(count: int) -> str:
    return "1 receipt" if count == 1 else f"{count} receipts"


# --- HTML ---


def _e(value: str) -> str:
    return html.escape(value, quote=True)


def _cap(text: str, colour: str = CAP) -> str:
    return (f'<span style="font-family:{MONO};font-size:10.5px;line-height:14px;letter-spacing:1px;'
            f'text-transform:uppercase;color:{colour}">{_e(text)}</span>')  # fmt: skip


def _section(title: str, right: str = "") -> str:
    right_cell = f'<td align="right" style="padding:22px 0 8px;border-bottom:1px solid {INK}">{_cap(right, INK)}</td>' if right else ""
    return (f'<tr><td colspan="3" style="padding:0"><table role="presentation" width="100%" cellpadding="0" '
            f'cellspacing="0" border="0"><tr><td style="padding:22px 0 8px;border-bottom:1px solid {INK}">'
            f"{_cap(title, INK)}</td>{right_cell}</tr></table></td></tr>")


def _swatch(ink: str) -> str:
    return (f'<span style="display:inline-block;width:8px;height:8px;background:{ink};margin-right:8px;'
            'vertical-align:middle"></span>')


def _row(name_html: str, middle: str, value: str, value_colour: str = INK) -> str:
    return (f'<tr><td style="padding:11px 10px 11px 0;border-bottom:1px solid {RULE};font-family:{SANS};font-size:14.5px;'
            f'color:{INK}">{name_html}</td><td align="right" style="padding:11px 10px 11px 0;border-bottom:1px solid {RULE};'
            f'font-family:{MONO};font-size:13px;color:{SOFT};white-space:nowrap">{middle}</td><td align="right" '
            f'style="padding:11px 0;border-bottom:1px solid {RULE};font-family:{MONO};font-size:14px;color:{value_colour};'
            f'white-space:nowrap">{value}</td></tr>')  # fmt: skip


def _bar(line: BudgetLine, ink: str) -> str:
    """Over budget: the ink up to the limit, then red for what is over (D071), as on Home."""
    if line.limit <= 0:
        return ""
    if line.spent > line.limit:
        within = int((line.limit / line.spent * 100).quantize(Decimal(1), ROUND_HALF_UP))
        cells = (f'<td width="{within}%" style="background:{ink};height:3px;font-size:0;line-height:0">&nbsp;</td>'
                 f'<td width="{100 - within}%" style="background:{RED};height:3px;font-size:0;line-height:0">&nbsp;</td>')  # fmt: skip
    else:
        used = int((line.spent / line.limit * 100).quantize(Decimal(1), ROUND_HALF_UP))
        cells = f'<td width="{max(used, 0)}%" style="background:{ink};height:3px;font-size:0;line-height:0">&nbsp;</td>'
        if used < 100:
            cells += f'<td width="{100 - used}%" style="background:{TRACK};height:3px;font-size:0;line-height:0">&nbsp;</td>'
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:6px">'
            f"<tr>{cells}</tr></table>")  # fmt: skip


def _budget_row(line: BudgetLine) -> str:
    ink = category_ink(line.category)
    over = line.spent > line.limit
    left = (f'<span style="color:{RED};font-size:12px">{money(line.spent - line.limit, line.currency)} over</span>' if over
            else f'<span style="color:{SOFT};font-size:12px">{money(line.limit - line.spent, line.currency)} left</span>')  # fmt: skip
    name = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
            f'<td style="font-family:{SANS};font-size:14.5px;color:{INK}">{_swatch(ink)}{_e(line.category)}</td>'
            f'<td align="right" style="font-family:{SANS}">{left}</td></tr></table>{_bar(line, ink)}')  # fmt: skip
    return _row(name, money(line.limit, line.currency), money(line.spent, line.currency), RED if over else INK)


def render_html(summary: MonthSummary) -> str:
    name = month_name(summary.month)
    change = _change(summary)
    rows = []
    if summary.budgets:
        rows.append(_section("Budgets", "Budget · Spent"))
        rows += [_budget_row(line) for line in summary.budgets]
    if summary.other_categories:
        rows.append(_section("Everything else" if summary.budgets else "By category"))
        rows += [_row(f"{_swatch(category_ink(line.name))}{_e(line.name)}", "", money(line.amount_usd))
                 for line in summary.other_categories]  # fmt: skip
    if summary.shops:
        rows.append(_section("Where you spent most"))
        rows += [_row(f'{_e(shop.name)}<span style="color:{SOFT};font-size:12.5px"> · {_receipts_words(shop.receipts)}</span>',
                      "", money(shop.amount_usd)) for shop in summary.shops]  # fmt: skip
    if summary.coming_up:
        rows.append(_section("Coming up"))
        rows += [_row(_e(payment.name), _short_day(payment.day), money(payment.amount, payment.currency))
                 for payment in summary.coming_up]  # fmt: skip
    billed = f"Billed to {_e(summary.first_name)}" if summary.first_name else f"Your {name}"
    change_cell = (f'<td align="right" valign="bottom" style="font-family:{MONO};font-size:12px;line-height:16px;color:{SOFT}">'
                   f"{_e(change)}</td>") if change else ""  # fmt: skip
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><meta name="supported-color-schemes" content="light">
<title>{_e(subject(summary))}</title></head>
<body style="margin:0;padding:0;background:{BG}">
<div style="display:none;max-height:0;overflow:hidden">{_e(_receipts_words(summary.receipt_count))} in {name}.</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="{BG}" style="background:{BG}">
<tr><td align="center" style="padding:0 12px 28px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:480px">
<tr><td style="padding:20px 8px 14px">
  <table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>
    <td width="26" height="26" align="center" valign="middle" bgcolor="{COBALT}" style="width:26px;height:26px;border-radius:6px;background:{COBALT};color:#FFFFFF;font-family:{ARABIC};font-size:17px;font-weight:700;line-height:26px">ف</td>
    <td style="padding-left:9px;font-family:{SANS};font-size:17px;font-weight:600;color:{INK}">Fatourati</td>
  </tr></table>
</td></tr>
<tr><td bgcolor="{PAPER}" style="background:{PAPER};padding:18px 18px 20px;border:1px solid #CFCFCC">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
    <tr><td style="padding:0">{_cap("Summary", COBALT)}</td><td align="right" style="padding:0">{_cap(summary.month.strftime("%b %Y"))}</td></tr>
  </table>
  <div style="font-family:{SANS};font-size:14px;color:#46453F;margin-top:12px">{billed}</div>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:2px"><tr>
    <td style="font-family:{MONO};font-size:40px;line-height:46px;font-weight:500;letter-spacing:-1.5px;color:{INK}">{money(summary.total_usd)}</td>
    {change_cell}
  </tr></table>
  <div style="font-family:{MONO};font-size:12px;line-height:17px;color:#46453F;margin-top:4px">{_e(_paid_line(summary))}</div>
  <div style="font-family:{MONO};font-size:12px;line-height:17px;color:#46453F">{_receipts_words(summary.receipt_count)}</div>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
    {"".join(rows)}
  </table>
</td></tr>
<tr><td style="padding:16px 8px 0;font-family:{SANS};font-size:12px;line-height:18px;color:{SOFT}">You asked the assistant for this summary. Fatourati emails you only when you ask, and only at the address you signed in with.</td></tr>
</table>
</td></tr></table>
</body></html>
"""


def render_text(summary: MonthSummary) -> str:
    """The same summary as plain text, for email apps that show no HTML."""
    lines = [f"Fatourati: your {month_name(summary.month)} {summary.month.year}", "",
             f"Total: {money(summary.total_usd)} ({_receipts_words(summary.receipt_count)})", _paid_line(summary)]  # fmt: skip
    change = _change(summary)
    if change:
        lines.append(change)
    if summary.budgets:
        lines += ["", "BUDGETS"]
        for line in summary.budgets:
            state = "over" if line.spent > line.limit else "left"
            difference = abs(line.limit - line.spent)
            lines.append(f"{line.category}: {money(line.spent, line.currency)} of {money(line.limit, line.currency)} "
                         f"({money(difference, line.currency)} {state})")  # fmt: skip
    if summary.other_categories:
        lines += ["", "EVERYTHING ELSE" if summary.budgets else "BY CATEGORY"]
        lines += [f"{line.name}: {money(line.amount_usd)}" for line in summary.other_categories]
    if summary.shops:
        lines += ["", "WHERE YOU SPENT MOST"]
        lines += [f"{shop.name}: {money(shop.amount_usd)} ({_receipts_words(shop.receipts)})" for shop in summary.shops]
    if summary.coming_up:
        lines += ["", "COMING UP"]
        lines += [f"{p.name}, {_short_day(p.day)}: {money(p.amount, p.currency)}" for p in summary.coming_up]
    lines += ["", "You asked the assistant for this summary. Fatourati emails you only when you ask."]
    return "\n".join(lines) + "\n"


def render(summary: MonthSummary) -> RenderedEmail:
    return RenderedEmail(subject(summary), render_html(summary), render_text(summary))

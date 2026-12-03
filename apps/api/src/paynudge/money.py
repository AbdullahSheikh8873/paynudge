"""Money arithmetic (FR-04). Integers and Decimal only: a float never touches an amount.

Amounts are integer minor units (``*_cents``; for JPY that is whole yen). A line amount is
``quantity x unit price``, rounded half-up to a whole minor unit **per line**, and the invoice
total is the exact integer sum of the line amounts, so the lines always add up to the total
shown to the client. See docs/adr/0007-money-and-invoice-numbers.md.
"""

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal

from paynudge.currencies import MINOR_UNITS


def line_amount_cents(quantity: Decimal, unit_price_cents: int) -> int:
    # Refuse floats (and bools, which are ints in Python) loudly instead of rounding them.
    if not isinstance(quantity, Decimal) or type(unit_price_cents) is not int:
        raise TypeError("quantity must be a Decimal and unit_price_cents an int")
    exact = quantity * unit_price_cents
    return int(exact.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def total_cents(lines: Iterable[tuple[Decimal, int]]) -> int:
    return sum((line_amount_cents(quantity, price) for quantity, price in lines), start=0)


def format_amount(amount_cents: int, currency: str) -> str:
    """15630, "EUR" -> "156.30 EUR"; 30000, "JPY" -> "30,000 JPY". Integer arithmetic only."""
    if type(amount_cents) is not int:
        raise TypeError("amount_cents must be an int")
    digits = MINOR_UNITS[currency]
    sign = "-" if amount_cents < 0 else ""
    whole, fraction = divmod(abs(amount_cents), 10**digits)
    text = f"{whole:,}" if digits == 0 else f"{whole:,}.{fraction:0{digits}d}"
    return f"{sign}{text} {currency}"

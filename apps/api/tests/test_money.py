"""FR-04: money is integer minor units; rounding is half-up per line; floats are refused."""

from decimal import Decimal

import pytest

from paynudge.currencies import ISO_4217_PUBLISHED, MINOR_UNITS, is_currency
from paynudge.money import format_amount, line_amount_cents, total_cents


@pytest.mark.parametrize(
    ("quantity", "unit_price_cents", "expected"),
    [
        ("3", 1210, 3630),  # 3 x 12.10 = 36.30
        ("1.5", 8000, 12000),  # 1.5 hours at 80.00
        ("0.333", 100, 33),  # 33.3 cents -> 33
        ("0.5", 1, 1),  # exactly half a cent rounds up
        ("0.005", 100, 1),  # 0.5 -> 1
        ("0.004", 100, 0),  # 0.4 -> 0
        ("1000000", 1_000_000_000_000, 10**18),  # the largest line: exact, no overflow
    ],
)
def test_line_amount(quantity: str, unit_price_cents: int, expected: int) -> None:
    assert line_amount_cents(Decimal(quantity), unit_price_cents) == expected


def test_total_is_the_sum_of_rounded_lines() -> None:
    # 3 lines of 1/3 hour at 1.00 = 33 + 33 + 33 = 99, not round(100.0) = 100.
    lines = [(Decimal("0.333"), 100)] * 3
    assert total_cents(lines) == 99


def test_total_of_no_lines_is_zero() -> None:
    assert total_cents([]) == 0


def test_float_classic_is_exact_here() -> None:
    # 0.1 + 0.2 != 0.3 with floats; with Decimal and integer cents it is exact.
    assert total_cents([(Decimal("0.1"), 100), (Decimal("0.2"), 100)]) == 30


@pytest.mark.parametrize(
    ("quantity", "unit_price_cents"),
    [(1.5, 100), (Decimal("1"), 10.0), (Decimal("1"), True), ("1", 100)],
)
def test_floats_and_other_types_are_refused(quantity: object, unit_price_cents: object) -> None:
    with pytest.raises(TypeError):
        line_amount_cents(quantity, unit_price_cents)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("amount", "currency", "expected"),
    [
        (15630, "EUR", "156.30 EUR"),
        (5, "EUR", "0.05 EUR"),
        (123456789, "USD", "1,234,567.89 USD"),
        (30000, "JPY", "30,000 JPY"),
        (1500, "KWD", "1.500 KWD"),
        (-250, "EUR", "-2.50 EUR"),
    ],
)
def test_format_amount_uses_the_currency_minor_units(
    amount: int, currency: str, expected: str
) -> None:
    assert format_amount(amount, currency) == expected


def test_format_amount_refuses_a_float() -> None:
    with pytest.raises(TypeError):
        format_amount(156.3, "EUR")  # type: ignore[arg-type]


def test_currency_list_has_the_expected_minor_units() -> None:
    assert ISO_4217_PUBLISHED
    assert MINOR_UNITS["EUR"] == 2
    assert MINOR_UNITS["JPY"] == 0
    assert MINOR_UNITS["KWD"] == 3
    assert is_currency("PKR")
    for not_a_circulating_currency in ("XXX", "XTS", "XAU", "USN", "ABC", "eur"):
        assert not is_currency(not_a_circulating_currency)

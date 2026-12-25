import pytest

from simulation.product.currency import UnsupportedCurrencyError, price_in_inr


def test_prices_become_rupees() -> None:
    assert price_in_inr(499, "INR") == 499
    assert price_in_inr(20, " usd ") == pytest.approx(1849.14)
    assert price_in_inr(20, "USD", {"USD": 100}) == 2000
    assert price_in_inr(None, "USD") is None


def test_unknown_currency_is_refused_rather_than_read_as_rupees() -> None:
    with pytest.raises(UnsupportedCurrencyError, match="XYZ"):
        price_in_inr(20, "XYZ")

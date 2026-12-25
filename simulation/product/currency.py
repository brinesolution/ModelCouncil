from __future__ import annotations

# RBI reference rates of 17 March 2026, the latest found when this table was written.
# Set MODEL_COUNCIL_FX_TO_INR to use newer ones.
DEFAULT_RATES_TO_INR: dict[str, float] = {
    "INR": 1.0,
    "USD": 92.457,
    "EUR": 106.095,
    "GBP": 122.827,
    "JPY": 0.5799,
}


class UnsupportedCurrencyError(ValueError):
    pass


def price_in_inr(
    price: float | None,
    currency: str,
    rates: dict[str, float] | None = None,
) -> float | None:
    table = {**DEFAULT_RATES_TO_INR, **(rates or {})}
    code = currency.strip().upper()
    if code not in table:
        raise UnsupportedCurrencyError(
            f"Currency {code} is not supported. Use one of: {', '.join(sorted(table))}."
        )
    if price is None or code == "INR":
        return price
    return round(price * table[code], 2)

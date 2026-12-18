"""Преобразование значений PostgreSQL в JSON-совместимые значения."""

from datetime import date, datetime
from decimal import Decimal


# Преобразует даты и десятичные числа для стандартного JSON-кодировщика.
def json_value(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"Unsupported diagnostic value: {type(value).__name__}")

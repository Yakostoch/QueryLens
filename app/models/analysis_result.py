"""Результат анализа без зависимости от оформления и интерфейса."""

from copy import deepcopy
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class AnalysisResult:
    payload: dict[str, Any]
    context: str = "Запрос"

    # Возвращает независимую копию диагностических данных для экспорта.
    def to_dict(self) -> dict[str, Any]:
        return deepcopy(self.payload)

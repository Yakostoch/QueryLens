"""Сохранение результатов и чтение диагностических пакетов прежних версий."""

import json

from app.models.analysis_result import AnalysisResult
from app.models.json_values import json_value

MARKER = "ДИАГНОСТИЧЕСКИЕ ДАННЫЕ В JSON\n"
RECORD_TYPE = "querylens.analysis"


# Форматирует диагностические данные в JSON без параметров подключения.
def format_analysis_json(result: AnalysisResult) -> str:
    return json.dumps(result.payload, ensure_ascii=False, indent=2, default=json_value)


# Сериализует результат для истории, сохраняя поддержку прежних строковых записей.
def serialize_analysis_result(result: AnalysisResult | str) -> str:
    if isinstance(result, str):
        return result
    if not isinstance(result, AnalysisResult):
        raise TypeError("Expected AnalysisResult or a legacy report string")
    return json.dumps(
        {
            "record_type": RECORD_TYPE,
            "version": 1,
            "context": result.context,
            "payload": result.payload,
        },
        ensure_ascii=False,
        default=json_value,
    )


# Восстанавливает новый результат из JSON-конверта истории.
def deserialize_analysis_result(text: str) -> AnalysisResult:
    data = json.loads(text)
    if not isinstance(data, dict) or data.get("record_type") != RECORD_TYPE:
        raise ValueError("Not a structured analysis result")
    if data.get("version") != 1:
        raise ValueError("Unsupported analysis result version")
    if not isinstance(data.get("payload"), dict) or not isinstance(data.get("context"), str):
        raise ValueError("Invalid analysis result structure")
    return AnalysisResult(data["payload"], data["context"])


# Извлекает данные из результата, JSON или прежнего текстового отчёта.
def analysis_payload(value: AnalysisResult | dict | str) -> dict:
    if isinstance(value, AnalysisResult):
        return value.to_dict()
    if isinstance(value, str):
        _, separator, raw = value.rpartition(MARKER)
        data = json.loads(raw if separator else value)
    else:
        data = value
    if isinstance(data, dict) and data.get("record_type") == RECORD_TYPE:
        return deserialize_analysis_result(json.dumps(data)).to_dict()
    if not isinstance(data, dict):
        raise ValueError("Expected diagnostic JSON object")
    return data

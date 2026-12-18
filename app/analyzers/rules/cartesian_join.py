"""Проверка cartesian_join."""


# Выбирает соединения из несвязанных областей и отмечает неопределённую связность.
def candidates(syntax):
    scopes = syntax.get("source_connection_graph", {}).get("scopes", [])
    disconnected = {scope["scope_id"] for scope in scopes if scope["status"] == "disconnected"}
    unknown = any(scope["status"] == "unknown" for scope in scopes)
    return [
        item for item in syntax["features"]["joins"] if item["scope_id"] in disconnected
    ], unknown

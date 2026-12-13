import re
from pathlib import Path

import duckdb


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATABASE_PATH = PROJECT_ROOT / "data" / "database" / "insight_agent.duckdb"


def _contains_multiple_statements(sql: str) -> bool:
    """Detect statement separators while ignoring quoted text and SQL comments."""
    quote = None
    line_comment = False
    block_comment = False
    statement_ended = False
    index = 0

    while index < len(sql):
        char = sql[index]
        next_char = sql[index + 1] if index + 1 < len(sql) else ""

        if line_comment:
            if char == "\n":
                line_comment = False
            index += 1
            continue

        if block_comment:
            if char == "*" and next_char == "/":
                block_comment = False
                index += 2
            else:
                index += 1
            continue

        if quote:
            if char == quote:
                if next_char == quote:
                    index += 2
                    continue
                quote = None
            elif char == "\\" and next_char:
                index += 2
                continue
            index += 1
            continue

        if char == "-" and next_char == "-":
            line_comment = True
            index += 2
            continue

        if char == "/" and next_char == "*":
            block_comment = True
            index += 2
            continue

        if char in ("'", '"', "`"):
            if statement_ended:
                return True
            quote = char
            index += 1
            continue

        if char == ";":
            statement_ended = True
            index += 1
            continue

        if statement_ended and not char.isspace():
            return True

        index += 1

    return False


def query_database(sql: str) -> list[dict]:
    """Execute one read only SELECT query against the InsightAgent database."""
    if not sql or not sql.strip():
        raise ValueError("SQL query cannot be empty.")

    sql = sql.strip()
    sql = re.sub(r"^`{3}(?:sql)?\s*", "", sql, flags=re.IGNORECASE)
    sql = re.sub(r"\s*`{3}$", "", sql).strip()

    if not re.match(r"^(SELECT|WITH)\b", sql, flags=re.IGNORECASE):
        raise ValueError("Only SELECT queries are allowed.")
    if _contains_multiple_statements(sql):
        raise ValueError("Only one SQL statement is allowed.")

    if not DATABASE_PATH.exists():
        raise FileNotFoundError(f"InsightAgent database not found at {DATABASE_PATH}")

    connection = duckdb.connect(str(DATABASE_PATH), read_only=True)
    try:
        result = connection.execute(sql).fetchdf()
        return result.to_dict(orient="records")
    finally:
        connection.close()

"""SQL safety check: allow only a single read-only query over Chinook tables."""

import sqlglot
from sqlglot import exp
from sqlglot.optimizer.scope import build_scope

TABLES = {
    "album",
    "artist",
    "customer",
    "employee",
    "genre",
    "invoice",
    "invoice_line",
    "media_type",
    "playlist",
    "playlist_track",
    "track",
}
BLOCKED = (
    "pg_",
    "set_config",
    "dblink",
    "lo_",
    "query_to",
    "table_to",
    "schema_to",
    "database_to",
    "cursor_to",
)
# Statements or clauses that can change data, schema, or session state.
FORBIDDEN_NODES = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Merge,
    exp.Create,
    exp.Drop,
    exp.Alter,
    exp.TruncateTable,
    exp.Grant,
    exp.Revoke,
    exp.Copy,
    exp.Transaction,
    exp.Commit,
    exp.Rollback,
    exp.Set,
    exp.Use,
    exp.Pragma,
    exp.Execute,
    exp.Command,
    exp.Analyze,
    exp.Comment,
    exp.Kill,
    exp.Into,
    exp.Lock,
)


def check(sql):
    """Raise ValueError unless sql is one read-only SELECT over allowlisted tables."""
    try:
        parts = sqlglot.parse(sql, read="postgres")
    except sqlglot.errors.ParseError as error:
        raise ValueError(f"Could not parse SQL: {error}") from error

    parts = [part for part in parts if part is not None]
    if len(parts) != 1 or not isinstance(parts[0], exp.Query):
        raise ValueError("Only a single SELECT query is allowed")

    tree = parts[0]
    for node in tree.walk():
        if isinstance(node, FORBIDDEN_NODES):
            raise ValueError(
                "Only read-only SELECT queries are allowed "
                f"(found {type(node).__name__})"
            )

    ctes = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        name, schema, catalog = table.name.lower(), table.db.lower(), table.catalog.lower()
        if not name:  # A function used in FROM, checked below.
            continue
        if catalog or schema not in ("", "public") or name not in TABLES | ctes:
            raise ValueError(f"Table not allowed: {table.name}")

    for func in tree.find_all(exp.Func):
        name = func.name if isinstance(func, exp.Anonymous) else func.sql_name()
        if name.lower().startswith(BLOCKED):
            raise ValueError(f"Function not allowed: {name.lower()}")


def uses_data(sql):
    """True if the query reads at least one real (non-CTE) allowlisted table."""
    tree = sqlglot.parse_one(sql, read="postgres")
    scope = build_scope(tree)
    if scope is None:
        return False
    return any(
        isinstance(source, exp.Table) and source.name.lower() in TABLES
        for s in scope.traverse()
        for _alias, source in s.selected_sources.values()
    )

"""SQL safety check: allow only a single read-only PostgreSQL query."""

import sqlglot
from sqlglot import exp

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
    """Raise ValueError unless sql is exactly one read-only SELECT query."""
    try:
        statements = sqlglot.parse(sql, read="postgres")
    except sqlglot.errors.ParseError as error:
        raise ValueError(f"Could not parse SQL: {error}") from error

    statements = [statement for statement in statements if statement is not None]
    if len(statements) != 1 or not isinstance(statements[0], exp.Query):
        raise ValueError("Only a single SELECT query is allowed")

    for node in statements[0].walk():
        if isinstance(node, FORBIDDEN_NODES):
            raise ValueError(
                "Only read-only SELECT queries are allowed "
                f"(found {type(node).__name__})"
            )

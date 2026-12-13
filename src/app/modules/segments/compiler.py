import re
from typing import Any

from sqlalchemy import ColumnElement, String, and_, cast, exists, or_, select

from app.core.errors import DomainValidationError
from app.modules.customers.models import Customer, CustomerTag, Tag

ALLOWED_FIELDS = {"email", "first_name", "last_name", "phone", "created_at", "tag"}
ATTR_PATTERN = re.compile(r"^attributes\.([a-zA-Z0-9_]{1,64})$")


def compile_rule_tree(node: dict[str, Any]) -> ColumnElement[bool]:
    """Compile a validated rule tree dict into a SQLAlchemy boolean expression.

    Never uses raw SQL strings or eval().
    """
    if "op" in node:
        op = node["op"]
        children = node.get("children", [])
        if not children:
            raise DomainValidationError(
                "Rule group must have at least one child",
                code="INVALID_SEGMENT_RULE",
            )
        compiled = [compile_rule_tree(child) for child in children]
        if op == "AND":
            return and_(*compiled)
        if op == "OR":
            return or_(*compiled)
        raise DomainValidationError(
            f"Unsupported logical operator: {op}",
            code="INVALID_SEGMENT_RULE",
        )

    field = node.get("field")
    operator = node.get("operator")
    value = node.get("value")

    if not field or not operator:
        raise DomainValidationError(
            "Rule leaf requires 'field' and 'operator'",
            code="INVALID_SEGMENT_RULE",
        )

    if field == "tag":
        if operator != "has_tag" or not isinstance(value, str):
            raise DomainValidationError(
                "Field 'tag' requires operator 'has_tag' with a string value",
                code="INVALID_SEGMENT_RULE",
            )
        return exists(
            select(CustomerTag.customer_id)
            .join(Tag, Tag.id == CustomerTag.tag_id)
            .where(CustomerTag.customer_id == Customer.id, Tag.name == value.lower())
        )

    column = _resolve_column(field)
    return _apply_operator(column, operator, value)


def _resolve_column(field: str) -> Any:
    if field in ALLOWED_FIELDS:
        return getattr(Customer, field)

    match = ATTR_PATTERN.match(field)
    if match:
        key = match.group(1)
        return cast(Customer.attributes[key].as_string(), String)

    raise DomainValidationError(
        f"Field '{field}' is not in the segment whitelist",
        code="INVALID_SEGMENT_FIELD",
        details={"field": field},
    )


def _apply_operator(column: Any, operator: str, value: Any) -> ColumnElement[bool]:
    if operator == "eq":
        return column == value
    if operator == "ne":
        return column != value
    if operator == "contains":
        if not isinstance(value, str):
            raise DomainValidationError(
                "'contains' requires a string value", code="INVALID_SEGMENT_RULE"
            )
        return column.ilike(f"%{value}%")
    if operator == "in":
        if not isinstance(value, list):
            raise DomainValidationError(
                "'in' requires a list value", code="INVALID_SEGMENT_RULE"
            )
        return column.in_(value)
    if operator == "gt":
        return column > value
    if operator == "lt":
        return column < value
    if operator == "gte":
        return column >= value
    if operator == "lte":
        return column <= value
    if operator == "is_null":
        return column.is_(None) if bool(value) else column.is_not(None)

    raise DomainValidationError(
        f"Unsupported operator '{operator}'", code="INVALID_SEGMENT_RULE"
    )

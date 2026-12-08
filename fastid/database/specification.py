from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from sqlalchemy import ColumnElement, and_, not_, or_


class Specification(ABC):
    """Composable query specification applied to SQLAlchemy statements."""

    @abstractmethod
    def apply(self, stmt: Any) -> Any: ...

    def to_clause(self) -> ColumnElement[bool] | None:
        """Return a SQLAlchemy boolean expression when this spec represents a WHERE predicate."""
        return None

    def __and__(self, other: Specification) -> Specification:
        return AndSpecification(self, other)

    def __or__(self, other: Specification) -> Specification:
        return OrSpecification(self, other)

    def __invert__(self) -> Specification:
        return NotSpecification(self)


class ClauseSpecification(Specification, ABC):
    """Base class for WHERE-clause specifications supporting &, |, and ~ composition."""

    @abstractmethod
    def to_clause(self) -> ColumnElement[bool]: ...

    def apply(self, stmt: Any) -> Any:
        return stmt.where(self.to_clause())


class WhereSpecification(ClauseSpecification):
    """Wrap an arbitrary SQLAlchemy boolean expression as a composable Specification."""

    def __init__(self, clause: ColumnElement[bool]) -> None:
        self.clause = clause

    def to_clause(self) -> ColumnElement[bool]:
        return self.clause


class AndSpecification(Specification):
    def __init__(self, left: Specification, right: Specification) -> None:
        self.left = left
        self.right = right

    def to_clause(self) -> ColumnElement[bool] | None:
        left_clause = self.left.to_clause()
        right_clause = self.right.to_clause()
        if left_clause is not None and right_clause is not None:
            return and_(left_clause, right_clause)
        return None

    def apply(self, stmt: Any) -> Any:
        clause = self.to_clause()
        if clause is not None:
            return stmt.where(clause)
        return self.right.apply(self.left.apply(stmt))


class OrSpecification(ClauseSpecification):
    def __init__(self, left: Specification, right: Specification) -> None:
        self.left = left
        self.right = right

    def to_clause(self) -> ColumnElement[bool]:
        left_clause = self.left.to_clause()
        right_clause = self.right.to_clause()
        if left_clause is None or right_clause is None:
            msg = "OR composition requires both specifications to implement to_clause()"
            raise TypeError(msg)
        return or_(left_clause, right_clause)


class NotSpecification(ClauseSpecification):
    def __init__(self, inner: Specification) -> None:
        self.inner = inner

    def to_clause(self) -> ColumnElement[bool]:
        clause = self.inner.to_clause()
        if clause is None:
            msg = "NOT composition requires the specification to implement to_clause()"
            raise TypeError(msg)
        return not_(clause)

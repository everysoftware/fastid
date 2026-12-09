from abc import ABC, abstractmethod
from collections.abc import Iterable, Sequence
from typing import Any, ClassVar, Generic, TypeVar, cast

from sqlalchemy import Select, delete, exists, func, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import NoResultFound
from sqlalchemy.ext.asyncio import AsyncSession

from fastid.database.base import Entity
from fastid.database.exceptions import NoResultFoundError, NotSupportedPaginationError
from fastid.database.schemas import LimitOffset, Page, Pagination, Sorting
from fastid.database.specification import Specification
from fastid.database.utils import EntityID, parse_id, parse_id_or_none

T = TypeVar("T", bound=Entity)
S = TypeVar("S", bound=Select[Any])


class IRepository(ABC, Generic[T]):
    @abstractmethod
    async def add(self, model: T) -> T: ...

    @abstractmethod
    async def add_all(self, models: Iterable[T]) -> list[T]: ...

    @abstractmethod
    async def get(self, ident: EntityID) -> T: ...

    @abstractmethod
    async def get_or_none(self, ident: EntityID) -> T | None: ...

    @abstractmethod
    async def find(self, criteria: Specification) -> T: ...

    @abstractmethod
    async def find_or_none(self, criteria: Specification) -> T | None: ...

    @abstractmethod
    async def delete(self, model: T) -> T: ...

    @abstractmethod
    async def delete_many(self, criteria: Specification) -> int: ...

    @abstractmethod
    async def update_many(self, criteria: Specification, **values: Any) -> int: ...

    @abstractmethod
    async def refresh(self, model: T) -> T: ...

    @abstractmethod
    async def count(self, criteria: Specification | None = None) -> int: ...

    @abstractmethod
    async def exists(self, criteria: Specification) -> bool: ...

    @abstractmethod
    async def list_all(
        self,
        criteria: Specification | None = None,
        sorting: Sorting | None = None,
    ) -> list[T]: ...

    @abstractmethod
    async def get_many(
        self,
        criteria: Specification | None = None,
        pagination: Pagination = LimitOffset(),
        sorting: Sorting = Sorting(),
    ) -> Page[T]: ...


class SQLAlchemyRepository(IRepository[T], ABC):
    model_type: ClassVar[type[Entity]]

    def __init__(
        self,
        session: AsyncSession,
    ) -> None:
        self.session = session

    async def add(self, model: T) -> T:
        self.session.add(model)
        return model

    async def add_all(self, models: Iterable[T]) -> list[T]:
        items = list(models)
        self.session.add_all(items)
        return items

    async def get(self, ident: EntityID) -> T:
        try:
            entity_id = parse_id(ident)
        except (TypeError, ValueError) as e:
            raise NoResultFoundError from e
        try:
            model = await self.session.get_one(self.model_type, entity_id)
        except NoResultFound as e:
            raise NoResultFoundError from e
        return cast(T, model)

    async def get_or_none(self, ident: EntityID) -> T | None:
        entity_id = parse_id_or_none(ident)
        if entity_id is None:
            return None
        model = await self.session.get(self.model_type, entity_id)
        return cast(T | None, model)

    async def find(self, criteria: Specification) -> T:
        stmt = self._apply_params(
            self._select(),
            criteria=criteria,
            pagination=LimitOffset(limit=1),
        )
        result = await self.session.scalars(stmt)
        try:
            model = result.one()
        except NoResultFound as e:
            raise NoResultFoundError from e
        return model

    async def find_or_none(self, criteria: Specification) -> T | None:
        stmt = self._apply_params(
            self._select(),
            criteria=criteria,
            pagination=LimitOffset(limit=1),
        )
        result = await self.session.scalars(stmt)
        return result.one_or_none()

    async def delete(self, model: T) -> T:
        await self.session.delete(model)
        return model

    async def delete_many(self, criteria: Specification) -> int:
        stmt = criteria.apply(delete(self.model_type))
        result = cast(CursorResult[Any], await self.session.execute(stmt))
        return int(result.rowcount or 0)

    async def update_many(self, criteria: Specification, **values: Any) -> int:
        stmt = criteria.apply(update(self.model_type)).values(**values)
        result = cast(CursorResult[Any], await self.session.execute(stmt))
        return int(result.rowcount or 0)

    async def refresh(self, model: T) -> T:
        await self.session.refresh(model)
        return model

    async def count(self, criteria: Specification | None = None) -> int:
        stmt = select(func.count()).select_from(self.model_type)
        if criteria is not None:
            stmt = criteria.apply(stmt)
        total = await self.session.scalar(stmt)
        return int(total or 0)

    async def exists(self, criteria: Specification) -> bool:
        inner = criteria.apply(select(1).select_from(self.model_type))
        found = await self.session.scalar(select(exists(inner)))
        return bool(found)

    async def list_all(
        self,
        criteria: Specification | None = None,
        sorting: Sorting | None = None,
    ) -> list[T]:
        stmt = self._select()
        if criteria is not None:
            stmt = self._apply_criteria(stmt, criteria)
        if sorting is not None:
            stmt = self._apply_sorting(stmt, sorting)
        result = await self.session.scalars(stmt)
        return list(result.all())

    async def get_many(
        self,
        criteria: Specification | None = None,
        pagination: Pagination = LimitOffset(),
        sorting: Sorting | None = None,
    ) -> Page[T]:
        result = await self.session.scalars(
            self._apply_params(
                self._select(),
                criteria=criteria,
                sorting=sorting,
                pagination=pagination,
            ),
        )
        return self._to_page(result.all())

    @staticmethod
    def _to_page(entities: Sequence[Any]) -> Page[T]:
        return Page(items=entities)

    def _select(self) -> Select[tuple[T]]:
        return select(self.model_type)

    @staticmethod
    def _apply_criteria(stmt: S, criteria: Specification) -> S:
        return cast(S, criteria.apply(stmt))

    @staticmethod
    def _apply_pagination(stmt: S, pagination: Pagination) -> S:
        if isinstance(pagination, LimitOffset):
            stmt = stmt.limit(pagination.limit).offset(pagination.offset)
        else:
            raise NotSupportedPaginationError
        return stmt

    def _apply_sorting(self, stmt: S, sorting: Sorting) -> S:
        for entry in sorting.render(self.model_type):
            attr = getattr(self.model_type, entry.field)
            stmt = stmt.order_by(attr.asc() if entry.order == "asc" else attr.desc())
        return stmt

    def _apply_params(
        self,
        stmt: S,
        criteria: Specification | None = None,
        pagination: Pagination = LimitOffset(),
        sorting: Sorting | None = None,
    ) -> S:
        if criteria is not None:
            stmt = self._apply_criteria(stmt, criteria)
        stmt = self._apply_pagination(stmt, pagination)
        if sorting is not None:
            stmt = self._apply_sorting(stmt, sorting)
        return stmt

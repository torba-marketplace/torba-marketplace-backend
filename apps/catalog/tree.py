"""Дерево категорій в памʼяті.

Категорій — десятки, тому вигідніше витягнути їх одним запитом і рахувати
піддерева/хлібні крихти локально, ніж робити рекурсивні запити на кожен рівень.
"""

from __future__ import annotations

from dataclasses import dataclass

from apps.catalog.models import Category


@dataclass(frozen=True, slots=True)
class CategoryNode:
    id: int
    name: str
    slug: str
    parent_id: int | None


class CategoryTree:
    __slots__ = ('_by_id', '_by_slug', '_children', '_roots')

    def __init__(self, nodes: list[CategoryNode]) -> None:
        self._by_id: dict[int, CategoryNode] = {node.id: node for node in nodes}
        self._by_slug: dict[str, CategoryNode] = {node.slug: node for node in nodes}
        self._children: dict[int | None, list[CategoryNode]] = {}
        for node in nodes:
            self._children.setdefault(node.parent_id, []).append(node)
        self._roots: list[CategoryNode] = self._children.get(None, [])

    @classmethod
    def load(cls) -> CategoryTree:
        rows = Category.objects.order_by('position', 'name').values_list(
            'id', 'name', 'slug', 'parent_id'
        )
        return cls([CategoryNode(*row) for row in rows])

    def by_slug(self, slug: str) -> CategoryNode | None:
        return self._by_slug.get(slug)

    def children_of(self, node: CategoryNode | None) -> list[CategoryNode]:
        return self._children.get(node.id if node else None, [])

    @property
    def roots(self) -> list[CategoryNode]:
        return self._roots

    def subtree_ids(self, node: CategoryNode) -> set[int]:
        """Id самої категорії та всіх нащадків."""
        collected = {node.id}
        stack = [node.id]
        while stack:
            for child in self._children.get(stack.pop(), ()):
                if child.id not in collected:
                    collected.add(child.id)
                    stack.append(child.id)
        return collected

    def ancestors(self, node: CategoryNode) -> list[CategoryNode]:
        """Від кореня до самої категорії включно."""
        chain: list[CategoryNode] = []
        current: CategoryNode | None = node
        seen: set[int] = set()
        while current is not None and current.id not in seen:
            seen.add(current.id)
            chain.append(current)
            current = (
                self._by_id.get(current.parent_id)
                if current.parent_id is not None
                else None
            )
        chain.reverse()
        return chain

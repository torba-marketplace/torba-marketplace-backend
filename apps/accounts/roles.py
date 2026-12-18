"""User roles. They are derived from data, never stored on the user.

Everyone is a buyer. A user becomes a seller when they own a shop
(added together with the Shop model).
"""

from __future__ import annotations

from typing import Any

BUYER = 'buyer'
SELLER = 'seller'


def get_user_roles(user: Any) -> list[str]:
    return [BUYER]

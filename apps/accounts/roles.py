"""User roles. They are derived from data, never stored on the user.

Everyone is a buyer. A user is also a seller when they own a shop,
whatever its status (blocked sellers still reach their cabinet, but
can't publish: that is checked separately against the shop status).
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ObjectDoesNotExist

BUYER = 'buyer'
SELLER = 'seller'


def get_user_roles(user: Any) -> list[str]:
    roles = [BUYER]
    try:
        user.shop  # reverse one-to-one from sellers.Shop
    except (ObjectDoesNotExist, AttributeError):
        pass
    else:
        roles.append(SELLER)
    return roles

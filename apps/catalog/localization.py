"""Building bilingual strings in the frontend's ``LocalizedText`` shape.

The frontend compares availability against the exact Ukrainian string
(`src/components/home/ProductCard.tsx`: ``availability.uk === 'В наявності'``;
`src/lib/cart-draft.ts`: ``availability.uk !== 'Недоступно'``), so the literals
below must match character for character. The trailing spaces in
``deliveryPromise.prefix`` and ``delivery.free`` are significant too: the
frontend concatenates them into a single string.
"""

from __future__ import annotations

from datetime import date

from apps.catalog.contracts import LocalizedText

UA_MONTHS_GENITIVE = (
    'січня',
    'лютого',
    'березня',
    'квітня',
    'травня',
    'червня',
    'липня',
    'серпня',
    'вересня',
    'жовтня',
    'листопада',
    'грудня',
)

EN_MONTHS_SHORT = (
    'Jan',
    'Feb',
    'Mar',
    'Apr',
    'May',
    'Jun',
    'Jul',
    'Aug',
    'Sep',
    'Oct',
    'Nov',
    'Dec',
)

EN_MONTHS_FULL = (
    'January',
    'February',
    'March',
    'April',
    'May',
    'June',
    'July',
    'August',
    'September',
    'October',
    'November',
    'December',
)

IN_STOCK: LocalizedText = {'uk': 'В наявності', 'en': 'In stock'}
UNAVAILABLE: LocalizedText = {'uk': 'Недоступно', 'en': 'Unavailable'}
FREE_DELIVERY: LocalizedText = {'uk': 'Безкоштовно ', 'en': 'Free '}


def text(uk: str, en: str) -> LocalizedText:
    return {'uk': uk, 'en': en}


def field(instance: object, name: str) -> LocalizedText:
    """``field(product, 'title')`` -> ``{'uk': title_uk, 'en': title_en}``."""
    return {
        'uk': getattr(instance, f'{name}_uk'),
        'en': getattr(instance, f'{name}_en'),
    }


def optional_field(instance: object, name: str) -> LocalizedText | None:
    value = field(instance, name)
    return value if value['uk'] or value['en'] else None


def day_uk(value: date) -> str:
    return f'{value.day} {UA_MONTHS_GENITIVE[value.month - 1]}'


def day_en_short(value: date) -> str:
    return f'{EN_MONTHS_SHORT[value.month - 1]} {value.day}'


def day_en_full(value: date) -> str:
    return f'{EN_MONTHS_FULL[value.month - 1]} {value.day}'


def availability_text(availability: str, available_from: date | None) -> LocalizedText:
    if availability == 'unavailable':
        return UNAVAILABLE
    if availability == 'delivery_date' and available_from is not None:
        return text(
            f'Доставка {day_uk(available_from)}',
            f'Delivery {day_en_short(available_from)}',
        )
    return IN_STOCK


def pickup_text(location: object | None) -> LocalizedText | None:
    """``'Київ, Київська область'`` — city plus region."""
    if location is None:
        return None
    return text(
        f'{location.city_uk}, {location.region_uk}',
        f'{location.city_en}, {location.region_en}',
    )


def delivery_promise(eta: date | None, location: object | None) -> dict | None:
    if eta is None or location is None:
        return None
    return {
        'prefix': text('Доставка ', 'Delivery '),
        'emphasis': text(day_uk(eta), day_en_full(eta)),
        'suffix': text(f' у м. {location.city_uk}', f' in {location.city_en}'),
    }


def delivery_block(free_from: int | None) -> dict | None:
    if free_from is None:
        return None
    return {
        'free': FREE_DELIVERY,
        'details': text(
            f'від {free_from} грн · У відділення  Нової пошти',
            f'from {free_from} UAH · To a Nova Poshta branch',
        ),
    }


def seller_meta(seller: object) -> LocalizedText | None:
    location = seller.location
    since = seller.joined_year
    if location is None and since is None:
        return None
    parts_uk: list[str] = []
    parts_en: list[str] = []
    if location is not None:
        parts_uk.append(f'{location.city_uk}, {location.region_uk}')
        parts_en.append(f'{location.city_en}, {location.region_en}')
    if since is not None:
        parts_uk.append(f'На Торбі з {since} року')
        parts_en.append(f'On Torba since {since}')
    return text(' · '.join(parts_uk), ' · '.join(parts_en))


def seller_sold(seller: object) -> LocalizedText | None:
    if seller.sold_count is None:
        return None
    return text(f'{seller.sold_count} продано', f'{seller.sold_count} sold')


def seller_dispatch(seller: object) -> LocalizedText | None:
    days = seller.dispatch_days
    if days is None:
        return None
    return text(
        f'Відправка протягом {days} робочих днів',
        f'Ships within {days} business days',
    )

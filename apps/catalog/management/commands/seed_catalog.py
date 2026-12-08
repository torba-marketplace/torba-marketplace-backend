"""Демо-дані каталогу: ``python manage.py seed_catalog [--reset]``.

Генерація детермінована (``Random(SEED)``), тому повторний запуск дає
ті самі товари — фронт може спиратися на конкретні слаги.
"""

from __future__ import annotations

from decimal import Decimal
from random import Random
from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.catalog.models import Category, Location, Product, Seller

SEED = 20260112

LOCATION_ROWS: tuple[tuple[str, str], ...] = (
    ('kyiv', 'Київ'),
    ('lviv', 'Львів'),
    ('odesa', 'Одеса'),
    ('kharkiv', 'Харків'),
)

CATEGORY_ROWS: tuple[tuple[str, str, str | None, int], ...] = (
    ('mebli', 'Меблі', None, 10),
    ('dyvany', 'Дивани', 'mebli', 10),
    ('kutovi-dyvany', 'Кутові дивани', 'dyvany', 10),
    ('stoly', 'Столи', 'mebli', 20),
    ('shafy', 'Шафи', 'mebli', 30),
    ('tekhnika', 'Техніка', None, 20),
    ('noutbuky', 'Ноутбуки', 'tekhnika', 10),
    ('smartfony', 'Смартфони', 'tekhnika', 20),
    ('dekor', 'Декор', None, 30),
    ('svitylnyky', 'Світильники', 'dekor', 10),
    ('kartyny', 'Картини', 'dekor', 20),
)

SELLER_ROWS: tuple[tuple[str, str, str, str, bool], ...] = (
    ('torba-home', 'Torba Home', 'kyiv', '4.8', True),
    ('lviv-craft', 'Lviv Craft', 'lviv', '4.6', True),
    ('tech-point', 'Tech Point', 'kyiv', '4.4', False),
    ('odesa-decor', 'Odesa Decor', 'odesa', '4.2', False),
    ('kharkiv-meble', 'Kharkiv Meble', 'kharkiv', '4.9', True),
)

PRODUCT_ROWS: dict[str, tuple[tuple[str, str], ...]] = {
    'dyvany': (
        ('Диван Oslo', 'dyvan-oslo'),
        ('Диван Bergen', 'dyvan-bergen'),
        ('Диван Lisbon', 'dyvan-lisbon'),
        ('Диван Praga', 'dyvan-praga'),
    ),
    'kutovi-dyvany': (
        ('Кутовий диван Madrid', 'kutovyi-dyvan-madrid'),
        ('Кутовий диван Verona', 'kutovyi-dyvan-verona'),
        ('Кутовий диван Rimini', 'kutovyi-dyvan-rimini'),
    ),
    'stoly': (
        ('Стіл обідній Nord', 'stil-obidnii-nord'),
        ('Стіл журнальний Loft', 'stil-zhurnalnyi-loft'),
        ('Стіл письмовий Study', 'stil-pysmovyi-study'),
        ('Стіл розкладний Family', 'stil-rozkladnyi-family'),
    ),
    'shafy': (
        ('Шафа-купе Arena', 'shafa-kupe-arena'),
        ('Шафа Vintage', 'shafa-vintage'),
        ('Комод Milano', 'komod-milano'),
    ),
    'noutbuky': (
        ('Ноутбук Aspira 14', 'noutbuk-aspira-14'),
        ('Ноутбук Vector Pro 16', 'noutbuk-vector-pro-16'),
        ('Ноутбук Lumen Air', 'noutbuk-lumen-air'),
        ('Ноутбук Forge Gaming', 'noutbuk-forge-gaming'),
    ),
    'smartfony': (
        ('Смартфон Nova 12', 'smartfon-nova-12'),
        ('Смартфон Pulse X', 'smartfon-pulse-x'),
        ('Смартфон Orbit Lite', 'smartfon-orbit-lite'),
        ('Смартфон Zenith Ultra', 'smartfon-zenith-ultra'),
    ),
    'svitylnyky': (
        ('Люстра Aurora', 'liustra-aurora'),
        ('Торшер Nordic', 'torsher-nordic'),
        ('Бра Minimal', 'bra-minimal'),
    ),
    'kartyny': (
        ('Картина «Карпати»', 'kartyna-karpaty'),
        ('Картина «Місто»', 'kartyna-misto'),
        ('Постер «Хвиля»', 'poster-khvylia'),
    ),
}

PRICE_RANGES: dict[str, tuple[int, int]] = {
    'dyvany': (8_500, 32_000),
    'kutovi-dyvany': (18_000, 54_000),
    'stoly': (3_200, 19_000),
    'shafy': (6_400, 28_000),
    'noutbuky': (21_000, 89_000),
    'smartfony': (7_900, 64_000),
    'svitylnyky': (1_100, 9_800),
    'kartyny': (690, 7_400),
}

VARIANTS: tuple[tuple[str, str], ...] = (
    ('', ''),
    ('Comfort', 'comfort'),
    ('Premium', 'premium'),
    ('Compact', 'compact'),
    ('Max', 'max'),
)


class Command(BaseCommand):
    help = 'Наповнює каталог демо-категоріями, продавцями та товарами.'

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            '--reset',
            action='store_true',
            help='Видалити наявні дані каталогу перед заповненням.',
        )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        if options['reset']:
            Product.objects.all().delete()
            Seller.objects.all().delete()
            Category.objects.all().delete()
            Location.objects.all().delete()

        locations = self._seed_locations()
        categories = self._seed_categories()
        sellers = self._seed_sellers(locations)
        created = self._seed_products(categories, sellers)

        self.stdout.write(
            self.style.SUCCESS(
                f'Каталог заповнено: {len(categories)} категорій, '
                f'{len(sellers)} продавців, {created} товарів.'
            )
        )

    def _seed_locations(self) -> dict[str, Location]:
        result: dict[str, Location] = {}
        for slug, name in LOCATION_ROWS:
            result[slug], _ = Location.objects.update_or_create(
                slug=slug, defaults={'name': name}
            )
        return result

    def _seed_categories(self) -> dict[str, Category]:
        result: dict[str, Category] = {}
        for slug, name, parent_slug, position in CATEGORY_ROWS:
            result[slug], _ = Category.objects.update_or_create(
                slug=slug,
                defaults={
                    'name': name,
                    'parent': result[parent_slug] if parent_slug else None,
                    'position': position,
                },
            )
        return result

    def _seed_sellers(self, locations: dict[str, Location]) -> dict[str, Seller]:
        result: dict[str, Seller] = {}
        for slug, name, location_slug, rating, is_verified in SELLER_ROWS:
            result[slug], _ = Seller.objects.update_or_create(
                slug=slug,
                defaults={
                    'name': name,
                    'location': locations[location_slug],
                    'rating': Decimal(rating),
                    'is_verified': is_verified,
                },
            )
        return result

    def _seed_products(
        self, categories: dict[str, Category], sellers: dict[str, Seller]
    ) -> int:
        rng = Random(SEED)
        seller_list = list(sellers.values())
        created = 0

        for category_slug, rows in PRODUCT_ROWS.items():
            category = categories[category_slug]
            low, high = PRICE_RANGES[category_slug]

            for title, base_slug in rows:
                for variant_label, variant_slug in VARIANTS:
                    full_title = f'{title} {variant_label}'.strip()
                    slug = f'{base_slug}-{variant_slug}' if variant_slug else base_slug
                    price = Decimal(rng.randrange(low, high, 50))
                    discounted = rng.random() < 0.35
                    Product.objects.update_or_create(
                        slug=slug,
                        defaults={
                            'title': full_title,
                            'category': category,
                            'seller': rng.choice(seller_list),
                            'price': price,
                            'old_price': (
                                price * Decimal('1.15') if discounted else None
                            ),
                            'image_url': (
                                f'https://cdn.torba.example/catalog/'
                                f'{category_slug}/{created}.jpg'
                            ),
                            'in_stock': rng.random() < 0.85,
                            'rating': Decimal(str(round(rng.uniform(3.5, 5.0), 1))),
                            'reviews_count': rng.randrange(0, 240),
                            'sales_count': rng.randrange(0, 900),
                            'has_delivery': rng.random() < 0.8,
                            'has_pickup': rng.random() < 0.45,
                            'is_new': rng.random() < 0.25,
                            'is_trending': rng.random() < 0.2,
                            'is_torba_choice': rng.random() < 0.15,
                            'is_active': True,
                        },
                    )
                    created += 1

        return created

"""Seed the catalog with the frontend mock data: ``python manage.py seed_catalog [--reset]``.

Sources (`torba-marketplace-frontend/src`): `config/locations.ts`,
`config/categories.ts`, `data/catalog-filters.ts`, `data/catalog-products.ts`,
`data/home.ts`, `data/product-page.ts`. Numbers and strings are carried over
verbatim and the catalog generator (`createCatalogProducts`) is reproduced step
by step, so once the frontend switches from mocks to the API the pages stay the
same.

The seed is deterministic: no ``random`` and no ``now()``. Without ``--reset``
the command upserts, so a repeated run does not create duplicates.

The frontend categories do not cover some of the names used on the home page
(Toys, Textiles, Outdoor), so such products are mapped to the closest existing
leaf of the tree — inventing root categories that are absent from
`config/categories.ts` is not allowed: they would immediately show up in
``GET /api/categories``.
"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.catalog.models import (
    Availability,
    Badge,
    Banner,
    BannerVariant,
    Category,
    Location,
    Product,
    ProductImage,
    ProductSpec,
    Seller,
    TextTone,
)

UTC = timezone.utc

DEFAULT_LOCATION_ID = 'kyiv'

POPULAR_LOCATION_IDS = (
    'kryvyi-rih',
    'mykolaiv',
    'boyarka',
    'zhytomyr',
    'ivano-frankivsk',
)

LOCATIONS: tuple[tuple[str, str, str, str, str], ...] = (
    ('kyiv', 'Київ', 'Kyiv', 'Київська область', 'Kyiv region'),
    ('kharkiv', 'Харків', 'Kharkiv', 'Харківська область', 'Kharkiv region'),
    ('odesa', 'Одеса', 'Odesa', 'Одеська область', 'Odesa region'),
    ('dnipro', 'Дніпро', 'Dnipro', 'Дніпропетровська область', 'Dnipropetrovsk region'),
    ('donetsk', 'Донецьк', 'Donetsk', 'Донецька область', 'Donetsk region'),
    ('zaporizhzhia', 'Запоріжжя', 'Zaporizhzhia', 'Запорізька область', 'Zaporizhzhia region'),
    ('lviv', 'Львів', 'Lviv', 'Львівська область', 'Lviv region'),
    ('kryvyi-rih', 'Кривий Ріг', 'Kryvyi Rih', 'Дніпропетровська область', 'Dnipropetrovsk region'),
    ('mykolaiv', 'Миколаїв', 'Mykolaiv', 'Миколаївська область', 'Mykolaiv region'),
    ('mariupol', 'Маріуполь', 'Mariupol', 'Донецька область', 'Donetsk region'),
    ('luhansk', 'Луганськ', 'Luhansk', 'Луганська область', 'Luhansk region'),
    ('vinnytsia', 'Вінниця', 'Vinnytsia', 'Вінницька область', 'Vinnytsia region'),
    ('simferopol', 'Сімферополь', 'Simferopol', 'АР Крим', 'Autonomous Republic of Crimea'),
    ('sevastopol', 'Севастополь', 'Sevastopol', 'м. Севастополь', 'Sevastopol'),
    ('kherson', 'Херсон', 'Kherson', 'Херсонська область', 'Kherson region'),
    ('poltava', 'Полтава', 'Poltava', 'Полтавська область', 'Poltava region'),
    ('chernihiv', 'Чернігів', 'Chernihiv', 'Чернігівська область', 'Chernihiv region'),
    ('cherkasy', 'Черкаси', 'Cherkasy', 'Черкаська область', 'Cherkasy region'),
    ('sumy', 'Суми', 'Sumy', 'Сумська область', 'Sumy region'),
    ('khmelnytskyi', 'Хмельницький', 'Khmelnytskyi', 'Хмельницька область', 'Khmelnytskyi region'),
    ('chernivtsi', 'Чернівці', 'Chernivtsi', 'Чернівецька область', 'Chernivtsi region'),
    ('zhytomyr', 'Житомир', 'Zhytomyr', 'Житомирська область', 'Zhytomyr region'),
    ('rivne', 'Рівне', 'Rivne', 'Рівненська область', 'Rivne region'),
    (
        'ivano-frankivsk',
        'Івано-Франківськ',
        'Ivano-Frankivsk',
        'Івано-Франківська область',
        'Ivano-Frankivsk region',
    ),
    ('kamianske', 'Камʼянське', 'Kamianske', 'Дніпропетровська область', 'Dnipropetrovsk region'),
    ('kropyvnytskyi', 'Кропивницький', 'Kropyvnytskyi', 'Кіровоградська область', 'Kirovohrad region'),
    ('kremenchuk', 'Кременчук', 'Kremenchuk', 'Полтавська область', 'Poltava region'),
    ('ternopil', 'Тернопіль', 'Ternopil', 'Тернопільська область', 'Ternopil region'),
    ('lutsk', 'Луцьк', 'Lutsk', 'Волинська область', 'Volyn region'),
    ('bila-tserkva', 'Біла Церква', 'Bila Tserkva', 'Київська область', 'Kyiv region'),
    ('kramatorsk', 'Краматорськ', 'Kramatorsk', 'Донецька область', 'Donetsk region'),
    ('melitopol', 'Мелітополь', 'Melitopol', 'Запорізька область', 'Zaporizhzhia region'),
    ('nikopol', 'Нікополь', 'Nikopol', 'Дніпропетровська область', 'Dnipropetrovsk region'),
    ('uzhhorod', 'Ужгород', 'Uzhhorod', 'Закарпатська область', 'Zakarpattia region'),
    ('brovary', 'Бровари', 'Brovary', 'Київська область', 'Kyiv region'),
    ('pavlohrad', 'Павлоград', 'Pavlohrad', 'Дніпропетровська область', 'Dnipropetrovsk region'),
    ('sievierodonetsk', 'Сєвєродонецьк', 'Sievierodonetsk', 'Луганська область', 'Luhansk region'),
    ('boyarka', 'Боярка', 'Boyarka', 'Київська область', 'Kyiv region'),
    ('irpin', 'Ірпінь', 'Irpin', 'Київська область', 'Kyiv region'),
    ('bucha', 'Буча', 'Bucha', 'Київська область', 'Kyiv region'),
    ('boryspil', 'Бориспіль', 'Boryspil', 'Київська область', 'Kyiv region'),
    ('mukachevo', 'Мукачево', 'Mukachevo', 'Закарпатська область', 'Zakarpattia region'),
    ('drohobych', 'Дрогобич', 'Drohobych', 'Львівська область', 'Lviv region'),
    ('kolomyia', 'Коломия', 'Kolomyia', 'Івано-Франківська область', 'Ivano-Frankivsk region'),
    ('uman', 'Умань', 'Uman', 'Черкаська область', 'Cherkasy region'),
    ('berdiansk', 'Бердянськ', 'Berdiansk', 'Запорізька область', 'Zaporizhzhia region'),
    ('sloviansk', 'Словʼянськ', 'Sloviansk', 'Донецька область', 'Donetsk region'),
    ('konotop', 'Конотоп', 'Konotop', 'Сумська область', 'Sumy region'),
    (
        'kamianets-podilskyi',
        'Камʼянець-Подільський',
        'Kamianets-Podilskyi',
        'Хмельницька область',
        'Khmelnytskyi region',
    ),
)

CATEGORIES: tuple[tuple[str, str, str, tuple[tuple[str, str, str], ...]], ...] = (
    (
        'furniture',
        'Меблі',
        'Furniture',
        (
            ('chairs', 'Стільці та сидіння', 'Chairs & seating'),
            ('sofas', 'Дивани та крісла', 'Sofas & armchairs'),
            ('beds', 'Ліжка та спальні', 'Beds & bedrooms'),
            ('storage', 'Зберігання та полиці', 'Storage & shelves'),
            ('tables', 'Столи', 'Tables'),
        ),
    ),
    (
        'clothing',
        'Одяг',
        'Clothing',
        (
            ('tshirts', 'Футболки', 'T-shirts'),
            ('shirts', 'Сорочки', 'Shirts'),
            ('trousers', 'Штани', 'Trousers'),
            ('outerwear', 'Верхній одяг', 'Outerwear'),
            ('shoes', 'Взуття', 'Shoes'),
        ),
    ),
    (
        'electronics',
        'Електроніка',
        'Electronics',
        (
            ('scooters', 'Електросамокати', 'Electric scooters'),
            ('kitchen', 'Кухонні пристрої', 'Kitchen appliances'),
            ('laptops', 'Ноутбуки', 'Laptops'),
            ('chargers', 'Зарядні пристрої', 'Chargers'),
            ('smartwatches', 'Смарт-годинники', 'Smartwatches'),
        ),
    ),
    (
        'lighting',
        'Освітлення',
        'Lighting',
        (
            ('lamps', 'Лампи', 'Lamps'),
            ('fixtures', 'Світильники', 'Light fixtures'),
            ('led', 'LED', 'LED'),
            ('chandeliers', 'Люстри', 'Chandeliers'),
            ('nightlights', 'Нічники', 'Night lights'),
        ),
    ),
    (
        'power',
        'Зарядні пристрої',
        'Power & charging',
        (
            ('stations', 'Зарядні станції', 'Charging stations'),
            ('generators', 'Генератори', 'Generators'),
            ('powerbanks', 'Павербанки', 'Power banks'),
            ('solar', 'Сонячні панелі', 'Solar panels'),
            ('inverters', 'Інвертори', 'Inverters'),
        ),
    ),
    (
        'garden',
        'Сад і город',
        'Garden',
        (
            ('equipment', 'Садова техніка', 'Garden equipment'),
            ('irrigation', 'Системи поливу', 'Irrigation systems'),
            ('plants', 'Рослини', 'Plants'),
            ('pools', 'Басейни', 'Pools'),
            ('tools', 'Інструменти', 'Tools'),
        ),
    ),
)

FEATURED_CATEGORIES: tuple[tuple[str, str], ...] = (
    ('furniture', '/icons/Home/furniture.svg'),
    ('lighting', '/icons/Home/lighting.svg'),
    ('garden', '/icons/Home/garden.svg'),
    ('electronics', '/icons/Home/electronics.svg'),
    ('clothing', '/icons/Home/clothing.svg'),
    ('power', '/icons/Home/power.svg'),
)

CHARGE34_AVATAR = '/image/product/seller.png'

SELLERS: tuple[dict[str, object], ...] = (
    {
        'id': 'charge34',
        'name': 'CHARGE34',
        'avatar_url': CHARGE34_AVATAR,
        'verified': True,
        'location_id': 'kyiv',
        'joined_year': 2022,
        'sold_count': 255,
        'dispatch_days': 3,
    },
    {'id': 'superstore', 'name': 'superstore'},
    {'id': 'megamarty', 'name': 'MegaMarty'},
    {'id': 'non-di', 'name': 'Non Di'},
    {'id': 'toolpro', 'name': 'ToolPro'},
    {'id': 'nethub', 'name': 'NetHub'},
    {'id': 'lightbox', 'name': 'LightBox'},
    {'id': 'kids-co', 'name': 'Kids&Co'},
    {'id': 'homesoft', 'name': 'HomeSoft'},
    {'id': 'campua', 'name': 'CampUA'},
    {'id': 'gameseat', 'name': 'GameSeat'},
)

FILTER_SEEDS: dict[str, dict[str, object]] = {
    'furniture': {
        'total': 10,
        'price': (80, 8750),
        'counts': {'chairs': 2, 'sofas': 2, 'beds': 2, 'storage': 2, 'tables': 2},
        'sellers': (('charge34', 3), ('superstore', 3), ('megamarty', 3), ('non-di', 1)),
        'location': 'irpin',
        'delivery': 3,
        'pickup': 3,
    },
    'clothing': {
        'total': 20,
        'price': (250, 6900),
        'counts': {'tshirts': 4, 'shirts': 3, 'trousers': 5, 'outerwear': 2, 'shoes': 6},
        'sellers': (('charge34', 6), ('superstore', 8), ('megamarty', 4), ('non-di', 2)),
        'location': 'lviv',
        'delivery': 12,
        'pickup': 5,
    },
    'electronics': {
        'total': 20,
        'price': (499, 56000),
        'counts': {'scooters': 3, 'kitchen': 4, 'laptops': 6, 'chargers': 5, 'smartwatches': 2},
        'sellers': (('charge34', 7), ('superstore', 5), ('megamarty', 6), ('non-di', 2)),
        'location': 'kyiv',
        'delivery': 14,
        'pickup': 4,
    },
    'lighting': {
        'total': 15,
        'price': (180, 14800),
        'counts': {'lamps': 5, 'fixtures': 3, 'led': 4, 'chandeliers': 2, 'nightlights': 1},
        'sellers': (('charge34', 4), ('superstore', 5), ('megamarty', 4), ('non-di', 2)),
        'location': 'odesa',
        'delivery': 9,
        'pickup': 3,
    },
    'power': {
        'total': 16,
        'price': (390, 89900),
        'counts': {'stations': 4, 'generators': 2, 'powerbanks': 6, 'solar': 3, 'inverters': 1},
        'sellers': (('charge34', 8), ('superstore', 3), ('megamarty', 4), ('non-di', 1)),
        'location': 'dnipro',
        'delivery': 11,
        'pickup': 2,
    },
    'garden': {
        'total': 18,
        'price': (120, 24000),
        'counts': {'equipment': 3, 'irrigation': 2, 'plants': 8, 'pools': 1, 'tools': 4},
        'sellers': (('charge34', 4), ('superstore', 7), ('megamarty', 5), ('non-di', 2)),
        'location': 'vinnytsia',
        'delivery': 10,
        'pickup': 6,
    },
}

CATALOG_IMAGES: tuple[str, ...] = (
    '/image/home/product-1.png',
    '/image/home/product-2.png',
    '/image/home/product-3.png',
    '/image/home/product-4.png',
    '/image/home/product-5.png',
    '/image/home/product-6.png',
    '/image/home/product-7.png',
    '/image/home/product-8.png',
)

BADGE_CYCLE: tuple[str, ...] = ('', Badge.NEW, Badge.TREND, Badge.RECOMMENDED)

CATALOG_EPOCH = datetime(2026, 10, 28, tzinfo=UTC)
DELIVERY_DATE = date(2027, 1, 20)
FEATURED_DELIVERY_ETA = date(2027, 1, 27)
FREE_DELIVERY_FROM = 599
OLD_PRICE_RATE = 1.35

FEATURED_PRODUCT_ID = 'kreslo-laguna'

DESCRIPTION: dict[str, str] = {
    'description_title_uk': 'Скандинавський спокій',
    'description_title_en': 'Scandinavian calm',
    'description_lead_uk': (
        'Жовте крісло у скандинавському стилі — яскравий акцент для затишного '
        'інтер’єру. Лаконічний дизайн легко поєднується зі світлими відтінками '
        'та природними фактурами.'
    ),
    'description_lead_en': (
        'A yellow Scandinavian armchair — a bright accent for a calm interior. '
        'The simple shape sits easily with light tones and natural textures.'
    ),
    'description_rest_uk': (
        'Додайте оселі тепла й кольору: це крісло пасуватиме до вітальні, спальні '
        'або куточка для читання. Сонячний жовтий відтінок підкреслить спокійну '
        'скандинавську естетику. Компактні розміри (Ш 76 × Д 73 × В 81 см) '
        'дозволять легко розмістити його в невеликому просторі, а натуральна '
        'тканина із суміші вовни та масив дуба нададуть інтер’єру відчуття тепла '
        'та органічної гармонії. Завдяки такому поєднанню крісло стане затишним '
        'акцентом у сучасному будинку, де важлива як естетика, так і зручність.'
    ),
    'description_rest_en': (
        'Add warmth and color: this chair belongs in a living room, a bedroom, or '
        'a reading corner. The sunny yellow supports a quiet Scandinavian look. '
        'Compact dimensions (W 76 × D 73 × H 81 cm) fit a small room, while the '
        'wool-blend fabric and solid oak bring warmth and a natural balance. The '
        'chair becomes a calm accent in a home that cares about both looks and '
        'comfort.'
    ),
}

EMPTY_DESCRIPTION: dict[str, str] = {key: '' for key in DESCRIPTION}

FEATURED_IMAGES: tuple[str, ...] = (
    '/image/product/gallery-1.png',
    '/image/product/gallery-2.png',
    '/image/product/gallery-3.png',
    '/image/product/gallery-4.png',
    '/image/product/gallery-5.png',
)

HOME_PRODUCTS: tuple[tuple, ...] = (
    (
        'p1',
        'Зарядна станція ZENJURY',
        32000,
        56500,
        '/image/home/product-1.png',
        'kyiv',
        datetime(2026, 10, 20, 10, tzinfo=UTC),
        'chargers',
        Availability.IN_STOCK,
        'charge34',
    ),
    (
        'p2',
        'XTool MetalFab Metal Cutter CNC-верстат для різання металу',
        44000,
        60000,
        '/image/home/product-2.png',
        'dnipro',
        datetime(2026, 10, 19, 10, tzinfo=UTC),
        'tools',
        Availability.DELIVERY_DATE,
        'toolpro',
    ),
    (
        'p3',
        'Безпровідний роутер-маршрутизатор Tenda AC10 2.4 / 5 ГГц '
        '(двохдіапазонний) (Чорний)etalFab Metal Cutter CNC-верстат для різання металу',
        2499,
        None,
        '/image/home/product-3.png',
        'lviv',
        datetime(2026, 10, 18, 10, tzinfo=UTC),
        'laptops',
        Availability.UNAVAILABLE,
        'nethub',
    ),
    (
        'p4',
        'Кришталева ялинка-лампа',
        890,
        1290,
        '/image/home/product-4.png',
        'odesa',
        datetime(2026, 10, 17, 10, tzinfo=UTC),
        'lamps',
        Availability.IN_STOCK,
        'lightbox',
    ),
    (
        'p5',
        'Плюшевий ведмідь у окулярах',
        650,
        None,
        '/image/home/product-5.png',
        'kharkiv',
        datetime(2026, 10, 16, 10, tzinfo=UTC),
        'storage',
        Availability.DELIVERY_DATE,
        'kids-co',
    ),
    (
        'p6',
        'Комплект постільної білизни',
        1590,
        2100,
        '/image/home/product-6.png',
        'kyiv',
        datetime(2026, 10, 15, 10, tzinfo=UTC),
        'beds',
        Availability.UNAVAILABLE,
        'homesoft',
    ),
    (
        'p7',
        'Намет туристичний 4-місний',
        4200,
        None,
        '/image/home/product-7.png',
        'zaporizhzhia',
        datetime(2026, 10, 14, 10, tzinfo=UTC),
        'equipment',
        Availability.IN_STOCK,
        'campua',
    ),
    (
        'p8',
        'Геймерське крісло RedLine',
        7990,
        9990,
        '/image/home/product-8.png',
        'kyiv',
        datetime(2026, 10, 12, 10, tzinfo=UTC),
        'chairs',
        Availability.DELIVERY_DATE,
        'gameseat',
    ),
)

RELATED_CARDS: tuple[tuple, ...] = (
    ('divan-artemis', 'Диван Артеміс', 32000, 68500, '/image/product/card-1.png', '', 'sofas', Availability.IN_STOCK, 'charge34'),
    ('krislo-viktoriia', 'Крісло Вікторія', 32000, 68500, '/image/product/card-2.png', '', 'sofas', Availability.IN_STOCK, 'non-di'),
    ('divan-olimp', 'Диван Олімп', 32000, 68500, '/image/product/card-3.png', '', 'sofas', Availability.IN_STOCK, 'charge34'),
    ('krislo-sirius', 'Крісло Сіріус', 32000, 68500, '/image/product/card-4.png', Badge.TREND, 'sofas', Availability.IN_STOCK, 'charge34'),
    ('divan-elehiia', 'Диван Елегія', 32000, 68500, '/image/product/card-5.png', '', 'sofas', Availability.IN_STOCK, 'charge34'),
    ('krislo-rio', 'Крісло Ріо', 32000, 68500, '/image/product/card-6.png', Badge.RECOMMENDED, 'sofas', Availability.IN_STOCK, 'non-di'),
    ('divan-kaskad', 'Диван Каскад', 32000, 68500, '/image/product/card-7.png', Badge.NEW, 'sofas', Availability.IN_STOCK, 'charge34'),
    ('krislo-mirazh', 'Крісло Міраж', 32000, 68500, '/image/product/card-8.png', Badge.RECOMMENDED, 'sofas', Availability.IN_STOCK, 'charge34'),
    (
        'namet-3',
        'Тримісний туристичний намет 200х110 см, Зелений / Намет на 3 персони',
        7000,
        None,
        '/image/product/card-9.png',
        Badge.NEW,
        'equipment',
        Availability.IN_STOCK,
        'charge34',
    ),
    (
        'krislo-bonro',
        'Крісло геймерське, офісне чорно-червоне Bonro B-0519',
        5999,
        8999,
        '/image/product/card-10.png',
        Badge.NEW,
        'chairs',
        Availability.DELIVERY_DATE,
        'charge34',
    ),
)

CARDS_EPOCH = datetime(2026, 10, 27, 10, tzinfo=UTC)

BANNERS: tuple[tuple, ...] = (
    (
        'winter',
        'Зима близько',
        'Winter is coming',
        'Замовляй різдвяні подарунки із безкоштовною доставкою',
        'Order Christmas gifts with free delivery',
        '/catalog',
        '/image/home/banner1.png',
        BannerVariant.WIDE,
        '',
    ),
    (
        'holiday',
        'Святковий розпродаж',
        'Holiday sale',
        'Подарунки, які хочеться розпаковувати',
        'Gifts worth unwrapping',
        '/catalog',
        '/image/home/banner2.png',
        BannerVariant.WIDE,
        '',
    ),
    (
        'black-friday',
        'Лови момент!',
        'Seize the moment!',
        'Знижки на техніку та гаджети до −50%',
        'Tech and gadgets up to −50% off',
        '/catalog',
        '/image/home/banner3.png',
        BannerVariant.WIDE,
        TextTone.LIGHT,
    ),
    (
        'sale',
        'Знижки до 50%',
        'Up to 50% off',
        'На зарядні станції',
        'On power stations',
        '/catalog?category=power',
        '/image/home/campaign-copy.png',
        BannerVariant.SIDE,
        '',
    ),
)


def spec(label_uk: str, label_en: str, value_uk: str, value_en: str | None = None) -> tuple[str, str, str, str]:
    """A spec as ``(label_uk, label_en, value_uk, value_en)``."""
    return (label_uk, label_en, value_uk, value_uk if value_en is None else value_en)


DIMENSIONS = ('Розміри', 'Dimensions')
MATERIALS = ('Матеріали', 'Materials')
COLOR = ('Колір', 'Color')
WEIGHT = ('Вага', 'Weight')
MANUFACTURER = ('Виробник', 'Manufacturer')
ORIGIN = ('Країна походження', 'Country of origin')
CAPACITY = ('Місткість', 'Capacity')
POWER = ('Потужність', 'Power')

SPECS_BY_ID: dict[str, tuple[tuple[str, str, str, str], ...]] = {
    FEATURED_PRODUCT_ID: (
        spec(*DIMENSIONS, 'Ш 76 × Д 73 × В 81 см', 'W 76 × D 73 × H 81 cm'),
        spec(*MATERIALS, 'Тканина із суміші вовни, масив дуба', 'Wool-blend fabric, solid oak'),
        spec(*COLOR, 'Жовтий', 'Yellow'),
        spec(*WEIGHT, '53 кг', '53 kg'),
        spec(*MANUFACTURER, 'CHARGE34'),
        spec(*ORIGIN, 'Китай', 'China'),
    ),
    'divan-artemis': (
        spec(*DIMENSIONS, 'Ш 220 × Д 95 × В 85 см', 'W 220 × D 95 × H 85 cm'),
        spec(*MATERIALS, 'Велюр, масив бука', 'Velvet, solid beech'),
        spec(*COLOR, 'Сірий', 'Grey'),
        spec(*WEIGHT, '48 кг', '48 kg'),
        spec(*MANUFACTURER, 'CHARGE34'),
        spec(*ORIGIN, 'Польща', 'Poland'),
    ),
    'krislo-viktoriia': (
        spec(*DIMENSIONS, 'Ш 68 × Д 70 × В 96 см', 'W 68 × D 70 × H 96 cm'),
        spec(*MATERIALS, 'Штучна шкіра, метал', 'Faux leather, metal'),
        spec(*COLOR, 'Бежевий', 'Beige'),
        spec(*WEIGHT, '18 кг', '18 kg'),
        spec(*MANUFACTURER, 'Non DI'),
        spec(*ORIGIN, 'Італія', 'Italy'),
    ),
    'divan-olimp': (
        spec(*DIMENSIONS, 'Ш 240 × Д 100 × В 82 см', 'W 240 × D 100 × H 82 cm'),
        spec(*MATERIALS, 'Рогожка, фанера', 'Bouclé, plywood'),
        spec(*COLOR, 'Зелений', 'Green'),
        spec(*WEIGHT, '62 кг', '62 kg'),
        spec(*MANUFACTURER, 'CHARGE34'),
        spec(*ORIGIN, 'Україна', 'Ukraine'),
    ),
    'krislo-sirius': (
        spec(*DIMENSIONS, 'Ш 80 × Д 78 × В 90 см', 'W 80 × D 78 × H 90 cm'),
        spec(*MATERIALS, 'Льон, масив дуба', 'Linen, solid oak'),
        spec(*COLOR, 'Синій', 'Blue'),
        spec(*WEIGHT, '21 кг', '21 kg'),
        spec(*MANUFACTURER, 'CHARGE34'),
        spec(*ORIGIN, 'Китай', 'China'),
    ),
    'divan-elehiia': (
        spec(*DIMENSIONS, 'Ш 210 × Д 92 × В 88 см', 'W 210 × D 92 × H 88 cm'),
        spec(*MATERIALS, 'Бавовна, масив ясена', 'Cotton, solid ash'),
        spec(*COLOR, 'Пісочний', 'Sand'),
        spec(*WEIGHT, '44 кг', '44 kg'),
        spec(*MANUFACTURER, 'CHARGE34'),
    ),
    'krislo-rio': (
        spec(*DIMENSIONS, 'Ш 72 × Д 74 × В 84 см', 'W 72 × D 74 × H 84 cm'),
        spec(*MATERIALS, 'Велюр, метал', 'Velvet, metal'),
        spec(*COLOR, 'Теракотовий', 'Terracotta'),
        spec(*MANUFACTURER, 'Non DI'),
        spec(*ORIGIN, 'Польща', 'Poland'),
    ),
    'divan-kaskad': (
        spec(*DIMENSIONS, 'Ш 260 × Д 105 × В 80 см', 'W 260 × D 105 × H 80 cm'),
        spec(*MATERIALS, 'Шеніл, ДСП', 'Chenille, particle board'),
        spec(*COLOR, 'Графіт', 'Graphite'),
        spec(*WEIGHT, '71 кг', '71 kg'),
        spec(*MANUFACTURER, 'CHARGE34'),
        spec(*ORIGIN, 'Китай', 'China'),
    ),
    'krislo-mirazh': (
        spec(*DIMENSIONS, 'Ш 75 × Д 80 × В 102 см', 'W 75 × D 80 × H 102 cm'),
        spec(*MATERIALS, 'Екошкіра, фанера', 'Eco-leather, plywood'),
        spec(*COLOR, 'Чорний', 'Black'),
        spec(*WEIGHT, '19 кг', '19 kg'),
        spec(*MANUFACTURER, 'CHARGE34'),
        spec(*ORIGIN, 'Китай', 'China'),
    ),
    'namet-3': (
        spec(*DIMENSIONS, '200 × 110 × 110 см', '200 × 110 × 110 cm'),
        spec(*CAPACITY, '3 особи', '3 people'),
        spec(*MATERIALS, 'Поліестер, фіберглас', 'Polyester, fiberglass'),
        spec(*COLOR, 'Зелений', 'Green'),
        spec(*WEIGHT, '3,2 кг', '3.2 kg'),
        spec(*MANUFACTURER, 'CHARGE34'),
    ),
    'krislo-bonro': (
        spec(*DIMENSIONS, 'Ш 68 × Д 70 × В 125 см', 'W 68 × D 70 × H 125 cm'),
        spec(*MATERIALS, 'Екошкіра, метал', 'Eco-leather, metal'),
        spec(*COLOR, 'Чорно-червоний', 'Black and red'),
        spec(*WEIGHT, '22 кг', '22 kg'),
        spec(*MANUFACTURER, 'CHARGE34'),
        spec(*ORIGIN, 'Китай', 'China'),
    ),
    'p1': (
        spec('Ємність', 'Capacity', '1024 Вт·год', '1024 Wh'),
        spec(*POWER, '1000 Вт', '1000 W'),
        spec(*WEIGHT, '12,5 кг', '12.5 kg'),
        spec(*COLOR, 'Чорний', 'Black'),
        spec(*MANUFACTURER, 'CHARGE34'),
        spec(*ORIGIN, 'Китай', 'China'),
    ),
    'p2': (
        spec(*DIMENSIONS, '800 × 600 × 400 мм', '800 × 600 × 400 mm'),
        spec(*MATERIALS, 'Сталь, алюміній', 'Steel, aluminium'),
        spec(*POWER, '1500 Вт', '1500 W'),
        spec(*WEIGHT, '85 кг', '85 kg'),
        spec(*MANUFACTURER, 'ToolPro'),
        spec(*ORIGIN, 'Китай', 'China'),
    ),
    'p3': (
        spec('Стандарт', 'Standard', 'Wi-Fi 5, AC1200'),
        spec('Діапазони', 'Bands', '2,4 / 5 ГГц', '2.4 / 5 GHz'),
        spec(*COLOR, 'Чорний', 'Black'),
        spec(*WEIGHT, '0,4 кг', '0.4 kg'),
        spec(*MANUFACTURER, 'NetHub'),
        spec(*ORIGIN, 'Китай', 'China'),
    ),
    'p4': (
        spec('Висота', 'Height', '28 см', '28 cm'),
        spec(*MATERIALS, 'Кришталь, метал', 'Crystal, metal'),
        spec(*COLOR, 'Прозорий', 'Clear'),
        spec('Живлення', 'Power', 'USB, 5 В', 'USB, 5 V'),
        spec(*MANUFACTURER, 'LightBox'),
    ),
    'p5': (
        spec('Висота', 'Height', '35 см', '35 cm'),
        spec(*MATERIALS, 'Плюш, холлофайбер', 'Plush, hollow fiber'),
        spec(*COLOR, 'Коричневий', 'Brown'),
        spec(*MANUFACTURER, 'Kids&Co'),
        spec(*ORIGIN, 'Китай', 'China'),
    ),
    'p6': (
        spec('Розмір', 'Size', '200 × 220 см', '200 × 220 cm'),
        spec(*MATERIALS, 'Бавовна сатин', 'Cotton sateen'),
        spec(*COLOR, 'Білий', 'White'),
        spec('Щільність', 'Density', '120 г/м²', '120 g/m²'),
        spec(*MANUFACTURER, 'HomeSoft'),
        spec(*ORIGIN, 'Туреччина', 'Turkey'),
    ),
    'p7': (
        spec(*DIMENSIONS, '240 × 210 × 130 см', '240 × 210 × 130 cm'),
        spec(*CAPACITY, '4 особи', '4 people'),
        spec(*MATERIALS, 'Поліестер 190T', 'Polyester 190T'),
        spec(*COLOR, 'Хакі', 'Khaki'),
        spec(*WEIGHT, '4,8 кг', '4.8 kg'),
        spec(*MANUFACTURER, 'CampUA'),
        spec(*ORIGIN, 'Україна', 'Ukraine'),
    ),
    'p8': (
        spec(*DIMENSIONS, 'Ш 67 × Д 68 × В 128 см', 'W 67 × D 68 × H 128 cm'),
        spec(*MATERIALS, 'Екошкіра, нейлон', 'Eco-leather, nylon'),
        spec(*COLOR, 'Чорний', 'Black'),
        spec(*WEIGHT, '20 кг', '20 kg'),
        spec(*MANUFACTURER, 'GameSeat'),
        spec(*ORIGIN, 'Китай', 'China'),
    ),
}

MOCK_COLORS: tuple[tuple[str, str], ...] = (
    ('Чорний', 'Black'),
    ('Білий', 'White'),
    ('Сірий', 'Grey'),
    ('Бежевий', 'Beige'),
    ('Зелений', 'Green'),
)

MOCK_COUNTRIES: tuple[tuple[str, str], ...] = (
    ('Китай', 'China'),
    ('Польща', 'Poland'),
    ('Туреччина', 'Turkey'),
    ('Україна', 'Ukraine'),
)

CLOTHING_SIZES: tuple[str, ...] = ('S', 'M', 'L', 'XL')


def js_round(value: float) -> int:
    """Equivalent of JS ``Math.round``: halves round up."""
    return math.floor(value + 0.5)


def spec_seed(product_id: str) -> int:
    """Sum of the identifier character codes — same as ``specSeed`` in `product-page.ts`."""
    return sum(ord(char) for char in product_id)


def generated_specs(product_id: str, seller_name: str, root_slug: str) -> tuple[tuple[str, str, str, str], ...]:
    """Replicates ``specsForProduct`` for products without hand-written specs."""
    seed = spec_seed(product_id)
    color = MOCK_COLORS[seed % len(MOCK_COLORS)]
    country = MOCK_COUNTRIES[seed % len(MOCK_COUNTRIES)]
    manufacturer = spec(*MANUFACTURER, seller_name)
    origin = spec(*ORIGIN, *country)
    color_spec = spec(*COLOR, *color)

    if root_slug == 'clothing':
        return (
            spec('Розмір', 'Size', CLOTHING_SIZES[seed % len(CLOTHING_SIZES)]),
            spec(*MATERIALS, 'Бавовна', 'Cotton'),
            color_spec,
            manufacturer,
            origin,
        )

    if root_slug == 'electronics':
        watts = 200 + (seed % 8) * 100
        return (
            spec(*POWER, f'{watts} Вт', f'{watts} W'),
            color_spec,
            spec(*WEIGHT, f'{1 + seed % 6} кг', f'{1 + seed % 6} kg'),
            manufacturer,
            origin,
        )

    if root_slug == 'lighting':
        watts = 6 + (seed % 5) * 2
        return (
            spec(*POWER, f'{watts} Вт', f'{watts} W'),
            spec(*MATERIALS, 'Метал, скло', 'Metal, glass'),
            color_spec,
            manufacturer,
        )

    if root_slug == 'power':
        capacity = 256 + (seed % 4) * 256
        watts = 300 + (seed % 5) * 200
        return (
            spec('Ємність', 'Capacity', f'{capacity} Вт·год', f'{capacity} Wh'),
            spec(*POWER, f'{watts} Вт', f'{watts} W'),
            spec(*WEIGHT, f'{4 + seed % 8} кг', f'{4 + seed % 8} kg'),
            manufacturer,
            origin,
        )

    if root_slug == 'garden':
        width, depth, height = 40 + seed % 20, 30 + seed % 15, 20 + seed % 25
        return (
            spec(
                *DIMENSIONS,
                f'Ш {width} × Д {depth} × В {height} см',
                f'W {width} × D {depth} × H {height} cm',
            ),
            spec(*MATERIALS, 'Сталь, пластик', 'Steel, plastic'),
            spec(*WEIGHT, f'{2 + seed % 12} кг', f'{2 + seed % 12} kg'),
            manufacturer,
            origin,
        )

    width, depth, height = 60 + seed % 40, 50 + seed % 30, 40 + seed % 50
    return (
        spec(
            *DIMENSIONS,
            f'Ш {width} × Д {depth} × В {height} см',
            f'W {width} × D {depth} × H {height} cm',
        ),
        spec(*MATERIALS, 'Тканина, дерево', 'Fabric, wood'),
        color_spec,
        spec(*WEIGHT, f'{8 + seed % 25} кг', f'{8 + seed % 25} kg'),
        manufacturer,
        origin,
    )


def specs_for(product_id: str, seller_name: str, root_slug: str) -> tuple[tuple[str, str, str, str], ...]:
    designed = SPECS_BY_ID.get(product_id)
    return designed if designed is not None else generated_specs(product_id, seller_name, root_slug)


SELLER_NAMES: dict[str, str] = {str(row['id']): str(row['name']) for row in SELLERS}

LEAF_ROOT: dict[str, str] = {
    child_slug: root_slug
    for root_slug, _name_uk, _name_en, children in CATEGORIES
    for child_slug, _child_uk, _child_en in children
}


def catalog_rows() -> list[dict]:
    """Reproduces ``createCatalogProducts()`` from `data/catalog-products.ts`."""
    rows: list[dict] = []

    for category_slug, _name_uk, _name_en, children in CATEGORIES:
        seed = FILTER_SEEDS[category_slug]
        total = int(seed['total'])
        price_min, price_max = seed['price']
        span = price_max - price_min
        queue = [seller_id for seller_id, count in seed['sellers'] for _ in range(count)]
        delivery_count = int(seed['delivery'])
        pickup_count = int(seed['pickup'])
        counts = seed['counts']
        index = 0

        for child_slug, child_uk, _child_en in children:
            for item_index in range(counts[child_slug]):
                seller_id = queue[index] if index < len(queue) else seed['sellers'][0][0]
                price = price_min if total <= 1 else price_min + js_round(span * index / (total - 1))
                has_delivery = index < delivery_count
                has_pickup = index >= total - pickup_count

                if index % 4 == 3:
                    availability = Availability.UNAVAILABLE
                elif index % 3 == 0:
                    availability = Availability.DELIVERY_DATE
                else:
                    availability = Availability.IN_STOCK

                product_id = f'{category_slug}-{child_slug}-{item_index + 1}'
                title = f'{child_uk} {item_index + 1}'

                rows.append(
                    {
                        'id': product_id,
                        'fields': {
                            'title_uk': title,
                            'title_en': title,
                            'brand': '',
                            'variant_uk': '',
                            'variant_en': '',
                            'category_id': child_slug,
                            'seller_id': seller_id,
                            'location_id': seed['location'],
                            'price': price,
                            'old_price': js_round(price * OLD_PRICE_RATE) if index % 2 == 0 else None,
                            'badge': BADGE_CYCLE[index % len(BADGE_CYCLE)],
                            'availability': availability,
                            'available_from': DELIVERY_DATE if availability == Availability.DELIVERY_DATE else None,
                            'has_delivery': has_delivery,
                            'has_pickup': has_pickup,
                            'free_delivery_from': FREE_DELIVERY_FROM if has_delivery else None,
                            'delivery_eta': None,
                            'in_catalog': True,
                            'home_position': None,
                            'created_at': CATALOG_EPOCH - timedelta(days=index),
                            **DESCRIPTION,
                        },
                        'images': (CATALOG_IMAGES[index % len(CATALOG_IMAGES)],),
                        'specs': specs_for(product_id, SELLER_NAMES[seller_id], category_slug),
                    }
                )
                index += 1

    return rows


def featured_row() -> dict:
    """The `kreslo-laguna` flagship from the product page."""
    return {
        'id': FEATURED_PRODUCT_ID,
        'fields': {
            'title_uk': 'Крісло Лагуна',
            'title_en': 'Laguna armchair',
            'brand': 'CHARGE34',
            'variant_uk': 'AAL 82 · Суміш вовни / деревяні ніжки',
            'variant_en': 'AAL 82 · Wool blend / wooden legs',
            'category_id': 'sofas',
            'seller_id': 'charge34',
            'location_id': 'kyiv',
            'price': 32000,
            'old_price': 68500,
            'badge': Badge.NEW,
            'availability': Availability.IN_STOCK,
            'available_from': None,
            'has_delivery': True,
            'has_pickup': True,
            'free_delivery_from': FREE_DELIVERY_FROM,
            'delivery_eta': FEATURED_DELIVERY_ETA,
            'in_catalog': False,
            'home_position': None,
            'created_at': CATALOG_EPOCH,
            **DESCRIPTION,
        },
        'images': FEATURED_IMAGES,
        'specs': SPECS_BY_ID[FEATURED_PRODUCT_ID],
    }


def card_rows() -> list[dict]:
    """Designer cards of the "similar" and "recently viewed" blocks."""
    rows: list[dict] = []

    for offset, row in enumerate(RELATED_CARDS):
        product_id, title, price, old_price, image, badge, child_slug, availability, seller_id = row
        rows.append(
            {
                'id': product_id,
                'fields': {
                    'title_uk': title,
                    'title_en': title,
                    'brand': '',
                    'variant_uk': '',
                    'variant_en': '',
                    'category_id': child_slug,
                    'seller_id': seller_id,
                    'location_id': None,
                    'price': price,
                    'old_price': old_price,
                    'badge': badge,
                    'availability': availability,
                    'available_from': DELIVERY_DATE if availability == Availability.DELIVERY_DATE else None,
                    'has_delivery': False,
                    'has_pickup': False,
                    'free_delivery_from': None,
                    'delivery_eta': None,
                    'in_catalog': False,
                    'home_position': None,
                    'created_at': CARDS_EPOCH - timedelta(days=offset),
                    **EMPTY_DESCRIPTION,
                },
                'images': (image,),
                'specs': specs_for(product_id, SELLER_NAMES[seller_id], LEAF_ROOT[child_slug]),
            }
        )

    return rows


def home_rows() -> list[dict]:
    """Eight products of the trending block from `data/home.ts`."""
    rows: list[dict] = []

    for order, row in enumerate(HOME_PRODUCTS, start=1):
        (
            product_id,
            title,
            price,
            old_price,
            image,
            location_id,
            created_at,
            child_slug,
            availability,
            seller_id,
        ) = row
        rows.append(
            {
                'id': product_id,
                'fields': {
                    'title_uk': title,
                    'title_en': title,
                    'brand': '',
                    'variant_uk': '',
                    'variant_en': '',
                    'category_id': child_slug,
                    'seller_id': seller_id,
                    'location_id': location_id,
                    'price': price,
                    'old_price': old_price,
                    'badge': Badge.NEW,
                    'availability': availability,
                    'available_from': DELIVERY_DATE if availability == Availability.DELIVERY_DATE else None,
                    'has_delivery': True,
                    'has_pickup': True,
                    'free_delivery_from': FREE_DELIVERY_FROM,
                    'delivery_eta': None,
                    'in_catalog': False,
                    'home_position': order,
                    'created_at': created_at,
                    **DESCRIPTION,
                },
                'images': (image,),
                'specs': specs_for(product_id, SELLER_NAMES[seller_id], LEAF_ROOT[child_slug]),
            }
        )

    return rows


def product_rows() -> list[dict]:
    """All seed products; ``position`` is the generation order number."""
    rows = [*catalog_rows(), featured_row(), *card_rows(), *home_rows()]
    for position, row in enumerate(rows):
        row['fields']['position'] = position
    return rows


def reset_catalog() -> None:
    ProductImage.objects.all().delete()
    ProductSpec.objects.all().delete()
    Product.objects.all().delete()
    Banner.objects.all().delete()
    Category.objects.all().delete()
    Seller.objects.all().delete()
    Location.objects.all().delete()


def seed_locations() -> int:
    popular = {
        location_id: order
        for order, location_id in enumerate(POPULAR_LOCATION_IDS, start=1)
    }

    for position, (location_id, city_uk, city_en, region_uk, region_en) in enumerate(LOCATIONS):
        Location.objects.update_or_create(
            id=location_id,
            defaults={
                'city_uk': city_uk,
                'city_en': city_en,
                'region_uk': region_uk,
                'region_en': region_en,
                'popular_position': popular.get(location_id),
                'is_default': location_id == DEFAULT_LOCATION_ID,
                'position': position,
            },
        )

    return len(LOCATIONS)


def seed_categories() -> int:
    featured = {slug: (order, icon) for order, (slug, icon) in enumerate(FEATURED_CATEGORIES, start=1)}
    total = 0

    for position, (slug, name_uk, name_en, children) in enumerate(CATEGORIES):
        featured_order, icon_url = featured.get(slug, (None, ''))
        Category.objects.update_or_create(
            slug=slug,
            defaults={
                'name_uk': name_uk,
                'name_en': name_en,
                'parent_id': None,
                'position': position,
                'icon_url': icon_url,
                'featured_position': featured_order,
            },
        )
        total += 1

        for child_position, (child_slug, child_uk, child_en) in enumerate(children):
            Category.objects.update_or_create(
                slug=child_slug,
                defaults={
                    'name_uk': child_uk,
                    'name_en': child_en,
                    'parent_id': slug,
                    'position': child_position,
                    'icon_url': '',
                    'featured_position': None,
                },
            )
            total += 1

    return total


def seed_sellers() -> int:
    for position, row in enumerate(SELLERS):
        defaults = {
            'name': row['name'],
            'avatar_url': row.get('avatar_url', ''),
            'verified': row.get('verified', False),
            'location_id': row.get('location_id'),
            'joined_year': row.get('joined_year'),
            'sold_count': row.get('sold_count'),
            'dispatch_days': row.get('dispatch_days'),
            'position': position,
        }
        Seller.objects.update_or_create(id=row['id'], defaults=defaults)

    return len(SELLERS)


def seed_banners() -> int:
    for position, row in enumerate(BANNERS):
        banner_id, title_uk, title_en, subtitle_uk, subtitle_en, href, image_url, variant, tone = row
        Banner.objects.update_or_create(
            id=banner_id,
            defaults={
                'title_uk': title_uk,
                'title_en': title_en,
                'subtitle_uk': subtitle_uk,
                'subtitle_en': subtitle_en,
                'href': href,
                'image_url': image_url,
                'variant': variant,
                'text_tone': tone,
                'position': position,
                'is_active': True,
            },
        )

    return len(BANNERS)


def seed_products() -> int:
    rows = product_rows()

    for row in rows:
        Product.objects.update_or_create(id=row['id'], defaults=row['fields'])

    product_ids = [row['id'] for row in rows]
    ProductImage.objects.filter(product_id__in=product_ids).delete()
    ProductSpec.objects.filter(product_id__in=product_ids).delete()

    ProductImage.objects.bulk_create(
        [
            ProductImage(product_id=row['id'], url=url, position=position)
            for row in rows
            for position, url in enumerate(row['images'])
        ]
    )
    ProductSpec.objects.bulk_create(
        [
            ProductSpec(
                product_id=row['id'],
                label_uk=label_uk,
                label_en=label_en,
                value_uk=value_uk,
                value_en=value_en,
                position=position,
            )
            for row in rows
            for position, (label_uk, label_en, value_uk, value_en) in enumerate(row['specs'])
        ]
    )

    return len(rows)


class Command(BaseCommand):
    help = 'Seeds the catalog with the frontend mock data.'

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            '--reset',
            action='store_true',
            help='Delete catalog data before seeding.',
        )

    @transaction.atomic
    def handle(self, *args, **options) -> None:
        if options['reset']:
            reset_catalog()

        locations = seed_locations()
        categories = seed_categories()
        sellers = seed_sellers()
        banners = seed_banners()
        products = seed_products()

        self.stdout.write(
            self.style.SUCCESS(
                f'Locations: {locations}, categories: {categories}, sellers: {sellers}, '
                f'banners: {banners}, products: {products}.'
            )
        )

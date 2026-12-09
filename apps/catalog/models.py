"""Моделі каталогу.

Форма даних продиктована фронтендом (`torba-marketplace-frontend`):
`src/types/home.ts`, `src/types/catalog.ts`, `src/types/catalog-filters.ts`,
`src/config/categories.ts`, `src/config/locations.ts`, `src/data/product-page.ts`.

Двомовні поля зберігаються парами ``*_uk`` / ``*_en`` і серіалізуються у
``LocalizedText`` (``{"uk": ..., "en": ...}``).

Гроші — цілі гривні (``Money.amount: number`` на фронті, `formatMoney` усе
одно робить ``Math.round``), тож копійки у контракті не існують.

Ідентифікатори — слаги-рядки, бо фронт будує з них маршрути
(``/product/<id>``) і ключі localStorage.
"""

from __future__ import annotations

from django.core.validators import MinValueValidator
from django.db import models


class Availability(models.TextChoices):
    IN_STOCK = 'in_stock', 'В наявності'
    DELIVERY_DATE = 'delivery_date', 'Доставка до дати'
    UNAVAILABLE = 'unavailable', 'Недоступно'


class Badge(models.TextChoices):
    NEW = 'new', 'Новинка'
    TREND = 'trend', 'Тренди'
    RECOMMENDED = 'recommended', 'Торба рекомендує'


class BannerVariant(models.TextChoices):
    WIDE = 'wide', 'Широкий (карусель)'
    SIDE = 'side', 'Бічний (промо)'


class TextTone(models.TextChoices):
    DARK = 'dark', 'Темний текст'
    LIGHT = 'light', 'Світлий текст'


class Location(models.Model):
    """Місто для перемикача міст і прив'язки товару/продавця."""

    id = models.SlugField('ідентифікатор', max_length=80, primary_key=True)
    city_uk = models.CharField('місто (укр)', max_length=120)
    city_en = models.CharField('місто (англ)', max_length=120)
    region_uk = models.CharField('область (укр)', max_length=160)
    region_en = models.CharField('область (англ)', max_length=160)
    popular_position = models.PositiveSmallIntegerField(
        'порядок серед популярних',
        null=True,
        blank=True,
        help_text='Заповнено — місто потрапляє у блок популярних у своєму порядку.',
    )
    is_default = models.BooleanField('за замовчуванням', default=False)
    position = models.PositiveSmallIntegerField('порядок', default=0)

    class Meta:
        ordering = ('position', 'city_uk')
        verbose_name = 'локація'
        verbose_name_plural = 'локації'
        constraints = [
            models.UniqueConstraint(
                fields=('is_default',),
                condition=models.Q(is_default=True),
                name='catalog_single_default_location',
            )
        ]

    def __str__(self) -> str:
        return self.city_uk


class Category(models.Model):
    """Дворівневе дерево категорій: корінь -> підкатегорія."""

    slug = models.SlugField('слаг', max_length=120, primary_key=True)
    name_uk = models.CharField('назва (укр)', max_length=160)
    name_en = models.CharField('назва (англ)', max_length=160)
    parent = models.ForeignKey(
        'self',
        verbose_name='батьківська категорія',
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='children',
    )
    position = models.PositiveSmallIntegerField('порядок', default=0)
    icon_url = models.CharField('іконка', max_length=300, blank=True)
    featured_position = models.PositiveSmallIntegerField(
        'порядок серед популярних',
        null=True,
        blank=True,
        help_text='Заповнено — категорія потрапляє у popularCategories на головній.',
    )

    class Meta:
        ordering = ('position', 'name_uk')
        verbose_name = 'категорія'
        verbose_name_plural = 'категорії'
        indexes = [models.Index(fields=('parent', 'position'))]

    def __str__(self) -> str:
        return self.name_uk


class Seller(models.Model):
    """Продавець. Рядки «255 продано» / «Відправка протягом 3 днів» рендеряться
    з числових полів, щоб у базі не лежав відформатований текст."""

    id = models.SlugField('ідентифікатор', max_length=120, primary_key=True)
    name = models.CharField('назва', max_length=160)
    avatar_url = models.CharField('аватар', max_length=300, blank=True)
    verified = models.BooleanField('перевірений', default=False)
    location = models.ForeignKey(
        Location,
        verbose_name='локація',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='sellers',
    )
    joined_year = models.PositiveSmallIntegerField(
        'на Торбі з року', null=True, blank=True
    )
    sold_count = models.PositiveIntegerField('продано', null=True, blank=True)
    dispatch_days = models.PositiveSmallIntegerField(
        'днів на відправку', null=True, blank=True
    )
    position = models.PositiveSmallIntegerField(
        'порядок',
        default=0,
        help_text='Порядок у сайдбарі фільтрів; лічильники на нього не впливають.',
    )

    class Meta:
        ordering = ('position', 'id')
        verbose_name = 'продавець'
        verbose_name_plural = 'продавці'

    def __str__(self) -> str:
        return self.name


class Product(models.Model):
    """Товар. Один рядок обслуговує і картку (HomeProduct/CatalogProduct),
    і сторінку товару (ProductDetail)."""

    id = models.SlugField('ідентифікатор', max_length=160, primary_key=True)
    title_uk = models.CharField('назва (укр)', max_length=200)
    title_en = models.CharField('назва (англ)', max_length=200)
    brand = models.CharField(
        'бренд',
        max_length=160,
        blank=True,
        help_text='Порожньо — на сторінці товару показується назва продавця.',
    )
    variant_uk = models.CharField('варіант (укр)', max_length=200, blank=True)
    variant_en = models.CharField('варіант (англ)', max_length=200, blank=True)

    category = models.ForeignKey(
        Category,
        verbose_name='категорія',
        on_delete=models.PROTECT,
        related_name='products',
        help_text='Листок дерева: для товарів каталогу — підкатегорія.',
    )
    seller = models.ForeignKey(
        Seller,
        verbose_name='продавець',
        on_delete=models.PROTECT,
        related_name='products',
    )
    location = models.ForeignKey(
        Location,
        verbose_name='локація',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='products',
    )

    price = models.PositiveIntegerField('ціна, грн', validators=[MinValueValidator(0)])
    old_price = models.PositiveIntegerField('стара ціна, грн', null=True, blank=True)

    badge = models.CharField('бейдж', max_length=16, choices=Badge, blank=True)
    availability = models.CharField(
        'наявність',
        max_length=16,
        choices=Availability,
        default=Availability.IN_STOCK,
    )
    available_from = models.DateField(
        'дата доставки',
        null=True,
        blank=True,
        help_text='Використовується, коли наявність = «Доставка до дати».',
    )

    has_delivery = models.BooleanField('доставка', default=False)
    has_pickup = models.BooleanField('самовивіз', default=False)
    free_delivery_from = models.PositiveIntegerField(
        'безкоштовна доставка від, грн', null=True, blank=True
    )
    delivery_eta = models.DateField('очікувана доставка', null=True, blank=True)

    description_title_uk = models.CharField('опис: заголовок (укр)', max_length=200, blank=True)
    description_title_en = models.CharField('опис: заголовок (англ)', max_length=200, blank=True)
    description_lead_uk = models.TextField('опис: лід (укр)', blank=True)
    description_lead_en = models.TextField('опис: лід (англ)', blank=True)
    description_rest_uk = models.TextField('опис: продовження (укр)', blank=True)
    description_rest_en = models.TextField('опис: продовження (англ)', blank=True)

    in_catalog = models.BooleanField(
        'у каталозі',
        default=True,
        help_text='Бере участь у /api/catalog/products і фасетах.',
    )
    home_position = models.PositiveSmallIntegerField(
        'порядок на головній',
        null=True,
        blank=True,
        help_text='Заповнено — товар потрапляє у trending на головній.',
    )
    position = models.PositiveIntegerField(
        'порядок', default=0, help_text='Сортування «Рекомендовані».'
    )
    created_at = models.DateTimeField('створено')

    class Meta:
        ordering = ('position', 'id')
        verbose_name = 'товар'
        verbose_name_plural = 'товари'
        indexes = [
            models.Index(fields=('in_catalog', 'category')),
            models.Index(fields=('category', 'price')),
            models.Index(fields=('category', '-created_at')),
            models.Index(fields=('seller',)),
            models.Index(fields=('home_position',)),
        ]

    def __str__(self) -> str:
        return self.title_uk

    @property
    def in_stock(self) -> bool:
        return self.availability == Availability.IN_STOCK


class ProductImage(models.Model):
    """Галерея товару. Перше зображення — обкладинка картки."""

    product = models.ForeignKey(
        Product,
        verbose_name='товар',
        on_delete=models.CASCADE,
        related_name='images',
    )
    url = models.CharField('шлях', max_length=300)
    position = models.PositiveSmallIntegerField('порядок', default=0)

    class Meta:
        ordering = ('position', 'id')
        verbose_name = 'зображення'
        verbose_name_plural = 'зображення'
        constraints = [
            models.UniqueConstraint(
                fields=('product', 'position'), name='catalog_image_position_unique'
            )
        ]

    def __str__(self) -> str:
        return self.url


class ProductSpec(models.Model):
    """Характеристика товару.

    ``label_uk`` — семантичний ключ: фронт шукає «Колір» і «Матеріали»,
    щоб зібрати ``CartDraft.variant`` (`src/lib/cart-draft.ts`).
    """

    product = models.ForeignKey(
        Product,
        verbose_name='товар',
        on_delete=models.CASCADE,
        related_name='specs',
    )
    label_uk = models.CharField('назва (укр)', max_length=120)
    label_en = models.CharField('назва (англ)', max_length=120)
    value_uk = models.CharField('значення (укр)', max_length=300)
    value_en = models.CharField('значення (англ)', max_length=300)
    position = models.PositiveSmallIntegerField('порядок', default=0)

    class Meta:
        ordering = ('position', 'id')
        verbose_name = 'характеристика'
        verbose_name_plural = 'характеристики'
        constraints = [
            models.UniqueConstraint(
                fields=('product', 'position'), name='catalog_spec_position_unique'
            )
        ]

    def __str__(self) -> str:
        return f'{self.label_uk}: {self.value_uk}'


class Banner(models.Model):
    """Банер головної сторінки."""

    id = models.SlugField('ідентифікатор', max_length=120, primary_key=True)
    title_uk = models.CharField('заголовок (укр)', max_length=200)
    title_en = models.CharField('заголовок (англ)', max_length=200)
    subtitle_uk = models.CharField('підзаголовок (укр)', max_length=300, blank=True)
    subtitle_en = models.CharField('підзаголовок (англ)', max_length=300, blank=True)
    href = models.CharField('посилання', max_length=300)
    image_url = models.CharField('зображення', max_length=300)
    variant = models.CharField('вид', max_length=8, choices=BannerVariant)
    text_tone = models.CharField('тон тексту', max_length=8, choices=TextTone, blank=True)
    position = models.PositiveSmallIntegerField('порядок', default=0)
    is_active = models.BooleanField('активний', default=True)

    class Meta:
        ordering = ('position', 'id')
        verbose_name = 'банер'
        verbose_name_plural = 'банери'

    def __str__(self) -> str:
        return self.title_uk

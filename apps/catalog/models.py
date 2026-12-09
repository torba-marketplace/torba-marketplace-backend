"""Catalog models.

The data shape is dictated by the frontend (`torba-marketplace-frontend`):
`src/types/home.ts`, `src/types/catalog.ts`, `src/types/catalog-filters.ts`,
`src/config/categories.ts`, `src/config/locations.ts`, `src/data/product-page.ts`.

Bilingual fields are stored as ``*_uk`` / ``*_en`` pairs and serialized into
``LocalizedText`` (``{"uk": ..., "en": ...}``).

Money is whole hryvnias (``Money.amount: number`` on the frontend, and
`formatMoney` rounds anyway), so kopiykas do not exist in the contract.

Identifiers are slug strings, because the frontend builds routes
(``/product/<id>``) and localStorage keys out of them.
"""

from __future__ import annotations

from django.core.validators import MinValueValidator
from django.db import models


class Availability(models.TextChoices):
    IN_STOCK = 'in_stock', 'In stock'
    DELIVERY_DATE = 'delivery_date', 'Delivery by date'
    UNAVAILABLE = 'unavailable', 'Unavailable'


class Badge(models.TextChoices):
    NEW = 'new', 'New'
    TREND = 'trend', 'Trending'
    RECOMMENDED = 'recommended', 'Torba recommends'


class BannerVariant(models.TextChoices):
    WIDE = 'wide', 'Wide (carousel)'
    SIDE = 'side', 'Side (promo)'


class TextTone(models.TextChoices):
    DARK = 'dark', 'Dark text'
    LIGHT = 'light', 'Light text'


class Location(models.Model):
    """A city for the city switcher and for product/seller binding."""

    id = models.SlugField('identifier', max_length=80, primary_key=True)
    city_uk = models.CharField('city (uk)', max_length=120)
    city_en = models.CharField('city (en)', max_length=120)
    region_uk = models.CharField('region (uk)', max_length=160)
    region_en = models.CharField('region (en)', max_length=160)
    popular_position = models.PositiveSmallIntegerField(
        'position among popular',
        null=True,
        blank=True,
        help_text='When filled, the city appears in the popular block in this order.',
    )
    is_default = models.BooleanField('default', default=False)
    position = models.PositiveSmallIntegerField('position', default=0)

    class Meta:
        ordering = ('position', 'city_uk')
        verbose_name = 'location'
        verbose_name_plural = 'locations'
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
    """A two-level category tree: root -> subcategory."""

    slug = models.SlugField('slug', max_length=120, primary_key=True)
    name_uk = models.CharField('name (uk)', max_length=160)
    name_en = models.CharField('name (en)', max_length=160)
    parent = models.ForeignKey(
        'self',
        verbose_name='parent category',
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='children',
    )
    position = models.PositiveSmallIntegerField('position', default=0)
    icon_url = models.CharField('icon', max_length=300, blank=True)
    featured_position = models.PositiveSmallIntegerField(
        'position among popular',
        null=True,
        blank=True,
        help_text='When filled, the category appears in popularCategories on the home page.',
    )

    class Meta:
        ordering = ('position', 'name_uk')
        verbose_name = 'category'
        verbose_name_plural = 'categories'
        indexes = [models.Index(fields=('parent', 'position'))]

    def __str__(self) -> str:
        return self.name_uk


class Seller(models.Model):
    """A seller. Strings like "255 sold" / "Ships within 3 days" are rendered
    from numeric fields so that no preformatted text is stored in the database."""

    id = models.SlugField('identifier', max_length=120, primary_key=True)
    name = models.CharField('name', max_length=160)
    avatar_url = models.CharField('avatar', max_length=300, blank=True)
    verified = models.BooleanField('verified', default=False)
    location = models.ForeignKey(
        Location,
        verbose_name='location',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='sellers',
    )
    joined_year = models.PositiveSmallIntegerField(
        'on Torba since year', null=True, blank=True
    )
    sold_count = models.PositiveIntegerField('sold', null=True, blank=True)
    dispatch_days = models.PositiveSmallIntegerField(
        'dispatch days', null=True, blank=True
    )
    position = models.PositiveSmallIntegerField(
        'position',
        default=0,
        help_text='Order in the filters sidebar; counters do not affect it.',
    )

    class Meta:
        ordering = ('position', 'id')
        verbose_name = 'seller'
        verbose_name_plural = 'sellers'

    def __str__(self) -> str:
        return self.name


class Product(models.Model):
    """A product. A single row serves both the card (HomeProduct/CatalogProduct)
    and the product page (ProductDetail)."""

    id = models.SlugField('identifier', max_length=160, primary_key=True)
    title_uk = models.CharField('title (uk)', max_length=200)
    title_en = models.CharField('title (en)', max_length=200)
    brand = models.CharField(
        'brand',
        max_length=160,
        blank=True,
        help_text='When empty, the seller name is shown on the product page.',
    )
    variant_uk = models.CharField('variant (uk)', max_length=200, blank=True)
    variant_en = models.CharField('variant (en)', max_length=200, blank=True)

    category = models.ForeignKey(
        Category,
        verbose_name='category',
        on_delete=models.PROTECT,
        related_name='products',
        help_text='A leaf of the tree: for catalog products it is a subcategory.',
    )
    seller = models.ForeignKey(
        Seller,
        verbose_name='seller',
        on_delete=models.PROTECT,
        related_name='products',
    )
    location = models.ForeignKey(
        Location,
        verbose_name='location',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='products',
    )

    price = models.PositiveIntegerField('price, UAH', validators=[MinValueValidator(0)])
    old_price = models.PositiveIntegerField('old price, UAH', null=True, blank=True)

    badge = models.CharField('badge', max_length=16, choices=Badge, blank=True)
    availability = models.CharField(
        'availability',
        max_length=16,
        choices=Availability,
        default=Availability.IN_STOCK,
    )
    available_from = models.DateField(
        'delivery date',
        null=True,
        blank=True,
        help_text='Used when availability = "Delivery by date".',
    )

    has_delivery = models.BooleanField('delivery', default=False)
    has_pickup = models.BooleanField('pickup', default=False)
    free_delivery_from = models.PositiveIntegerField(
        'free delivery from, UAH', null=True, blank=True
    )
    delivery_eta = models.DateField('expected delivery', null=True, blank=True)

    description_title_uk = models.CharField('description: title (uk)', max_length=200, blank=True)
    description_title_en = models.CharField('description: title (en)', max_length=200, blank=True)
    description_lead_uk = models.TextField('description: lead (uk)', blank=True)
    description_lead_en = models.TextField('description: lead (en)', blank=True)
    description_rest_uk = models.TextField('description: rest (uk)', blank=True)
    description_rest_en = models.TextField('description: rest (en)', blank=True)

    in_catalog = models.BooleanField(
        'in catalog',
        default=True,
        help_text='Participates in /api/catalog/products and in facets.',
    )
    home_position = models.PositiveSmallIntegerField(
        'position on the home page',
        null=True,
        blank=True,
        help_text='When filled, the product appears in trending on the home page.',
    )
    position = models.PositiveIntegerField(
        'position', default=0, help_text='Sorting for "Recommended".'
    )
    created_at = models.DateTimeField('created at')

    class Meta:
        ordering = ('position', 'id')
        verbose_name = 'product'
        verbose_name_plural = 'products'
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
    """Product gallery. The first image is the card cover."""

    product = models.ForeignKey(
        Product,
        verbose_name='product',
        on_delete=models.CASCADE,
        related_name='images',
    )
    url = models.CharField('path', max_length=300)
    position = models.PositiveSmallIntegerField('position', default=0)

    class Meta:
        ordering = ('position', 'id')
        verbose_name = 'image'
        verbose_name_plural = 'images'
        constraints = [
            models.UniqueConstraint(
                fields=('product', 'position'), name='catalog_image_position_unique'
            )
        ]


class ProductSpec(models.Model):
    """A product specification.

    ``label_uk`` is a semantic key: the frontend looks up the Ukrainian labels
    for colour and materials to assemble ``CartDraft.variant``
    (`src/lib/cart-draft.ts`).
    """

    product = models.ForeignKey(
        Product,
        verbose_name='product',
        on_delete=models.CASCADE,
        related_name='specs',
    )
    label_uk = models.CharField('label (uk)', max_length=120)
    label_en = models.CharField('label (en)', max_length=120)
    value_uk = models.CharField('value (uk)', max_length=300)
    value_en = models.CharField('value (en)', max_length=300)
    position = models.PositiveSmallIntegerField('position', default=0)

    class Meta:
        ordering = ('position', 'id')
        verbose_name = 'specification'
        verbose_name_plural = 'specifications'
        constraints = [
            models.UniqueConstraint(
                fields=('product', 'position'), name='catalog_spec_position_unique'
            )
        ]

    def __str__(self) -> str:
        return f'{self.label_uk}: {self.value_uk}'


class Banner(models.Model):
    """A home page banner."""

    id = models.SlugField('identifier', max_length=120, primary_key=True)
    title_uk = models.CharField('title (uk)', max_length=200)
    title_en = models.CharField('title (en)', max_length=200)
    subtitle_uk = models.CharField('subtitle (uk)', max_length=300, blank=True)
    subtitle_en = models.CharField('subtitle (en)', max_length=300, blank=True)
    href = models.CharField('link', max_length=300)
    image_url = models.CharField('image', max_length=300)
    variant = models.CharField('variant', max_length=8, choices=BannerVariant)
    text_tone = models.CharField('text tone', max_length=8, choices=TextTone, blank=True)
    position = models.PositiveSmallIntegerField('position', default=0)
    is_active = models.BooleanField('active', default=True)

    class Meta:
        ordering = ('position', 'id')
        verbose_name = 'banner'
        verbose_name_plural = 'banners'

    def __str__(self) -> str:
        return self.title_uk

from __future__ import annotations

from django.core.validators import MinValueValidator
from django.db import models


class Location(models.Model):
    """Місто/регіон, з якого продавець відвантажує товар."""

    name = models.CharField('назва', max_length=120)
    slug = models.SlugField('слаг', max_length=140, unique=True)

    class Meta:
        ordering = ('name',)
        verbose_name = 'локація'
        verbose_name_plural = 'локації'

    def __str__(self) -> str:
        return self.name


class Category(models.Model):
    """Дерево категорій каталогу (Меблі > Дивани > Кутові дивани)."""

    name = models.CharField('назва', max_length=120)
    slug = models.SlugField('слаг', max_length=140, unique=True)
    parent = models.ForeignKey(
        'self',
        verbose_name='батьківська категорія',
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='children',
    )
    position = models.PositiveSmallIntegerField('порядок', default=0)

    class Meta:
        ordering = ('position', 'name')
        verbose_name = 'категорія'
        verbose_name_plural = 'категорії'
        indexes = [models.Index(fields=('parent', 'position'))]

    def __str__(self) -> str:
        return self.name


class Seller(models.Model):
    """Продавець на маркетплейсі."""

    name = models.CharField('назва', max_length=160)
    slug = models.SlugField('слаг', max_length=180, unique=True)
    location = models.ForeignKey(
        Location,
        verbose_name='локація',
        on_delete=models.PROTECT,
        related_name='sellers',
    )
    rating = models.DecimalField(
        'рейтинг',
        max_digits=2,
        decimal_places=1,
        default=0,
        validators=[MinValueValidator(0)],
    )
    is_verified = models.BooleanField('перевірений', default=False)

    class Meta:
        ordering = ('name',)
        verbose_name = 'продавець'
        verbose_name_plural = 'продавці'

    def __str__(self) -> str:
        return self.name


class Product(models.Model):
    """Товар каталогу."""

    title = models.CharField('назва', max_length=200)
    slug = models.SlugField('слаг', max_length=220, unique=True)
    category = models.ForeignKey(
        Category,
        verbose_name='категорія',
        on_delete=models.PROTECT,
        related_name='products',
    )
    seller = models.ForeignKey(
        Seller,
        verbose_name='продавець',
        on_delete=models.PROTECT,
        related_name='products',
    )

    price = models.DecimalField(
        'ціна',
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    old_price = models.DecimalField(
        'стара ціна',
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    currency = models.CharField('валюта', max_length=3, default='UAH')

    image_url = models.URLField('зображення', max_length=500, blank=True)
    in_stock = models.BooleanField('в наявності', default=True)

    rating = models.DecimalField(
        'рейтинг',
        max_digits=2,
        decimal_places=1,
        default=0,
        validators=[MinValueValidator(0)],
    )
    reviews_count = models.PositiveIntegerField('кількість відгуків', default=0)
    sales_count = models.PositiveIntegerField('кількість продажів', default=0)

    has_delivery = models.BooleanField('доставка доступна', default=True)
    has_pickup = models.BooleanField('самовивіз', default=False)

    is_new = models.BooleanField('бейдж «Новинка»', default=False)
    is_trending = models.BooleanField('бейдж «Тренди»', default=False)
    is_torba_choice = models.BooleanField('бейдж «Торба рекомендує»', default=False)

    is_active = models.BooleanField('опубліковано', default=True)
    created_at = models.DateTimeField('створено', auto_now_add=True)

    class Meta:
        ordering = ('-sales_count', '-id')
        verbose_name = 'товар'
        verbose_name_plural = 'товари'
        indexes = [
            models.Index(fields=('category', 'price')),
            models.Index(fields=('category', '-created_at')),
            models.Index(fields=('is_active', 'category')),
            models.Index(fields=('seller',)),
        ]

    def __str__(self) -> str:
        return self.title

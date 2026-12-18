"""Shop URL slugs: Ukrainian names transliterated by the official
Cabinet of Ministers table (resolution No. 55, 2010)."""

from __future__ import annotations

from django.utils.text import slugify

SLUG_MAX_LENGTH = 80

# Letters that read differently at the start of a word.
_WORD_START = {'є': 'ye', 'ї': 'yi', 'й': 'y', 'ю': 'yu', 'я': 'ya'}
_TABLE = {
    'а': 'a', 'б': 'b', 'в': 'v', 'г': 'h', 'ґ': 'g', 'д': 'd', 'е': 'e',
    'є': 'ie', 'ж': 'zh', 'з': 'z', 'и': 'y', 'і': 'i', 'ї': 'i', 'й': 'i',
    'к': 'k', 'л': 'l', 'м': 'm', 'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r',
    'с': 's', 'т': 't', 'у': 'u', 'ф': 'f', 'х': 'kh', 'ц': 'ts', 'ч': 'ch',
    'ш': 'sh', 'щ': 'shch', 'ь': '', 'ю': 'iu', 'я': 'ia', "'": '', '’': '',
    'ʼ': '',
    # Russian letters that show up in brand names
    'ё': 'io', 'ъ': '', 'ы': 'y', 'э': 'e',
}


def transliterate(text: str) -> str:
    result = []
    previous = ' '
    for char in text:
        lower = char.lower()
        if lower == 'г' and previous.lower() == 'з':
            out = 'gh'  # "зг" → "zgh", so it doesn't read as "ж"
        elif lower in _WORD_START and not previous.isalpha():
            out = _WORD_START[lower]
        else:
            out = _TABLE.get(lower, char)
        result.append(out)
        if lower not in ("'", '’', 'ʼ'):
            previous = char
    return ''.join(result)


def make_slug(name: str) -> str:
    slug = slugify(transliterate(name))[:SLUG_MAX_LENGTH].strip('-')
    return slug or 'shop'


def unique_slug(name: str, is_taken) -> str:
    """``is_taken(slug) -> bool``; adds -2, -3, ... until the slug is free."""
    base = make_slug(name)
    slug, n = base, 1
    while is_taken(slug):
        n += 1
        suffix = f'-{n}'
        slug = base[: SLUG_MAX_LENGTH - len(suffix)].rstrip('-') + suffix
    return slug

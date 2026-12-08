export type SortOption =
  | 'popular'
  | 'price_asc'
  | 'price_desc'
  | 'rating'
  | 'newest';

export type DeliveryOption = 'delivery' | 'pickup';

export type BadgeCode = 'new' | 'trending' | 'torba_choice';

export const SORT_OPTIONS: readonly SortOption[] = [
  'popular',
  'price_asc',
  'price_desc',
  'rating',
  'newest',
];

export const DELIVERY_OPTIONS: readonly DeliveryOption[] = [
  'delivery',
  'pickup',
];

export const DEFAULT_SORT: SortOption = 'popular';
export const DEFAULT_PAGE = 1;
export const DEFAULT_LIMIT = 20;
export const MAX_LIMIT = 60;

export interface SellerSummary {
  slug: string;
  name: string;
}

export interface ProductSummary {
  id: number;
  slug: string;
  title: string;
  price: string;
  oldPrice: string | null;
  currency: string;
  imageUrl: string;
  rating: number;
  reviewsCount: number;
  inStock: boolean;
  seller: SellerSummary;
  badges: BadgeCode[];
  categorySlug: string;
}

export interface Breadcrumb {
  name: string;
  slug: string | null;
  url: string;
}

export interface CategorySummary {
  id: number;
  slug: string;
  name: string;
}

export interface SubcategoryFacet {
  slug: string;
  name: string;
  count: number;
}

export interface SellerFacet {
  slug: string;
  name: string;
  count: number;
}

export interface DeliveryFacet {
  value: DeliveryOption;
  count: number;
}

export interface PriceFacet {
  min: string | null;
  max: string | null;
}

export interface Facets {
  subcategories: SubcategoryFacet[];
  price: PriceFacet;
  sellers: SellerFacet[];
  delivery: DeliveryFacet[];
}

export interface CatalogQuery {
  category: string | null;
  subcategory: string[];
  priceMin: string | null;
  priceMax: string | null;
  sellers: string[];
  location: string[];
  delivery: DeliveryOption[];
  sort: SortOption;
  page: number;
  limit: number;
}

export interface CatalogResponse {
  items: ProductSummary[];
  page: number;
  limit: number;
  total: number;
  totalPages: number;
  category: CategorySummary | null;
  breadcrumbs: Breadcrumb[];
  facets: Facets;
  appliedQuery: CatalogQuery;
}

export interface CatalogError {
  error: {
    code: 'invalid_query' | 'category_not_found';
    message: string;
    fields?: Record<string, string>;
  };
}

export function buildCatalogQueryString(query: Partial<CatalogQuery>): string {
  const params = new URLSearchParams();

  const put = (key: string, value: string | number | undefined | null) => {
    if (value !== undefined && value !== null && value !== '') {
      params.set(key, String(value));
    }
  };
  const putList = (key: string, values: readonly string[] | undefined) => {
    if (values && values.length > 0) params.set(key, values.join(','));
  };

  put('category', query.category);
  putList('subcategory', query.subcategory);
  put('priceMin', query.priceMin);
  put('priceMax', query.priceMax);
  putList('sellers', query.sellers);
  putList('location', query.location);
  putList('delivery', query.delivery);
  put('sort', query.sort);
  put('page', query.page);
  put('limit', query.limit);

  return params.toString();
}

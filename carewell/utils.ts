import type { CartResponse } from './cartApi';
import type { CatalogProduct, RegulatoryStatus } from './catalogApi';
import { DEFAULT_DEPARTMENT_VISUAL, departmentVisuals } from './constants';

export type CartState = Record<string, { product: CatalogProduct; quantity: number }>;

export function cartStateFromResponse(response: CartResponse): CartState {
  return Object.fromEntries(
    response.items.map(({ product, quantity }) => [product.id, { product, quantity }]),
  );
}

/** One place for the `error instanceof Error ? error.message : fallback` pattern. */
export function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback;
}

export function getDepartmentVisual(slug: string) {
  return departmentVisuals[slug] ?? DEFAULT_DEPARTMENT_VISUAL;
}

export function isRegulatoryStatus(value: string): value is RegulatoryStatus {
  return value === 'OTC' || value === 'Rx' || value === 'Unknown';
}

export function formatPrice(mrp: CatalogProduct['mrp']): string {
  return mrp === null ? 'Price unavailable' : `₹${mrp}`;
}

export function getProductComposition(
  product: Pick<CatalogProduct, 'composition' | 'drug_content'>,
): string {
  return product.composition ?? product.drug_content ?? 'Composition not supplied';
}

/** Single definition of "can this product be added?" (card and detail page used two different rules). */
export function getProductAvailability(product: Pick<CatalogProduct, 'available_stock' | 'mrp'>) {
  const outOfStock = product.available_stock !== null && product.available_stock <= 0;
  const priceUnavailable = product.mrp === null;
  return { outOfStock, priceUnavailable, canAdd: !outOfStock && !priceUnavailable };
}

import { API_BASE_URL } from './catalogApi';
import type { CatalogProduct } from './catalogApi';
import { ApiRequestError } from './authApi';

export type CartItem = {
  medicine_id: number;
  quantity: number;
  product: CatalogProduct;
};

export type CartResponse = {
  items: CartItem[];
};

export type AnonymousCartItem = {
  medicine_id: number;
  quantity: number;
};

async function request(
  path: string,
  token: string,
  body?: object,
): Promise<CartResponse> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: body ? 'POST' : 'GET',
    headers: {
      Authorization: `Bearer ${token}`,
      ...(body ? { 'Content-Type': 'application/json' } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    const responseBody = await response.text();
    let message = responseBody || `Cart request failed (${response.status}).`;
    if (responseBody) {
      try {
        const parsed: unknown = JSON.parse(responseBody);
        if (
          typeof parsed === 'object'
          && parsed !== null
          && 'detail' in parsed
          && typeof parsed.detail === 'string'
        ) {
          message = parsed.detail;
        }
      } catch {
        message = responseBody;
      }
    }
    throw new ApiRequestError(message, response.status);
  }
  return (await response.json()) as CartResponse;
}

export function getCart(token: string): Promise<CartResponse> {
  return request('/api/cart', token);
}

export function mergeCart(
  token: string,
  mergeId: string,
  items: AnonymousCartItem[],
): Promise<CartResponse> {
  return request('/api/cart/merge', token, { merge_id: mergeId, items });
}

export function changeCartItem(
  token: string,
  medicineId: number,
  change: -1 | 1,
): Promise<CartResponse> {
  return request(
    `/api/cart/items/${encodeURIComponent(String(medicineId))}/change`,
    token,
    { change },
  );
}

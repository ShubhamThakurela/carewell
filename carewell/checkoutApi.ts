import { API_BASE_URL } from './catalogApi';
import { ApiRequestError } from './authApi';

export type FulfillmentAddress = {
  id: string;
  label: string;
  recipient_name: string;
  contact_mobile: string;
  address_line1: string;
  address_line2: string | null;
  locality: string;
  city: string;
  state: string;
  pincode: string;
  created_at: string;
  updated_at: string;
};

export type AddressDraft = Omit<FulfillmentAddress, 'id' | 'created_at' | 'updated_at'>;

export type PickupSlot = {
  id: string;
  starts_at: string;
  ends_at: string;
  is_active: boolean;
};

export type FulfillmentSelection =
  | { fulfillment_type: 'DELIVERY'; address_id: string }
  | { fulfillment_type: 'PICKUP'; pickup_slot_id: string };

type RequestOptions = {
  method?: 'GET' | 'POST';
  body?: object;
  signal?: AbortSignal;
};

async function request<T>(
  path: string,
  token: string,
  options: RequestOptions = {},
): Promise<T> {
  const headers: Record<string, string> = {
    Authorization: `Bearer ${token}`,
  };
  if (options.body) headers['Content-Type'] = 'application/json';
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: options.method ?? 'GET',
    headers,
    body: options.body ? JSON.stringify(options.body) : undefined,
    signal: options.signal,
  });
  if (!response.ok) {
    const body = await response.text();
    let message = body || `Checkout request failed (${response.status}).`;
    if (body) {
      try {
        const parsed: unknown = JSON.parse(body);
        if (
          typeof parsed === 'object'
          && parsed !== null
          && 'detail' in parsed
          && typeof parsed.detail === 'string'
        ) {
          message = parsed.detail;
        }
      } catch {
        message = body;
      }
    }
    throw new ApiRequestError(message, response.status);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function getAddresses(
  token: string,
  signal?: AbortSignal,
): Promise<FulfillmentAddress[]> {
  return request('/api/addresses', token, { signal });
}

export function createAddress(
  token: string,
  address: AddressDraft,
): Promise<FulfillmentAddress> {
  return request('/api/addresses', token, { method: 'POST', body: address });
}

export function getPickupSlots(
  token: string,
  signal?: AbortSignal,
): Promise<PickupSlot[]> {
  return request('/api/pickup-slots', token, { signal });
}

export function checkServiceability(
  token: string,
  pincode: string,
  signal?: AbortSignal,
): Promise<{ pincode: string; serviceable: boolean }> {
  return request(`/api/serviceability/${encodeURIComponent(pincode)}`, token, { signal });
}

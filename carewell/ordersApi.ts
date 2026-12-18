import * as FileSystem from 'expo-file-system/legacy';
import * as Sharing from 'expo-sharing';
import { Platform } from 'react-native';
import { API_BASE_URL } from './catalogApi';
import { ApiRequestError } from './authApi';
import type { FulfillmentSelection } from './checkoutApi';

export type OrderStatus = 'PENDING_REVIEW' | 'REVIEWED' | 'REJECTED' | 'CANCELLED';
export type PaymentStatus =
  | 'CREATED'
  | 'PENDING'
  | 'PAID'
  | 'FAILED'
  | 'CANCELLED'
  | 'REFUNDED'
  | 'PARTIALLY_REFUNDED';

export type OrderItem = {
  order_item_id: string;
  medicine_id: number | null;
  product_name: string;
  generic_name: string | null;
  composition: string | null;
  pack_size: string | null;
  quantity: number;
  reference_unit_price: string | null;
  final_unit_price: string | null;
  estimated_line_total: string | null;
  currency_code: string;
  regulatory_status: 'OTC' | 'Rx' | 'Unknown';
  prescription_required: boolean | null;
  batch_number: string | null;
  mfg_date: string | null;
  expiry_date: string | null;
};

export type OrderStatusEvent = {
  status: OrderStatus;
  message: string;
  created_at: string;
};

export type CustomerOrder = {
  id: string;
  status: OrderStatus;
  estimated_subtotal: string | null;
  final_total: string | null;
  currency_code: string;
  prices_are_estimates: boolean;
  availability_confirmed: boolean;
  payment_ready: boolean;
  requires_pharmacist_review: boolean;
  fulfillment_type: 'DELIVERY' | 'PICKUP' | null;
  delivery_address: {
    label: string;
    recipient_name: string;
    contact_mobile: string;
    address_line1: string;
    address_line2: string | null;
    locality: string;
    city: string;
    state: string;
    pincode: string;
  } | null;
  pickup_slot_id: string | null;
  pickup_slot_start: string | null;
  pickup_slot_end: string | null;
  payment_status: PaymentStatus | null;
  refund_status: 'PENDING' | 'PROCESSED' | 'FAILED' | null;
  payment_checkout_url: string | null;
  created_at: string;
  updated_at: string;
  items: OrderItem[];
  status_history: OrderStatusEvent[];
};

export type PaymentLink = {
  id: string;
  order_id: string;
  provider: 'RAZORPAY';
  provider_payment_link_id: string;
  provider_payment_id: string | null;
  checkout_url: string;
  amount_paise: number;
  currency_code: string;
  status: PaymentStatus;
  created_at: string;
  updated_at: string;
};

export type PaymentDetails = {
  payment: PaymentLink | null;
  refunds: Array<{
    id: string;
    provider_refund_id: string | null;
    amount_paise: number;
    status: 'PENDING' | 'PROCESSED' | 'FAILED';
    reason: string | null;
    created_at: string;
    updated_at: string;
  }>;
};

async function request<T>(
  path: string,
  token: string,
  options: {
    method?: 'GET' | 'POST' | 'PUT';
    body?: object;
    signal?: AbortSignal;
  } = {},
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
    let message = body || `Order request failed (${response.status}).`;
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
  return (await response.json()) as T;
}

export function createOrder(
  token: string,
  fulfillment: FulfillmentSelection,
): Promise<CustomerOrder> {
  return request('/api/orders', token, {
    method: 'POST',
    body: fulfillment,
  });
}

export function getOrders(
  token: string,
  signal?: AbortSignal,
): Promise<CustomerOrder[]> {
  return request('/api/orders', token, { signal });
}

export function createPaymentLink(
  token: string,
  orderId: string,
): Promise<PaymentLink> {
  return request(`/api/orders/${encodeURIComponent(orderId)}/payments`, token, {
    method: 'POST',
  });
}

export function getPaymentDetails(
  token: string,
  orderId: string,
): Promise<PaymentDetails> {
  return request(`/api/orders/${encodeURIComponent(orderId)}/payments`, token);
}

function responseMessage(body: string, status: number): string {
  let message = body || `Invoice download failed (${status}).`;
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
  return message;
}

export async function downloadInvoice(
  token: string,
  orderId: string,
): Promise<void> {
  const url = `${API_BASE_URL}/api/orders/${encodeURIComponent(orderId)}/invoice.pdf`;
  const filename = `carewell-proforma-${orderId.slice(0, 8)}.pdf`;
  if (Platform.OS === 'web') {
    const response = await fetch(url, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!response.ok) {
      throw new ApiRequestError(
        responseMessage(await response.text(), response.status),
        response.status,
      );
    }
    const file = await response.blob();
    const objectUrl = URL.createObjectURL(file);
    const link = document.createElement('a');
    link.href = objectUrl;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    return;
  }

  if (!FileSystem.cacheDirectory) {
    throw new Error('The device does not provide a temporary file directory.');
  }
  const localUri = `${FileSystem.cacheDirectory}${filename}`;
  const result = await FileSystem.downloadAsync(url, localUri, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (result.status < 200 || result.status >= 300) {
    const body = await FileSystem.readAsStringAsync(result.uri);
    await FileSystem.deleteAsync(result.uri, { idempotent: true });
    throw new ApiRequestError(responseMessage(body, result.status), result.status);
  }
  try {
    if (!await Sharing.isAvailableAsync()) {
      throw new Error('PDF sharing is not available on this device.');
    }
    await Sharing.shareAsync(result.uri, {
      mimeType: 'application/pdf',
      dialogTitle: 'Download Carewell pro-forma PDF',
      UTI: 'com.adobe.pdf',
    });
  } finally {
    await FileSystem.deleteAsync(result.uri, { idempotent: true });
  }
}

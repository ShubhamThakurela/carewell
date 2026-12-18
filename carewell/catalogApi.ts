const API_BASE_URL = process.env.EXPO_PUBLIC_API_URL ?? 'http://127.0.0.1:8000';

export type RegulatoryStatus = 'OTC' | 'Rx' | 'Unknown';

export type CatalogDepartment = {
  id: string;
  slug: string;
  name: string;
  description: string;
  source_url: string;
  listed_medicine_count: number | null;
};

export type CatalogProduct = {
  id: string;
  medicine_id: number;
  name: string;
  generic_name: string | null;
  composition: string | null;
  department: CatalogDepartment;
  regulatory_status: RegulatoryStatus;
  dosage_form: string | null;
  pack_size: string | null;
  mrp: number | null;
  available_stock: number | null;
  medicine_url: string;
  source_price_text: string | null;
  currency_code: string;
  discount_percent: number | null;
  prescription_required: boolean | null;
  manufacturer: string | null;
  manufacturer_origin: string | null;
  drug_content: string | null;
  image_urls: string[];
};

export type CatalogProductDetail = CatalogProduct;

export type ProductFilters = {
  search?: string;
  department?: string;
  concern?: string;
  dosage_form?: string;
  regulatory_status?: RegulatoryStatus | '';
  limit?: number;
  offset?: number;
};

async function request<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, { signal });
  if (!response.ok) {
    const body = await response.text();
    throw new Error(
      body
        ? `Catalog request failed (${response.status}): ${body}`
        : `Catalog request failed (${response.status}).`,
    );
  }
  return (await response.json()) as T;
}

export function getDepartments(signal?: AbortSignal): Promise<CatalogDepartment[]> {
  return request('/api/departments', signal);
}

export function getProducts(filters: ProductFilters, signal?: AbortSignal): Promise<CatalogProduct[]> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined && value !== '') params.set(key, String(value));
  }
  if (!params.has('limit')) params.set('limit', '50');
  const query = params.toString();
  return request(`/api/products${query ? `?${query}` : ''}`, signal);
}

export function getProduct(productId: string, signal?: AbortSignal): Promise<CatalogProductDetail> {
  return request(`/api/products/${encodeURIComponent(productId)}`, signal);
}

export { API_BASE_URL };

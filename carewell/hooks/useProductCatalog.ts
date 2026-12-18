import { useEffect, useMemo, useRef, useState } from 'react';
import { getDepartments, getProduct, getProducts } from '../catalogApi';
import type {
  CatalogDepartment,
  CatalogProduct,
  CatalogProductDetail,
  ProductFilters,
  RegulatoryStatus,
} from '../catalogApi';
import { CATALOG_PAGE_SIZE, SEARCH_DEBOUNCE_MS } from '../constants';
import { errorMessage } from '../utils';

export function useDepartments() {
  const [departments, setDepartments] = useState<CatalogDepartment[]>([]);
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [retryCount, setRetryCount] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setIsLoading(true);
    setError('');
    getDepartments(controller.signal)
      .then(setDepartments)
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setError(errorMessage(err, 'Unexpected department request error.'));
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false);
      });
    return () => controller.abort();
  }, [retryCount]);

  return { departments, error, isLoading, retry: () => setRetryCount((n) => n + 1) };
}

/** Filters + first page + "load more" pagination for the product list. */
export function useProductCatalog() {
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedDepartment, setSelectedDepartment] = useState('');
  const [dosageForm, setDosageForm] = useState('');
  const [regulatoryStatus, setRegulatoryStatus] = useState<RegulatoryStatus | ''>('');

  const [products, setProducts] = useState<CatalogProduct[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');
  const [hasMore, setHasMore] = useState(true);
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  const [loadMoreError, setLoadMoreError] = useState('');
  const [retryCount, setRetryCount] = useState(0);
  const loadMoreController = useRef<AbortController | null>(null);

  const filters = useMemo<ProductFilters>(
    () => ({
      search: searchQuery.trim() || undefined,
      department: selectedDepartment || undefined,
      dosage_form: dosageForm || undefined,
      regulatory_status: regulatoryStatus || undefined,
    }),
    [searchQuery, selectedDepartment, dosageForm, regulatoryStatus],
  );

  useEffect(() => {
    const controller = new AbortController();
    loadMoreController.current?.abort();
    setIsLoading(true);
    setError('');
    setLoadMoreError('');
    setIsLoadingMore(false);
    setHasMore(true);
    setProducts([]);

    const timer = setTimeout(() => {
      getProducts({ ...filters, limit: CATALOG_PAGE_SIZE, offset: 0 }, controller.signal)
        .then((page) => {
          setProducts(page);
          setHasMore(page.length === CATALOG_PAGE_SIZE);
        })
        .catch((err: unknown) => {
          if (!controller.signal.aborted) setError(errorMessage(err, 'Unexpected catalog request error.'));
        })
        .finally(() => {
          if (!controller.signal.aborted) setIsLoading(false);
        });
    }, filters.search ? SEARCH_DEBOUNCE_MS : 0);

    return () => {
      clearTimeout(timer);
      controller.abort();
      loadMoreController.current?.abort();
    };
  }, [filters, retryCount]);

  function loadMore() {
    if (!hasMore || isLoadingMore) return;
    if (loadMoreController.current && !loadMoreController.current.signal.aborted) return;

    const controller = new AbortController();
    loadMoreController.current = controller;
    setIsLoadingMore(true);
    setLoadMoreError('');
    getProducts({ ...filters, limit: CATALOG_PAGE_SIZE, offset: products.length }, controller.signal)
      .then((page) => {
        if (controller.signal.aborted) return;
        setProducts((current) => {
          const known = new Set(current.map((product) => product.id));
          return [...current, ...page.filter((product) => !known.has(product.id))];
        });
        setHasMore(page.length === CATALOG_PAGE_SIZE);
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setLoadMoreError(errorMessage(err, 'Unexpected catalog request error.'));
      })
      .finally(() => {
        if (loadMoreController.current === controller) loadMoreController.current = null;
        if (!controller.signal.aborted) setIsLoadingMore(false);
      });
  }

  /** Clears department / form / status but keeps the search text. */
  function resetRefinements() {
    setSelectedDepartment('');
    setDosageForm('');
    setRegulatoryStatus('');
  }

  function clearFilters() {
    setSearchQuery('');
    resetRefinements();
  }

  return {
    searchQuery, setSearchQuery,
    selectedDepartment, setSelectedDepartment,
    dosageForm, setDosageForm,
    regulatoryStatus, setRegulatoryStatus,
    products, isLoading, error, hasMore, isLoadingMore, loadMoreError,
    loadMore, resetRefinements, clearFilters,
    retry: () => setRetryCount((n) => n + 1),
  };
}

export function useProductDetail(productId: string) {
  const [product, setProduct] = useState<CatalogProductDetail | null>(null);
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [retryCount, setRetryCount] = useState(0);

  useEffect(() => {
    setProduct(null);
    if (!productId) {
      setError('');
      setIsLoading(false);
      return;
    }
    const controller = new AbortController();
    setIsLoading(true);
    setError('');
    getProduct(productId, controller.signal)
      .then(setProduct)
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setError(errorMessage(err, 'Unexpected product request error.'));
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false);
      });
    return () => controller.abort();
  }, [productId, retryCount]);

  return { product, error, isLoading, retry: () => setRetryCount((n) => n + 1) };
}

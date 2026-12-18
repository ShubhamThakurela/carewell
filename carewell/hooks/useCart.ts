import { useCallback, useRef, useState } from 'react';
import { changeCartItem, getCart, mergeCart } from '../cartApi';
import type { CartResponse } from '../cartApi';
import type { CatalogProduct } from '../catalogApi';
import { cartStateFromResponse, errorMessage } from '../utils';
import type { CartState } from '../utils';

const CART_ERROR = 'Unexpected cart error.';

export function useCart(accountToken: string | null) {
  const [cart, setCart] = useState<CartState>({});
  const [cartError, setCartError] = useState('');
  const mutationQueue = useRef<Promise<void>>(Promise.resolve());
  const sessionVersion = useRef(0);

  const items = Object.values(cart);
  const count = items.reduce((sum, item) => sum + item.quantity, 0);
  const total = items.reduce((sum, { product, quantity }) => sum + (product.mrp ?? 0) * quantity, 0);
  const hasUnpricedItems = items.some(({ product }) => product.mrp === null);

  const invalidateSession = useCallback(() => {
    sessionVersion.current += 1;
  }, []);

  const applyServerCart = useCallback((response: CartResponse) => {
    setCart(cartStateFromResponse(response));
    setCartError('');
  }, []);

  const clearCart = useCallback(() => {
    setCart({});
    setCartError('');
  }, []);

  const resetForSignOut = useCallback(() => {
    sessionVersion.current += 1;
    clearCart();
  }, [clearCart]);

  /** Serialises server-side quantity changes; stale results from an old session are dropped. */
  function queueChange(medicineId: number, change: -1 | 1) {
    if (!accountToken) return;
    const token = accountToken;
    const version = sessionVersion.current;
    mutationQueue.current = mutationQueue.current
      .then(async () => {
        const updated = await changeCartItem(token, medicineId, change);
        if (sessionVersion.current === version) applyServerCart(updated);
      })
      .catch(async (error: unknown) => {
        if (sessionVersion.current !== version) return;
        try {
          const current = await getCart(token);
          if (sessionVersion.current === version) {
            setCart(cartStateFromResponse(current));
            setCartError(errorMessage(error, CART_ERROR));
          }
        } catch (refreshError: unknown) {
          if (sessionVersion.current === version) {
            setCartError(
              `${errorMessage(error, CART_ERROR)} Cart refresh failed: ${errorMessage(refreshError, CART_ERROR)}`,
            );
          }
        }
      });
  }

  function addToCart(product: CatalogProduct) {
    if (accountToken) {
      queueChange(product.medicine_id, 1);
      return;
    }
    setCart((current) => ({
      ...current,
      [product.id]: { product, quantity: (current[product.id]?.quantity ?? 0) + 1 },
    }));
  }

  function changeQuantity(productId: string, change: -1 | 1) {
    if (accountToken) {
      const medicineId = cart[productId]?.product.medicine_id;
      if (medicineId !== undefined) queueChange(medicineId, change);
      return;
    }
    setCart((current) => {
      const item = current[productId];
      if (!item) return current;
      const next = { ...current };
      const quantity = item.quantity + change;
      if (quantity > 0) next[productId] = { ...item, quantity };
      else delete next[productId];
      return next;
    });
  }

  /** Called right after sign-in: pushes the guest basket to the server and adopts the merged result. */
  async function mergeGuestCart(accessToken: string, mergeId: string) {
    sessionVersion.current += 1;
    const merged = await mergeCart(
      accessToken,
      mergeId,
      items.map(({ product, quantity }) => ({ medicine_id: product.medicine_id, quantity })),
    );
    applyServerCart(merged);
  }

  async function waitForPendingChanges() {
    await mutationQueue.current;
  }

  return {
    items,
    byId: cart,
    count,
    total,
    hasUnpricedItems,
    error: cartError,
    setError: setCartError,
    addToCart,
    changeQuantity,
    mergeGuestCart,
    waitForPendingChanges,
    invalidateSession,
    applyServerCart,
    clearCart,
    resetForSignOut,
  };
}

export type CartApi = ReturnType<typeof useCart>;

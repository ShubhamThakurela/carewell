import { useCallback, useState } from 'react';

export type CatalogRoute =
  | { type: 'home' }
  | { type: 'catalog' }
  | { type: 'product'; productId: string };

export function useCatalogRoute() {
  const [screen, setScreen] = useState<CatalogRoute>({ type: 'home' });
  const [returnRoute, setReturnRoute] = useState<CatalogRoute>({ type: 'home' });

  const goHome = useCallback(() => setScreen({ type: 'home' }), []);
  const goCatalog = useCallback(() => setScreen({ type: 'catalog' }), []);
  const goBack = useCallback(() => setScreen(returnRoute), [returnRoute]);
  const openProduct = useCallback((productId: string) => {
    if (screen.type !== 'product') setReturnRoute(screen);
    setScreen({ type: 'product', productId });
  }, [screen]);

  return {
    screen,
    currentProductId: screen.type === 'product' ? screen.productId : '',
    goHome,
    goCatalog,
    goBack,
    openProduct,
  };
}

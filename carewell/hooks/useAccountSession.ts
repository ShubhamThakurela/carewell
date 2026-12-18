import { useEffect, useState } from 'react';
import { ApiRequestError, getProfile } from '../authApi';
import type { AuthSession, AuthUser } from '../authApi';
import { clearAuthToken, getAuthToken } from '../authStorage';
import { getCart } from '../cartApi';
import type { CartResponse } from '../cartApi';
import { errorMessage } from '../utils';
import { useCart } from './useCart';
import type { ThemePreference } from './useThemePreference';

/** Owns the signed-in user, the auth token and (because it depends on the token) the basket. */
export function useAccountSession(theme: ThemePreference) {
  const [accountUser, setAccountUser] = useState<AuthUser | null>(null);
  const [accountToken, setAccountToken] = useState<string | null>(null);
  const [accountError, setAccountError] = useState('');
  const [isRestoring, setIsRestoring] = useState(true);
  const cart = useCart(accountToken);

  const { restoreSavedTheme, applyAccountTheme, setIsDarkMode } = theme;
  const { invalidateSession, applyServerCart, setError: setCartError } = cart;

  useEffect(() => {
    let active = true;

    const restore = async () => {
      const savedTheme = await restoreSavedTheme();
      try {
        const token = await getAuthToken();
        if (!active || !token) return;

        const user = await getProfile(token);
        let savedCart: CartResponse | null = null;
        try {
          savedCart = await getCart(token);
        } catch (error: unknown) {
          if (active) setCartError(errorMessage(error, 'Unexpected cart error.'));
        }
        if (!active) return;

        invalidateSession();
        setAccountToken(token);
        setAccountUser(user);
        await applyAccountTheme(user.dark_mode);
        if (savedCart) applyServerCart(savedCart);
      } catch (error: unknown) {
        if (!active) return;
        if (error instanceof ApiRequestError && error.status === 401) {
          await clearAuthToken();
          setAccountToken(null);
          setAccountUser(null);
          setIsDarkMode(savedTheme ?? false);
        } else {
          setAccountError(errorMessage(error, 'Unable to restore the account session.'));
        }
      } finally {
        if (active) setIsRestoring(false);
      }
    };

    void restore();
    return () => {
      active = false;
    };
  }, [restoreSavedTheme, applyAccountTheme, setIsDarkMode, invalidateSession, applyServerCart, setCartError]);

  async function handleAuthenticated(session: AuthSession, mergeId: string) {
    await cart.mergeGuestCart(session.access_token, mergeId);
    setAccountToken(session.access_token);
    setAccountUser(session.user);
    setAccountError('');
    await theme.applyAccountTheme(session.user.dark_mode);
  }

  function handleSignedOut() {
    cart.resetForSignOut();
    setAccountToken(null);
    setAccountUser(null);
  }

  return {
    accountUser,
    accountToken,
    accountError,
    isRestoring,
    cart,
    setAccountUser,
    handleAuthenticated,
    handleSignedOut,
  };
}

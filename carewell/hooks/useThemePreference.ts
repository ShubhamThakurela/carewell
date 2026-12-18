import { useCallback, useState } from 'react';
import { updateProfile } from '../authApi';
import type { AuthUser } from '../authApi';
import { getThemePreference, saveThemePreference } from '../themeStorage';
import { errorMessage } from '../utils';

export function useThemePreference() {
  const [isDarkMode, setIsDarkMode] = useState(false);
  const [isThemeSaving, setIsThemeSaving] = useState(false);
  const [themeError, setThemeError] = useState('');

  /** Applies the locally stored preference and returns it (null when none or unreadable). */
  const restoreSavedTheme = useCallback(async (): Promise<boolean | null> => {
    try {
      const saved = await getThemePreference();
      if (saved !== null) setIsDarkMode(saved);
      return saved;
    } catch (error: unknown) {
      setThemeError(errorMessage(error, 'Unable to restore the theme preference.'));
      return null;
    }
  }, []);

  /** Used after sign-in / session restore: the account's preference wins and is cached locally. */
  const applyAccountTheme = useCallback(async (dark: boolean) => {
    setIsDarkMode(dark);
    try {
      await saveThemePreference(dark);
      setThemeError('');
    } catch (error: unknown) {
      setThemeError(errorMessage(error, 'Unable to save the account theme preference.'));
    }
  }, []);

  async function toggleTheme(accountToken: string | null, onProfileUpdated: (user: AuthUser) => void) {
    if (isThemeSaving) return;
    const previousMode = isDarkMode;
    const nextMode = !previousMode;
    setIsThemeSaving(true);
    setThemeError('');
    try {
      await saveThemePreference(nextMode);
      if (accountToken) onProfileUpdated(await updateProfile(accountToken, { dark_mode: nextMode }));
      setIsDarkMode(nextMode);
    } catch (error: unknown) {
      let message = errorMessage(error, 'Unable to save the theme preference.');
      try {
        await saveThemePreference(previousMode);
      } catch (rollbackError: unknown) {
        message = `${message} The previous preference could not be restored: ${errorMessage(rollbackError, 'Unknown error.')}`;
      }
      setThemeError(message);
    } finally {
      setIsThemeSaving(false);
    }
  }

  return {
    isDarkMode,
    isThemeSaving,
    themeError,
    setIsDarkMode,
    restoreSavedTheme,
    applyAccountTheme,
    toggleTheme,
  };
}

export type ThemePreference = ReturnType<typeof useThemePreference>;

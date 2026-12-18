import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

const THEME_KEY = 'carewell.theme.dark-mode';

function getWebStorage(): Storage | null {
  if (typeof window === 'undefined') return null;
  return window.localStorage;
}

export async function getThemePreference(): Promise<boolean | null> {
  const storedValue = Platform.OS === 'web'
    ? getWebStorage()?.getItem(THEME_KEY) ?? null
    : await SecureStore.getItemAsync(THEME_KEY);
  if (storedValue === 'true') return true;
  if (storedValue === 'false') return false;
  return null;
}

export async function saveThemePreference(isDarkMode: boolean): Promise<void> {
  const value = String(isDarkMode);
  if (Platform.OS === 'web') {
    const storage = getWebStorage();
    if (!storage) throw new Error('Theme storage is unavailable in this browser.');
    storage.setItem(THEME_KEY, value);
    return;
  }
  await SecureStore.setItemAsync(THEME_KEY, value);
}

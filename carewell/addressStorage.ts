import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

const ADDRESS_KEY = 'carewell.delivery.address';

function getWebStorage(): Storage | null {
  if (typeof window === 'undefined') return null;
  return window.localStorage;
}

export async function getSavedDeliveryAddress(): Promise<string | null> {
  if (Platform.OS === 'web') return getWebStorage()?.getItem(ADDRESS_KEY) ?? null;
  return SecureStore.getItemAsync(ADDRESS_KEY);
}

export async function saveDeliveryAddress(address: string): Promise<void> {
  if (Platform.OS === 'web') {
    const storage = getWebStorage();
    if (!storage) throw new Error('Address storage is unavailable in this browser.');
    storage.setItem(ADDRESS_KEY, address);
    return;
  }
  await SecureStore.setItemAsync(ADDRESS_KEY, address);
}

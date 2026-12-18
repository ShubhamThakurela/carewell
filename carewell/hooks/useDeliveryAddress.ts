import { useEffect, useState } from 'react';
import { Platform } from 'react-native';
import * as Location from 'expo-location';
import { getSavedDeliveryAddress, saveDeliveryAddress } from '../addressStorage';
import { useDisclosure } from './useDisclosure';

export function useDeliveryAddress() {
  const [deliveryAddress, setDeliveryAddress] = useState('');
  const [manualAddress, setManualAddress] = useState('');
  const [error, setError] = useState('');
  const [isFetching, setIsFetching] = useState(false);
  const picker = useDisclosure();

  useEffect(() => {
    let active = true;
    getSavedDeliveryAddress()
      .then((address) => {
        if (active && address) {
          setDeliveryAddress(address);
          setManualAddress(address);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setError(
            err instanceof Error ? `Unable to load saved address: ${err.message}` : 'Unable to load the saved address.',
          );
        }
      });
    return () => {
      active = false;
    };
  }, []);

  function openPicker() {
    setManualAddress(deliveryAddress);
    setError('');
    picker.open();
  }

  async function commitAddress(address: string) {
    await saveDeliveryAddress(address);
    setDeliveryAddress(address);
    setManualAddress(address);
    setError('');
    picker.close();
  }

  async function useCurrentLocation() {
    setIsFetching(true);
    setError('');
    try {
      const permission = await Location.requestForegroundPermissionsAsync();
      if (permission.status !== 'granted') {
        setError('Location access was not granted. You can enter an address manually.');
        return;
      }
      const position = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });

      let address = 'Current location';
      if (Platform.OS !== 'web') {
        const [place] = await Location.reverseGeocodeAsync({
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
        });
        const parts = [place?.name, place?.street, place?.district ?? place?.city, place?.region, place?.postalCode]
          .filter((part): part is string => Boolean(part?.trim()));
        address = [...new Set(parts)].join(', ') || address;
      }
      await commitAddress(address);
    } catch (err: unknown) {
      setError(err instanceof Error ? `Unable to fetch your location: ${err.message}` : 'Unable to fetch your location.');
    } finally {
      setIsFetching(false);
    }
  }

  async function saveManualAddress() {
    const address = manualAddress.trim();
    if (!address) {
      setError('Enter an address or use your current location.');
      return;
    }
    try {
      await commitAddress(address);
    } catch (err: unknown) {
      setError(err instanceof Error ? `Unable to save the address: ${err.message}` : 'Unable to save the address.');
    }
  }

  return {
    deliveryAddress,
    manualAddress,
    setManualAddress,
    error,
    isFetching,
    pickerVisible: picker.visible,
    openPicker,
    closePicker: picker.close,
    useCurrentLocation,
    saveManualAddress,
  };
}

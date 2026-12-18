import { useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import {
  checkServiceability,
  createAddress,
  getAddresses,
  getPickupSlots,
} from './checkoutApi';
import type {
  AddressDraft,
  FulfillmentAddress,
  PickupSlot,
} from './checkoutApi';
import { createOrder } from './ordersApi';
import type { CustomerOrder } from './ordersApi';

type CheckoutModalProps = {
  visible: boolean;
  accessToken: string | null;
  basketItems: Array<{ id: string; name: string; quantity: number }>;
  estimatedSubtotal: string;
  customerName: string | null;
  customerMobile: string | null;
  isDarkMode: boolean;
  onClose: () => void;
  onOrderCreated: (order: CustomerOrder) => void;
};

type FulfillmentType = 'DELIVERY' | 'PICKUP';

const emptyAddress: AddressDraft = {
  label: 'Home',
  recipient_name: '',
  contact_mobile: '',
  address_line1: '',
  address_line2: '',
  locality: '',
  city: '',
  state: '',
  pincode: '',
};

function addressSummary(address: FulfillmentAddress): string {
  return [
    address.address_line1,
    address.address_line2,
    address.locality,
    address.city,
    address.state,
    address.pincode,
  ].filter(Boolean).join(', ');
}

export function CheckoutModal({
  visible,
  accessToken,
  basketItems,
  estimatedSubtotal,
  customerName,
  customerMobile,
  isDarkMode,
  onClose,
  onOrderCreated,
}: CheckoutModalProps) {
  const [fulfillmentType, setFulfillmentType] = useState<FulfillmentType>('DELIVERY');
  const [addresses, setAddresses] = useState<FulfillmentAddress[]>([]);
  const [slots, setSlots] = useState<PickupSlot[]>([]);
  const [selectedAddressId, setSelectedAddressId] = useState('');
  const [selectedSlotId, setSelectedSlotId] = useState('');
  const [addressDraft, setAddressDraft] = useState<AddressDraft>({
    ...emptyAddress,
    recipient_name: customerName ?? '',
    contact_mobile: customerMobile ?? '',
  });
  const [showAddressForm, setShowAddressForm] = useState(false);
  const [checkedPincode, setCheckedPincode] = useState('');
  const [isServiceable, setIsServiceable] = useState<boolean | null>(null);
  const [isCheckingPincode, setIsCheckingPincode] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [isSavingAddress, setIsSavingAddress] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const styles = useMemo(
    () => StyleSheet.create(isDarkMode ? {
      ...styleDefinitions,
      backdrop: { ...styleDefinitions.backdrop, backgroundColor: 'rgba(0, 0, 0, 0.72)' },
      modal: { ...styleDefinitions.modal, backgroundColor: '#1D2927' },
      title: { ...styleDefinitions.title, color: '#E7EFEC' },
      subtitle: { ...styleDefinitions.subtitle, color: '#AABBB6' },
      muted: { ...styleDefinitions.muted, color: '#AABBB6' },
      summaryTotal: { ...styleDefinitions.summaryTotal, color: '#E7EFEC' },
      addressCard: { ...styleDefinitions.addressCard, backgroundColor: '#24332F', borderColor: '#42514C' },
      field: { ...styleDefinitions.field, color: '#E7EFEC', backgroundColor: '#24332F', borderColor: '#42514C' },
      closeText: { ...styleDefinitions.closeText, color: '#B8C8C3' },
    } : styleDefinitions),
    [isDarkMode],
  );

  useEffect(() => {
    if (!visible || !accessToken) return;
    const controller = new AbortController();
    setIsLoading(true);
    setError('');
    Promise.all([
      getAddresses(accessToken, controller.signal),
      getPickupSlots(accessToken, controller.signal),
    ])
      .then(([loadedAddresses, loadedSlots]) => {
        setAddresses(loadedAddresses);
        setSlots(loadedSlots);
        setSelectedAddressId((current) => current || loadedAddresses[0]?.id || '');
        setSelectedSlotId((current) => current || loadedSlots[0]?.id || '');
      })
      .catch((loadError: unknown) => {
        if (!controller.signal.aborted) {
          setError(loadError instanceof Error ? loadError.message : 'Unable to load checkout options.');
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false);
      });
    return () => controller.abort();
  }, [accessToken, retry, visible]);

  async function checkPincode() {
    if (!accessToken) return;
    setIsCheckingPincode(true);
    setError('');
    try {
      const result = await checkServiceability(accessToken, addressDraft.pincode);
      setCheckedPincode(result.pincode);
      setIsServiceable(result.serviceable);
    } catch (checkError: unknown) {
      setError(checkError instanceof Error ? checkError.message : 'Unable to check this pincode.');
      setCheckedPincode('');
      setIsServiceable(null);
    } finally {
      setIsCheckingPincode(false);
    }
  }

  async function saveAddress() {
    if (!accessToken) return;
    if (checkedPincode !== addressDraft.pincode || isServiceable !== true) {
      setError('Check that the delivery pincode is serviceable before saving this address.');
      return;
    }
    setIsSavingAddress(true);
    setError('');
    try {
      const saved = await createAddress(accessToken, {
        ...addressDraft,
        address_line2: addressDraft.address_line2 || null,
      });
      setAddresses((current) => [saved, ...current]);
      setSelectedAddressId(saved.id);
      setShowAddressForm(false);
      setAddressDraft({
        ...emptyAddress,
        recipient_name: customerName ?? '',
        contact_mobile: customerMobile ?? '',
      });
      setCheckedPincode('');
      setIsServiceable(null);
    } catch (saveError: unknown) {
      setError(saveError instanceof Error ? saveError.message : 'Unable to save this address.');
    } finally {
      setIsSavingAddress(false);
    }
  }

  async function submitOrder() {
    if (!accessToken || isSubmitting) return;
    const selectedAddress = addresses.find((address) => address.id === selectedAddressId);
    if (fulfillmentType === 'DELIVERY' && !selectedAddress) {
      setError('Add and select a delivery address first.');
      return;
    }
    if (fulfillmentType === 'PICKUP' && !slots.some((slot) => slot.id === selectedSlotId)) {
      setError('Select an available pickup time.');
      return;
    }

    setIsSubmitting(true);
    setError('');
    try {
      const order = await createOrder(
        accessToken,
        fulfillmentType === 'DELIVERY'
          ? { fulfillment_type: 'DELIVERY', address_id: selectedAddressId }
          : { fulfillment_type: 'PICKUP', pickup_slot_id: selectedSlotId },
      );
      onOrderCreated(order);
    } catch (submitError: unknown) {
      setError(submitError instanceof Error ? submitError.message : 'Unable to submit the order request.');
    } finally {
      setIsSubmitting(false);
    }
  }

  function setDraftField<K extends keyof AddressDraft>(key: K, value: AddressDraft[K]) {
    setAddressDraft((current) => ({ ...current, [key]: value }));
    if (key === 'pincode') {
      setCheckedPincode('');
      setIsServiceable(null);
    }
  }

  return (
    <Modal animationType="fade" onRequestClose={onClose} transparent visible={visible}>
      <View style={styles.backdrop}>
        <View accessibilityViewIsModal style={styles.modal}>
          <View style={styles.header}>
            <View>
              <Text style={styles.eyebrow}>CHECKOUT REQUEST</Text>
              <Text style={styles.title}>Choose fulfillment</Text>
            </View>
            <Pressable accessibilityLabel="Close checkout" accessibilityRole="button" onPress={onClose}>
              <Text style={styles.closeText}>×</Text>
            </Pressable>
          </View>
          <Text style={styles.subtitle}>
            This remains a non-binding request. The pharmacy must review it and confirm price and stock.
          </Text>
          {isLoading ? (
            <View style={styles.center}>
              <ActivityIndicator color="#0F9D8A" />
              <Text style={styles.muted}>Loading addresses and pickup times...</Text>
            </View>
          ) : (
            <>
              <View style={styles.modeRow}>
                {(['DELIVERY', 'PICKUP'] as const).map((mode) => (
                  <Pressable
                    accessibilityRole="button"
                    key={mode}
                    onPress={() => setFulfillmentType(mode)}
                    style={[styles.modeButton, fulfillmentType === mode && styles.modeButtonSelected]}
                  >
                    <Text style={[styles.modeText, fulfillmentType === mode && styles.modeTextSelected]}>
                      {mode === 'DELIVERY' ? 'Delivery' : 'Store pickup'}
                    </Text>
                  </Pressable>
                ))}
              </View>
              <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
                <Text style={styles.sectionTitle}>Basket summary</Text>
                {basketItems.map((item) => (
                  <Text key={item.id} style={styles.muted}>
                    {item.name} × {item.quantity}
                  </Text>
                ))}
                <Text style={styles.summaryTotal}>
                  Reference subtotal: {estimatedSubtotal}
                </Text>
                {fulfillmentType === 'DELIVERY' ? (
                  <>
                    <Text style={styles.sectionTitle}>Delivery address</Text>
                    {addresses.length === 0 ? (
                      <Text style={styles.muted}>No saved address is serviceable yet. Add one after checking its pincode.</Text>
                    ) : addresses.map((address) => (
                      <Pressable
                        accessibilityRole="radio"
                        accessibilityState={{ checked: selectedAddressId === address.id }}
                        key={address.id}
                        onPress={() => setSelectedAddressId(address.id)}
                        style={[
                          styles.addressCard,
                          selectedAddressId === address.id && styles.selectedCard,
                        ]}
                      >
                        <Text style={styles.addressTitle}>{address.label} · {address.recipient_name}</Text>
                        <Text style={styles.muted}>{addressSummary(address)}</Text>
                      </Pressable>
                    ))}
                    <Pressable
                      accessibilityRole="button"
                      onPress={() => setShowAddressForm((current) => !current)}
                      style={styles.textButton}
                    >
                      <Text style={styles.textButtonText}>
                        {showAddressForm ? 'Cancel adding address' : 'Add delivery address'}
                      </Text>
                    </Pressable>
                    {showAddressForm ? (
                      <View style={styles.form}>
                        {([
                          ['label', 'Label (Home, Work)'],
                          ['recipient_name', 'Recipient name'],
                          ['contact_mobile', 'Contact mobile'],
                          ['address_line1', 'Address line 1'],
                          ['address_line2', 'Address line 2 (optional)'],
                          ['locality', 'Area / locality'],
                          ['city', 'City'],
                          ['state', 'State'],
                          ['pincode', '6-digit pincode'],
                        ] as const).map(([field, label]) => (
                          <TextInput
                            accessibilityLabel={label}
                            autoCapitalize={field === 'pincode' || field === 'contact_mobile' ? 'none' : 'words'}
                            keyboardType={field === 'pincode' || field === 'contact_mobile' ? 'phone-pad' : 'default'}
                            key={field}
                            maxLength={field === 'pincode' ? 6 : undefined}
                            onChangeText={(value) => setDraftField(
                              field,
                              field === 'pincode' ? value.replace(/\D/g, '').slice(0, 6) : value,
                            )}
                            placeholder={label}
                            style={styles.field}
                            value={addressDraft[field] ?? ''}
                          />
                        ))}
                        <Pressable
                          accessibilityRole="button"
                          disabled={isCheckingPincode || addressDraft.pincode.length !== 6}
                          onPress={checkPincode}
                          style={styles.secondaryButton}
                        >
                          {isCheckingPincode ? (
                            <ActivityIndicator color="#0B7C6D" />
                          ) : (
                            <Text style={styles.secondaryButtonText}>Check pincode serviceability</Text>
                          )}
                        </Pressable>
                        {checkedPincode === addressDraft.pincode && isServiceable !== null ? (
                          <Text style={isServiceable ? styles.success : styles.error}>
                            {isServiceable ? 'Delivery available for this pincode.' : 'Delivery is not available for this pincode.'}
                          </Text>
                        ) : null}
                        <Pressable
                          accessibilityRole="button"
                          disabled={isSavingAddress || isServiceable !== true}
                          onPress={saveAddress}
                          style={[styles.primaryButton, (isSavingAddress || isServiceable !== true) && styles.disabled]}
                        >
                          {isSavingAddress ? (
                            <ActivityIndicator color="#FFFFFF" />
                          ) : (
                            <Text style={styles.primaryButtonText}>Save address</Text>
                          )}
                        </Pressable>
                      </View>
                    ) : null}
                  </>
                ) : (
                  <>
                    <Text style={styles.sectionTitle}>Available pickup times</Text>
                    {slots.length === 0 ? (
                      <Text style={styles.muted}>No pickup times are currently listed. Please check again later.</Text>
                    ) : slots.map((slot) => (
                      <Pressable
                        accessibilityRole="radio"
                        accessibilityState={{ checked: selectedSlotId === slot.id }}
                        key={slot.id}
                        onPress={() => setSelectedSlotId(slot.id)}
                        style={[styles.addressCard, selectedSlotId === slot.id && styles.selectedCard]}
                      >
                        <Text style={styles.addressTitle}>
                          {new Date(slot.starts_at).toLocaleString()} – {new Date(slot.ends_at).toLocaleTimeString()}
                        </Text>
                      </Pressable>
                    ))}
                  </>
                )}
              </ScrollView>
              {error ? <Text accessibilityRole="alert" style={styles.error}>{error}</Text> : null}
              <View style={styles.footer}>
                <Pressable
                  accessibilityRole="button"
                  disabled={isSubmitting}
                  onPress={submitOrder}
                  style={[styles.primaryButton, isSubmitting && styles.disabled]}
                >
                  {isSubmitting ? (
                    <ActivityIndicator color="#FFFFFF" />
                  ) : (
                    <Text style={styles.primaryButtonText}>Submit pending request</Text>
                  )}
                </Pressable>
              </View>
            </>
          )}
        </View>
      </View>
    </Modal>
  );
}

const styleDefinitions = {
  backdrop: { flex: 1, justifyContent: 'center', alignItems: 'center', backgroundColor: 'rgba(23, 45, 41, 0.48)', padding: 16 },
  modal: { width: '100%', maxWidth: 620, maxHeight: '92%', borderRadius: 22, backgroundColor: '#FFFFFF', overflow: 'hidden' },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 19, paddingVertical: 14 },
  eyebrow: { color: '#0F9D8A', fontSize: 9, letterSpacing: 1, fontWeight: '900' },
  title: { color: '#203D38', fontSize: 20, fontWeight: '800', marginTop: 4 },
  closeText: { color: '#6E817C', fontSize: 28, lineHeight: 32, paddingHorizontal: 5 },
  subtitle: { color: '#70857F', fontSize: 10, lineHeight: 15, paddingHorizontal: 19, paddingBottom: 8 },
  modeRow: { flexDirection: 'row', gap: 8, paddingHorizontal: 19, paddingVertical: 10 },
  modeButton: { flex: 1, borderWidth: 1, borderColor: '#DDE8E5', borderRadius: 11, padding: 10, alignItems: 'center' },
  modeButtonSelected: { backgroundColor: '#E7F5F2', borderColor: '#0F9D8A' },
  modeText: { color: '#70857F', fontSize: 11, fontWeight: '800' },
  modeTextSelected: { color: '#0B7C6D' },
  content: { paddingHorizontal: 19, paddingVertical: 8, gap: 8 },
  sectionTitle: { color: '#203D38', fontSize: 13, fontWeight: '900', marginTop: 5 },
  summaryTotal: { color: '#203D38', fontSize: 10, fontWeight: '900', paddingVertical: 3 },
  addressCard: { borderWidth: 1, borderColor: '#E2EBE8', borderRadius: 12, padding: 11, backgroundColor: '#FAFCFB' },
  selectedCard: { borderColor: '#0F9D8A', backgroundColor: '#F1FAF8' },
  addressTitle: { color: '#203D38', fontSize: 11, fontWeight: '800' },
  muted: { color: '#81918D', fontSize: 10, lineHeight: 15 },
  textButton: { alignSelf: 'flex-start', paddingVertical: 7 },
  textButtonText: { color: '#0B7C6D', fontSize: 11, fontWeight: '800' },
  form: { gap: 7, padding: 11, borderWidth: 1, borderColor: '#E2EBE8', borderRadius: 12 },
  field: { minHeight: 40, borderWidth: 1, borderColor: '#DDE8E5', borderRadius: 9, paddingHorizontal: 10, color: '#203D38', backgroundColor: '#FFFFFF', fontSize: 11 },
  secondaryButton: { minHeight: 38, justifyContent: 'center', alignItems: 'center', borderWidth: 1, borderColor: '#0F9D8A', borderRadius: 9, padding: 8 },
  secondaryButtonText: { color: '#0B7C6D', fontSize: 10, fontWeight: '800' },
  primaryButton: { minHeight: 43, borderRadius: 11, alignItems: 'center', justifyContent: 'center', backgroundColor: '#0B7C6D', paddingHorizontal: 14 },
  primaryButtonText: { color: '#FFFFFF', fontSize: 11, fontWeight: '900' },
  disabled: { opacity: 0.55 },
  success: { color: '#0B7C6D', fontSize: 10, fontWeight: '800' },
  error: { color: '#A64235', fontSize: 10, textAlign: 'center', paddingHorizontal: 18, paddingVertical: 5 },
  footer: { padding: 15, borderTopWidth: 1, borderTopColor: '#E7EFEC' },
  center: { minHeight: 120, alignItems: 'center', justifyContent: 'center', gap: 10 },
} as const;

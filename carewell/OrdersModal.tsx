import { useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  Linking,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { createPaymentLink, downloadInvoice, getOrders } from './ordersApi';
import type { CustomerOrder, OrderStatus, PaymentStatus } from './ordersApi';

type OrdersModalProps = {
  visible: boolean;
  accessToken: string | null;
  isDarkMode: boolean;
  highlightedOrderId: string | null;
  onClose: () => void;
};

const statusLabels: Record<OrderStatus, string> = {
  PENDING_REVIEW: 'Pending pharmacy review',
  REVIEWED: 'Reviewed by pharmacy',
  REJECTED: 'Request could not proceed',
  CANCELLED: 'Cancelled',
};

const paymentStatusLabels: Record<PaymentStatus, string> = {
  CREATED: 'Payment link created',
  PENDING: 'Payment pending',
  PAID: 'Payment received',
  FAILED: 'Payment failed',
  CANCELLED: 'Payment cancelled',
  REFUNDED: 'Refunded',
  PARTIALLY_REFUNDED: 'Partially refunded',
};

function formatPrice(value: string | null, currency: string): string {
  if (value === null) return 'Unavailable';
  return `${currency === 'INR' ? '₹' : `${currency} `}${value}`;
}

export function OrdersModal({
  visible,
  accessToken,
  isDarkMode,
  highlightedOrderId,
  onClose,
}: OrdersModalProps) {
  const [orders, setOrders] = useState<CustomerOrder[]>([]);
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [retry, setRetry] = useState(0);
  const [actionOrderId, setActionOrderId] = useState<string | null>(null);
  const [actionError, setActionError] = useState('');
  const styles = useMemo(
    () => StyleSheet.create(isDarkMode ? {
      ...styleDefinitions,
      backdrop: { ...styleDefinitions.backdrop, backgroundColor: 'rgba(0, 0, 0, 0.72)' },
      modal: { ...styleDefinitions.modal, backgroundColor: '#1D2927' },
      headerBorder: { ...styleDefinitions.headerBorder, borderBottomColor: '#35433F' },
      title: { ...styleDefinitions.title, color: '#E7EFEC' },
      closeText: { ...styleDefinitions.closeText, color: '#B8C8C3' },
      subtitle: { ...styleDefinitions.subtitle, color: '#AABBB6' },
      orderCard: { ...styleDefinitions.orderCard, backgroundColor: '#24332F', borderColor: '#42514C' },
      orderTitle: { ...styleDefinitions.orderTitle, color: '#E7EFEC' },
      itemName: { ...styleDefinitions.itemName, color: '#E7EFEC' },
      muted: { ...styleDefinitions.muted, color: '#AABBB6' },
      statusMessage: { ...styleDefinitions.statusMessage, color: '#AABBB6' },
      emptyText: { ...styleDefinitions.emptyText, color: '#AABBB6' },
      actionButton: { ...styleDefinitions.actionButton, borderColor: '#4C6962' },
    } : styleDefinitions),
    [isDarkMode],
  );

  useEffect(() => {
    if (!visible || !accessToken) return;
    const controller = new AbortController();
    setIsLoading(true);
    setError('');
    getOrders(accessToken, controller.signal)
      .then(setOrders)
      .catch((loadError: unknown) => {
        if (!controller.signal.aborted) {
          setError(loadError instanceof Error ? loadError.message : 'Unable to load order history.');
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false);
      });
    return () => controller.abort();
  }, [accessToken, retry, visible]);

  async function payForOrder(order: CustomerOrder) {
    if (!accessToken) return;
    setActionOrderId(order.id);
    setActionError('');
    try {
      const payment = await createPaymentLink(accessToken, order.id);
      await Linking.openURL(payment.checkout_url);
      setRetry((current) => current + 1);
    } catch (actionError: unknown) {
      setActionError(actionError instanceof Error ? actionError.message : 'Unable to open payment.');
    } finally {
      setActionOrderId(null);
    }
  }

  async function saveInvoice(order: CustomerOrder) {
    if (!accessToken) return;
    setActionOrderId(order.id);
    setActionError('');
    try {
      await downloadInvoice(accessToken, order.id);
    } catch (actionError: unknown) {
      setActionError(actionError instanceof Error ? actionError.message : 'Unable to download invoice PDF.');
    } finally {
      setActionOrderId(null);
    }
  }

  return (
    <Modal animationType="fade" onRequestClose={onClose} transparent visible={visible}>
      <View style={styles.backdrop}>
        <View accessibilityViewIsModal style={styles.modal}>
          <View style={[styles.header, styles.headerBorder]}>
            <View>
              <Text style={styles.eyebrow}>CAREWELL ACCOUNT</Text>
              <Text style={styles.title}>Order history</Text>
            </View>
            <Pressable accessibilityLabel="Close order history" accessibilityRole="button" onPress={onClose}>
              <Text style={styles.closeText}>×</Text>
            </Pressable>
          </View>
          <Text style={styles.subtitle}>
            Requests remain pending until the pharmacy confirms price and availability.
          </Text>
          {isLoading ? (
            <View style={styles.center}>
              <ActivityIndicator color="#0F9D8A" />
              <Text style={styles.emptyText}>Loading your orders...</Text>
            </View>
          ) : error ? (
            <View style={styles.center}>
              <Text accessibilityRole="alert" style={styles.error}>{error}</Text>
              <Pressable accessibilityRole="button" onPress={() => setRetry((current) => current + 1)} style={styles.retryButton}>
                <Text style={styles.retryText}>Try again</Text>
              </Pressable>
            </View>
          ) : orders.length === 0 ? (
            <View style={styles.center}>
              <Text style={styles.emptyTitle}>No orders yet</Text>
              <Text style={styles.emptyText}>Your pharmacy order requests will appear here.</Text>
            </View>
          ) : (
            <ScrollView contentContainerStyle={styles.orderList}>
              {orders.map((order) => {
                const latestEvent = order.status_history[order.status_history.length - 1];
                return (
                  <View
                    key={order.id}
                    style={[
                      styles.orderCard,
                      order.id === highlightedOrderId && styles.highlightedOrder,
                    ]}
                  >
                    {order.id === highlightedOrderId ? (
                      <Text style={styles.newOrderLabel}>Order request submitted</Text>
                    ) : null}
                    <View style={styles.orderHeading}>
                      <Text style={styles.orderTitle}>Order {order.id.slice(0, 8).toUpperCase()}</Text>
                      <Text style={styles.status}>{statusLabels[order.status]}</Text>
                    </View>
                    <Text style={styles.muted}>{new Date(order.created_at).toLocaleString()}</Text>
                    {order.fulfillment_type === 'DELIVERY' && order.delivery_address ? (
                      <Text style={styles.muted}>
                        Delivery to: {order.delivery_address.address_line1}, {order.delivery_address.city} {order.delivery_address.pincode}
                      </Text>
                    ) : order.fulfillment_type === 'PICKUP' && order.pickup_slot_start ? (
                      <Text style={styles.muted}>
                        Pickup: {new Date(order.pickup_slot_start).toLocaleString()}
                      </Text>
                    ) : null}
                    {order.items.map((item, index) => (
                      <View key={`${order.id}-${index}`} style={styles.orderItem}>
                        <Text style={styles.itemName}>{item.product_name} × {item.quantity}</Text>
                        <Text style={styles.muted}>
                          Reference estimate: {formatPrice(item.estimated_line_total, order.currency_code)}
                        </Text>
                        {item.prescription_required !== false ? (
                          <Text style={styles.reviewNote}>Pharmacist review required</Text>
                        ) : null}
                      </View>
                    ))}
                    <View style={styles.totalRow}>
                      <Text style={styles.orderTitle}>
                        {order.final_total ? 'Pharmacy-confirmed total' : 'Estimated subtotal'}
                      </Text>
                      <Text style={styles.orderTitle}>
                        {formatPrice(order.final_total ?? order.estimated_subtotal, order.currency_code)}
                      </Text>
                    </View>
                    {order.requires_pharmacist_review ? (
                      <Text style={styles.reviewNote}>
                        Rx or unknown prescription status: pharmacist review is required before proceeding.
                      </Text>
                    ) : null}
                    <Text style={styles.statusMessage}>
                      {latestEvent?.message ?? 'Price and availability are not confirmed.'}
                    </Text>
                    {order.payment_status ? (
                      <Text style={styles.muted}>
                        {paymentStatusLabels[order.payment_status]}
                        {order.refund_status ? ` · Refund ${order.refund_status.toLowerCase()}` : ''}
                      </Text>
                    ) : null}
                    {order.status === 'REVIEWED' && !order.payment_ready ? (
                      <Text style={styles.muted}>
                        Payment opens after the pharmacy confirms final item prices and availability.
                      </Text>
                    ) : null}
                    {order.payment_ready
                      && order.payment_status !== 'PAID'
                      && order.payment_status !== 'REFUNDED'
                      && order.payment_status !== 'PARTIALLY_REFUNDED' ? (
                      <Pressable
                        accessibilityRole="button"
                        disabled={actionOrderId !== null}
                        onPress={() => payForOrder(order)}
                        style={styles.actionButton}
                      >
                        {actionOrderId === order.id ? (
                          <ActivityIndicator color="#0B7C6D" />
                        ) : (
                          <Text style={styles.actionButtonText}>
                            {order.payment_checkout_url ? 'Continue to payment' : 'Pay online'}
                          </Text>
                        )}
                      </Pressable>
                    ) : null}
                    <Pressable
                      accessibilityRole="button"
                      disabled={actionOrderId !== null}
                      onPress={() => saveInvoice(order)}
                      style={styles.actionButton}
                    >
                      {actionOrderId === order.id ? (
                        <ActivityIndicator color="#0B7C6D" />
                      ) : (
                        <Text style={styles.actionButtonText}>Download provisional PDF</Text>
                      )}
                    </Pressable>
                  </View>
                );
              })}
            </ScrollView>
          )}
          {actionError ? <Text accessibilityRole="alert" style={styles.error}>{actionError}</Text> : null}
        </View>
      </View>
    </Modal>
  );
}

const styleDefinitions = {
  backdrop: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: 'rgba(23, 45, 41, 0.48)',
    padding: 16,
  },
  modal: {
    width: '100%',
    maxWidth: 620,
    maxHeight: '90%',
    borderRadius: 22,
    backgroundColor: '#FFFFFF',
    overflow: 'hidden',
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 19,
    paddingVertical: 15,
  },
  headerBorder: { borderBottomWidth: 1, borderBottomColor: '#E7EFEC' },
  eyebrow: { color: '#0F9D8A', fontSize: 9, letterSpacing: 1, fontWeight: '900' },
  title: { color: '#203D38', fontSize: 21, fontWeight: '800', marginTop: 4 },
  closeText: { color: '#6E817C', fontSize: 28, lineHeight: 32, paddingHorizontal: 5 },
  subtitle: { color: '#70857F', fontSize: 11, lineHeight: 16, paddingHorizontal: 19, paddingTop: 12 },
  center: { minHeight: 190, alignItems: 'center', justifyContent: 'center', padding: 20, gap: 9 },
  emptyTitle: { color: '#203D38', fontSize: 15, fontWeight: '800' },
  emptyText: { color: '#70857F', fontSize: 11, textAlign: 'center' },
  error: { color: '#A64235', fontSize: 11, textAlign: 'center' },
  retryButton: { padding: 8 },
  retryText: { color: '#0B7C6D', fontSize: 11, fontWeight: '800' },
  orderList: { padding: 14, gap: 11 },
  orderCard: { borderWidth: 1, borderColor: '#E2EBE8', borderRadius: 15, padding: 13, backgroundColor: '#FAFCFB' },
  highlightedOrder: { borderColor: '#0F9D8A', borderWidth: 2 },
  newOrderLabel: { color: '#0B7C6D', fontSize: 9, fontWeight: '900', marginBottom: 7 },
  orderHeading: { gap: 6 },
  orderTitle: { color: '#203D38', fontSize: 11, fontWeight: '900' },
  status: { color: '#0B7C6D', fontSize: 10, fontWeight: '800', marginTop: 4 },
  muted: { color: '#81918D', fontSize: 9, lineHeight: 14, marginTop: 3 },
  orderItem: { borderTopWidth: 1, borderTopColor: '#E7EFEC', marginTop: 10, paddingTop: 9 },
  itemName: { color: '#203D38', fontSize: 10, fontWeight: '800' },
  reviewNote: { color: '#A55B42', fontSize: 9, lineHeight: 14, marginTop: 4 },
  totalRow: { flexDirection: 'row', justifyContent: 'space-between', borderTopWidth: 1, borderTopColor: '#E7EFEC', marginTop: 11, paddingTop: 10 },
  statusMessage: { color: '#70857F', fontSize: 9, lineHeight: 14, marginTop: 9 },
  actionButton: { minHeight: 36, justifyContent: 'center', alignItems: 'center', borderWidth: 1, borderColor: '#B8D9D2', borderRadius: 9, paddingHorizontal: 10, marginTop: 8 },
  actionButtonText: { color: '#0B7C6D', fontSize: 10, fontWeight: '800' },
} as const;

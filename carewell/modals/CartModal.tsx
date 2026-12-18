import { Modal, Pressable, ScrollView, Text, View } from 'react-native';
import type { AuthUser } from '../authApi';
import { useTheme } from '../ThemeContext';
import { formatPrice, getDepartmentVisual } from '../utils';
import type { CartState } from '../utils';

type CartItem = CartState[string];

type Props = {
  visible: boolean;
  onClose: () => void;
  isDesktop: boolean;
  items: CartItem[];
  error: string;
  subtotal: string;
  isSignedIn: boolean;
  accountUser: AuthUser | null;
  onChangeQuantity: (productId: string, change: -1 | 1) => void;
  onCheckout: () => void;
};

function CartItemRow({ item, onChangeQuantity }: { item: CartItem; onChangeQuantity: Props['onChangeQuantity'] }) {
  const { styles } = useTheme();
  const { product, quantity } = item;
  const visual = getDepartmentVisual(product.department.slug);
  return (
    <View style={styles.cartItem}>
      <View style={[styles.cartItemIcon, { backgroundColor: visual.color }]}>
        <Text style={styles.cartItemMark}>{visual.icon}</Text>
      </View>
      <View style={styles.cartItemCopy}>
        <Text style={styles.cartItemName}>{product.name}</Text>
        <Text style={styles.cartItemMeta}>
          {product.pack_size ?? 'Pack details not supplied'} · {formatPrice(product.mrp)}
        </Text>
        {product.regulatory_status === 'Rx' ? <Text style={styles.cartRxNote}>Prescription required</Text> : null}
        {product.regulatory_status === 'Unknown' ? (
          <Text style={styles.cartRxNote}>Prescription status not supplied</Text>
        ) : null}
      </View>
      <View style={styles.quantityControl}>
        <Pressable
          accessibilityLabel={`Remove one ${product.name}`}
          onPress={() => onChangeQuantity(product.id, -1)}
          style={styles.quantityButton}
        >
          <Text style={styles.quantityButtonText}>−</Text>
        </Pressable>
        <Text style={styles.quantityText}>{quantity}</Text>
        <Pressable
          accessibilityLabel={`Add one ${product.name}`}
          onPress={() => onChangeQuantity(product.id, 1)}
          style={styles.quantityButton}
        >
          <Text style={styles.quantityButtonText}>+</Text>
        </Pressable>
      </View>
    </View>
  );
}

export function CartModal({
  visible, onClose, isDesktop, items, error, subtotal, isSignedIn, accountUser, onChangeQuantity, onCheckout,
}: Props) {
  const { styles } = useTheme();

  return (
    <Modal animationType="fade" onRequestClose={onClose} transparent visible={visible}>
      <View style={styles.modalBackdrop}>
        <View style={[styles.cartModal, isDesktop && styles.cartModalDesktop]}>
          <View style={styles.cartModalHeader}>
            <View>
              <Text style={styles.cartModalEyebrow}>YOUR CAREWELL BASKET</Text>
              <Text style={styles.cartModalTitle}>Your basket</Text>
            </View>
            <Pressable accessibilityLabel="Close basket" accessibilityRole="button" onPress={onClose} style={styles.closeButton}>
              <Text style={styles.closeButtonText}>×</Text>
            </Pressable>
          </View>
          {error ? <Text accessibilityRole="alert" style={styles.cartError}>{error}</Text> : null}

          {items.length ? (
            <>
              <ScrollView contentContainerStyle={styles.cartItemList}>
                {items.map((item) => (
                  <CartItemRow item={item} key={item.product.id} onChangeQuantity={onChangeQuantity} />
                ))}
              </ScrollView>
              <View style={styles.cartSummary}>
                <View style={styles.cartTotalRow}>
                  <Text style={styles.cartTotalLabel}>Estimated subtotal</Text>
                  <Text style={styles.cartTotalValue}>{subtotal}</Text>
                </View>
                <Text style={styles.cartPreviewNote}>
                  Non-binding request only. Reference MRP and stock require pharmacy confirmation; Rx and unknown-status items need pharmacist review.
                </Text>
                <Pressable accessibilityRole="button" onPress={onCheckout} style={styles.orderRequestButton}>
                  <Text style={styles.continueShoppingText}>
                    {isSignedIn ? 'Continue to checkout' : 'Sign in to request review'}
                  </Text>
                </Pressable>
                <Pressable onPress={onClose} style={styles.continueShopping}>
                  <Text style={styles.continueShoppingText}>Continue shopping</Text>
                </Pressable>
              </View>
            </>
          ) : (
            <View style={styles.emptyBasket}>
              <View style={styles.emptyBasketIcon}><Text style={styles.emptyBasketPlus}>+</Text></View>
              <Text style={styles.emptyBasketTitle}>Your basket is ready</Text>
              <Text style={styles.emptyBasketCopy}>
                {accountUser
                  ? 'Your saved basket is empty. Browse medicines to add items.'
                  : 'Browse medicines to add items. Sign in to save your basket across sessions.'}
              </Text>
              <Pressable onPress={onClose} style={styles.emptyBasketButton}>
                <Text style={styles.emptyBasketButtonText}>Explore products</Text>
              </Pressable>
            </View>
          )}
        </View>
      </View>
    </Modal>
  );
}

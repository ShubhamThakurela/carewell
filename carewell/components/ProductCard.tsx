import { Pressable, Text, View } from 'react-native';
import type { CatalogProduct } from '../catalogApi';
import { useTheme } from '../ThemeContext';
import { formatPrice, getDepartmentVisual, getProductAvailability, getProductComposition } from '../utils';
import { ProductImage } from './ProductImage';
import { RegulatoryBadge } from './RegulatoryBadge';

type Props = {
  product: CatalogProduct;
  quantity: number;
  compact: boolean;
  onAdd: () => void;
  onOpen: () => void;
};

export function ProductCard({ product, quantity, compact, onAdd, onOpen }: Props) {
  const { styles } = useTheme();
  const visual = getDepartmentVisual(product.department.slug);
  const { outOfStock, priceUnavailable, canAdd } = getProductAvailability(product);

  const addLabel = outOfStock
    ? 'Out of stock'
    : priceUnavailable
      ? 'Price unavailable'
      : quantity > 0
        ? `+${quantity} Add`
        : '+ Add';

  const prescriptionNote =
    product.regulatory_status === 'Rx'
      ? 'Prescription required before checkout'
      : product.regulatory_status === 'Unknown'
        ? 'Prescription status not supplied'
        : null;

  return (
    <View style={[styles.productCard, compact && styles.productCardCompact]}>
      <View style={[styles.productArtwork, { backgroundColor: visual.color }]}>
        <View style={styles.productGlow} />
        <View style={styles.productBottle}>
          <View style={styles.bottleCap} />
          <View style={styles.bottleLabel}>
            <Text style={styles.bottleMark}>{visual.icon}</Text>
          </View>
        </View>
        <View style={[styles.productCapsule, { transform: [{ rotate: '-32deg' }] }]}>
          <View style={[styles.capsuleHalf, { backgroundColor: '#ffffff' }]} />
          <View style={[styles.capsuleHalf, { backgroundColor: '#80C9BC' }]} />
        </View>
        <ProductImage
          accessibilityLabel={`${product.name} product image`}
          imageUrl={product.image_urls[0]}
          style={styles.catalogProductImage}
        />
        <RegulatoryBadge status={product.regulatory_status} />
      </View>
      <View style={styles.productDetails}>
        <Text style={styles.productDepartment}>{product.department.name.toUpperCase()}</Text>
        <Pressable accessibilityRole="link" onPress={onOpen}>
          <Text numberOfLines={1} style={styles.productName}>{product.name}</Text>
        </Pressable>
        <Text numberOfLines={1} style={styles.productIngredient}>{getProductComposition(product)}</Text>
        <View style={styles.productBottom}>
          <View>
            <Text style={styles.productPack}>{product.pack_size ?? 'Pack details not supplied'}</Text>
            <Text style={styles.productPrice}>{formatPrice(product.mrp)}</Text>
          </View>
          <Pressable
            accessibilityLabel={`Add ${product.name} to cart`}
            accessibilityRole="button"
            disabled={!canAdd}
            onPress={onAdd}
            style={({ pressed }) => [styles.addButton, !canAdd && styles.addButtonDisabled, pressed && styles.pressed]}
          >
            <Text style={styles.addButtonText}>{addLabel}</Text>
          </Pressable>
        </View>
        {prescriptionNote ? <Text style={styles.prescriptionNote}>{prescriptionNote}</Text> : null}
        <Text style={styles.stockNote}>Carewell stock not supplied</Text>
      </View>
    </View>
  );
}

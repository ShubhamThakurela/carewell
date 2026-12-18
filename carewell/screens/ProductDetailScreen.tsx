import { ActivityIndicator, Pressable, ScrollView, Text, View } from 'react-native';
import type { CatalogProductDetail } from '../catalogApi';
import { CatalogTopBar } from '../components/CatalogTopBar';
import { ProductImage } from '../components/ProductImage';
import { RegulatoryBadge } from '../components/RegulatoryBadge';
import { useTheme } from '../ThemeContext';
import { formatPrice, getDepartmentVisual, getProductAvailability, getProductComposition } from '../utils';

type Props = {
  isThemeSaving: boolean;
  product: CatalogProductDetail | null;
  isDesktop: boolean;
  isLoading: boolean;
  error: string;
  quantity: number;
  onBack: () => void;
  onOpenAccount: () => void;
  onOpenBasket: () => void;
  onToggleTheme: () => void;
  onRetry: () => void;
  onAdd: () => void;
};

function InfoRow({ label, value }: { label: string; value: string | number }) {
  const { styles } = useTheme();
  return (
    <View style={styles.detailInfoRow}>
      <Text style={styles.detailInfoLabel}>{label}</Text>
      <Text style={styles.detailInfoValue}>{value}</Text>
    </View>
  );
}

export function ProductDetailScreen({
  isThemeSaving, product, isDesktop, isLoading, error, quantity,
  onBack, onOpenAccount, onOpenBasket, onToggleTheme, onRetry, onAdd,
}: Props) {
  const { styles } = useTheme();

  if (isLoading) {
    return (
      <View style={[styles.page, isDesktop && styles.pageDesktop, styles.detailLoading]}>
        <ActivityIndicator color="#0F9D8A" />
        <Text style={styles.catalogLoadingText}>Loading product details...</Text>
      </View>
    );
  }

  if (error || !product) {
    return (
      <View style={[styles.page, isDesktop && styles.pageDesktop]}>
        <Pressable accessibilityRole="button" onPress={onBack} style={styles.backButton}>
          <Text style={styles.backButtonText}>‹</Text>
          <Text style={styles.backButtonLabel}>Back to products</Text>
        </Pressable>
        <View style={styles.catalogError}>
          <Text style={styles.catalogErrorTitle}>Couldn’t load product details</Text>
          <Text style={styles.catalogErrorText}>{error || 'Product not found.'}</Text>
          <Pressable accessibilityRole="button" onPress={onRetry} style={styles.retryButton}>
            <Text style={styles.retryButtonText}>Try again</Text>
          </Pressable>
        </View>
      </View>
    );
  }

  const visual = getDepartmentVisual(product.department.slug);
  const { outOfStock, priceUnavailable, canAdd } = getProductAvailability(product);
  const addLabel = outOfStock
    ? 'Out of stock'
    : priceUnavailable
      ? 'Price unavailable'
      : quantity
        ? `Added · ${quantity} in basket`
        : 'Add to basket';

  const rxNotice =
    product.regulatory_status === 'Rx'
      ? {
          title: 'Prescription medicine',
          text: 'A valid prescription will be required before checkout. Prescription review is planned for a later phase.',
        }
      : product.regulatory_status === 'Unknown'
        ? {
            title: 'Prescription status not supplied',
            text: 'Confirm prescription requirements with the pharmacy before purchase.',
          }
        : null;

  return (
    <ScrollView contentContainerStyle={styles.scrollContent}>
      <View style={[styles.page, isDesktop && styles.pageDesktop]}>
        <CatalogTopBar
          backLabel="Back to products"
          isThemeSaving={isThemeSaving}
          onBack={onBack}
          onOpenAccount={onOpenAccount}
          onOpenBasket={onOpenBasket}
          onToggleTheme={onToggleTheme}
        />
        <View style={[styles.productDetailLayout, isDesktop && styles.productDetailLayoutDesktop]}>
          <View style={[styles.productDetailArt, { backgroundColor: visual.color }]}>
            <View style={styles.productGlow} />
            <View style={styles.detailBottle}>
              <View style={styles.bottleCap} />
              <View style={styles.detailBottleBand}>
                <Text style={styles.detailBottleMark}>{visual.icon}</Text>
              </View>
            </View>
            <ProductImage
              accessibilityLabel={`${product.name} product image`}
              imageUrl={product.image_urls[0]}
              style={styles.detailProductImage}
            />
            <RegulatoryBadge status={product.regulatory_status} />
          </View>

          <View style={styles.productDetailInfo}>
            <Text style={styles.productDepartment}>{product.department.name.toUpperCase()}</Text>
            <Text style={[styles.detailProductName, isDesktop && styles.detailProductNameDesktop]}>{product.name}</Text>
            <Text style={styles.detailComposition}>{getProductComposition(product)}</Text>
            <Text style={styles.detailProductPrice}>{formatPrice(product.mrp)}</Text>
            <Text style={styles.detailDemoNote}>Reference MRP only; not a live Carewell price</Text>
            <View style={styles.detailTags}>
              {[product.dosage_form, product.pack_size, product.manufacturer].map((tag, index) =>
                tag ? <Text key={`${index}-${tag}`} style={styles.detailTag}>{tag}</Text> : null,
              )}
            </View>
            {rxNotice ? (
              <View style={styles.rxNotice}>
                <Text style={styles.rxNoticeTitle}>{rxNotice.title}</Text>
                <Text style={styles.rxNoticeText}>{rxNotice.text}</Text>
              </View>
            ) : null}
            <Pressable
              accessibilityRole="button"
              disabled={!canAdd}
              onPress={onAdd}
              style={[styles.detailAddButton, !canAdd && styles.addButtonDisabled]}
            >
              <Text style={styles.detailAddButtonText}>{addLabel}</Text>
            </Pressable>
          </View>
        </View>

        <View style={[styles.detailContentGrid, isDesktop && styles.detailContentGridDesktop]}>
          <View style={styles.detailInfoCard}>
            <Text style={styles.sectionEyebrow}>PRODUCT INFORMATION</Text>
            <Text style={styles.detailSectionTitle}>Medicine record</Text>
            <InfoRow label="Generic name" value={product.generic_name ?? 'Not supplied'} />
            <InfoRow label="Manufacturer" value={product.manufacturer ?? 'Not supplied'} />
            <InfoRow label="Country of origin" value={product.manufacturer_origin ?? 'Not supplied'} />
            <InfoRow label="Carewell stock" value="Not included in supplied data" />
          </View>

          <View style={styles.detailInfoCard}>
            <Text style={styles.sectionEyebrow}>SUPPLIED DETAILS</Text>
            <Text style={styles.detailSectionTitle}>Product description</Text>
            <Text style={styles.detailInfoValue}>{product.drug_content ?? 'No product description was supplied.'}</Text>
            <InfoRow label="Source price text" value={product.source_price_text ?? 'Not supplied'} />
            <InfoRow label="Source images" value={product.image_urls.length} />
          </View>
        </View>
      </View>
    </ScrollView>
  );
}

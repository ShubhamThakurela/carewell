import { ActivityIndicator, Pressable, ScrollView, Text, TextInput, View } from 'react-native';
import type { CatalogDepartment, CatalogProduct, RegulatoryStatus } from '../catalogApi';
import { CatalogTopBar } from '../components/CatalogTopBar';
import { FilterGroup } from '../components/FilterGroup';
import { LoadMoreControl } from '../components/LoadMoreControl';
import { ProductCard } from '../components/ProductCard';
import { DOSAGE_FORM_OPTIONS, REGULATORY_OPTIONS } from '../constants';
import { useTheme } from '../ThemeContext';
import type { CartState } from '../utils';

type Props = {
  isThemeSaving: boolean;
  departmentId: string;
  departments: CatalogDepartment[];
  products: CatalogProduct[];
  isDesktop: boolean;
  isCompact: boolean;
  isLoading: boolean;
  hasMore: boolean;
  isLoadingMore: boolean;
  loadMoreError: string;
  error: string;
  search: string;
  dosageForm: string;
  regulatoryStatus: RegulatoryStatus | '';
  cart: CartState;
  onBack: () => void;
  onSearch: (value: string) => void;
  onSelectForm: (value: string) => void;
  onSelectRegulatoryStatus: (value: string) => void;
  onSelectDepartment: (value: string) => void;
  onClear: () => void;
  onRetry: () => void;
  onAdd: (product: CatalogProduct) => void;
  onOpenProduct: (product: CatalogProduct) => void;
  onOpenBasket: () => void;
  onOpenAccount: () => void;
  onToggleTheme: () => void;
  onLoadMore: () => void;
};

function ResultsBody({
  error, isLoading, products, isCompact, isDesktop, cart, onRetry, onClear, onAdd, onOpenProduct,
}: Pick<Props, 'error' | 'isLoading' | 'products' | 'isCompact' | 'isDesktop' | 'cart' | 'onRetry' | 'onClear' | 'onAdd' | 'onOpenProduct'>) {
  const { styles } = useTheme();

  if (error) {
    return (
      <View style={styles.catalogError}>
        <Text style={styles.catalogErrorTitle}>Couldn’t load the catalog</Text>
        <Text style={styles.catalogErrorText}>{error}</Text>
        <Pressable accessibilityRole="button" onPress={onRetry} style={styles.retryButton}>
          <Text style={styles.retryButtonText}>Try again</Text>
        </Pressable>
      </View>
    );
  }
  if (isLoading) {
    return (
      <View style={styles.catalogLoading}>
        <ActivityIndicator color="#0F9D8A" />
        <Text style={styles.catalogLoadingText}>Finding products for you...</Text>
      </View>
    );
  }
  if (!products.length) {
    return (
      <View style={styles.emptySearch}>
        <Text style={styles.emptySearchIcon}>⌕</Text>
        <Text style={styles.emptySearchTitle}>No products found</Text>
        <Text style={styles.emptySearchCopy}>Try another search or remove a filter.</Text>
        <Pressable accessibilityRole="button" onPress={onClear} style={styles.retryButton}>
          <Text style={styles.retryButtonText}>Clear filters</Text>
        </Pressable>
      </View>
    );
  }
  return (
    <View style={[styles.productGrid, isDesktop && styles.productGridDesktop]}>
      {products.map((product) => (
        <ProductCard
          compact={isCompact}
          key={product.id}
          onAdd={() => onAdd(product)}
          onOpen={() => onOpenProduct(product)}
          product={product}
          quantity={cart[product.id]?.quantity ?? 0}
        />
      ))}
    </View>
  );
}

export function CatalogScreen(props: Props) {
  const {
    isThemeSaving, departmentId, departments, products, isDesktop, isLoading, hasMore, isLoadingMore,
    loadMoreError, error, search, dosageForm, regulatoryStatus,
    onBack, onSearch, onSelectForm, onSelectRegulatoryStatus, onSelectDepartment, onClear,
    onOpenBasket, onOpenAccount, onToggleTheme, onLoadMore,
  } = props;
  const { isDarkMode, styles } = useTheme();
  const department = departments.find((item) => item.id === departmentId);

  return (
    <ScrollView contentContainerStyle={styles.scrollContent}>
      <View style={[styles.page, isDesktop && styles.pageDesktop]}>
        <CatalogTopBar
          backLabel="Carewell home"
          isThemeSaving={isThemeSaving}
          onBack={onBack}
          onOpenAccount={onOpenAccount}
          onOpenBasket={onOpenBasket}
          onToggleTheme={onToggleTheme}
        />
        <View style={styles.catalogHeading}>
          <Text style={styles.sectionEyebrow}>{department ? 'SHOP DEPARTMENT' : 'CAREWELL CATALOG'}</Text>
          <Text style={[styles.catalogTitle, isDesktop && styles.catalogTitleDesktop]}>
            {department?.name ?? 'Find your essentials'}
          </Text>
          <Text style={styles.catalogDescription}>
            {department?.description ?? 'Browse medicines by name, category, or generic name.'}
          </Text>
        </View>

        <View style={styles.catalogSearchBox}>
          <Text style={styles.searchIcon}>⌕</Text>
          <TextInput
            accessibilityLabel="Search catalog"
            onChangeText={onSearch}
            placeholder="Search medicines, symptoms, conditions, salts..."
            placeholderTextColor={isDarkMode ? '#A7BAB4' : '#7E928E'}
            style={styles.catalogSearchInput}
            value={search}
          />
          {search ? (
            <Pressable accessibilityLabel="Clear catalog search" onPress={onClear}>
              <Text style={styles.clearSearch}>×</Text>
            </Pressable>
          ) : null}
        </View>

        <View style={[styles.catalogLayout, isDesktop && styles.catalogLayoutDesktop]}>
          <View style={[styles.filtersPanel, isDesktop && styles.filtersPanelDesktop]}>
            <View style={styles.filterHeadingRow}>
              <Text style={styles.filterPanelTitle}>Refine results</Text>
              <Pressable accessibilityRole="button" onPress={onClear}>
                <Text style={styles.clearFilters}>Clear</Text>
              </Pressable>
            </View>
            <FilterGroup label="Product form" onSelect={onSelectForm} options={DOSAGE_FORM_OPTIONS} value={dosageForm} />
            <FilterGroup
              label="Availability type"
              onSelect={onSelectRegulatoryStatus}
              options={REGULATORY_OPTIONS}
              value={regulatoryStatus}
            />
            {departments.length ? (
              <FilterGroup
                label="Disease category"
                onSelect={(value) => onSelectDepartment(departments.find((item) => item.name === value)?.id ?? '')}
                options={['All', ...departments.map((item) => item.name)]}
                value={department?.name ?? ''}
              />
            ) : null}
          </View>

          <View style={styles.catalogResults}>
            <View style={styles.catalogResultsHeader}>
              <View>
                <Text style={styles.catalogResultTitle}>
                  {isLoading ? 'Loading products...' : `Showing ${products.length}${hasMore ? '+' : ''} products`}
                </Text>
                <Text style={styles.catalogResultSub}>Reference data · prices and stock may be incomplete</Text>
              </View>
              <Text style={styles.catalogOrderNote}>
                Blank prescription status is unknown; Carewell stock is not included in this file.
              </Text>
            </View>

            <ResultsBody {...props} />

            {!error && !isLoading && products.length > 0 ? (
              <LoadMoreControl error={loadMoreError} hasMore={hasMore} isLoading={isLoadingMore} onLoadMore={onLoadMore} />
            ) : null}
          </View>
        </View>
      </View>
    </ScrollView>
  );
}

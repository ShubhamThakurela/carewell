import { useEffect, useRef, useState } from 'react';
import { BackHandler, Pressable, Text, View, useWindowDimensions } from 'react-native';
import type { ScrollViewInstance } from 'react-native';
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import { AccountModal } from './AccountModal';
import type { AuthSession } from './authApi';
import { CheckoutModal } from './CheckoutModal';
import { OrdersModal } from './OrdersModal';
import { BackgroundLayer } from './components/BackgroundLayer';
import { InfoModal } from './components/InfoModal';
import { COMPACT_BREAKPOINT, DESKTOP_BREAKPOINT } from './constants';
import { useAccountSession } from './hooks/useAccountSession';
import { useCatalogRoute } from './hooks/useCatalogRoute';
import { useChat } from './hooks/useChat';
import { useDeliveryAddress } from './hooks/useDeliveryAddress';
import { useDisclosure } from './hooks/useDisclosure';
import { useDepartments, useProductCatalog, useProductDetail } from './hooks/useProductCatalog';
import { useThemePreference } from './hooks/useThemePreference';
import type { ThemePreference } from './hooks/useThemePreference';
import { AssistantModal } from './modals/AssistantModal';
import { CartModal } from './modals/CartModal';
import { LocationModal } from './modals/LocationModal';
import { CatalogScreen } from './screens/CatalogScreen';
import { HomeScreen } from './screens/HomeScreen';
import type { HomeSection } from './screens/HomeScreen';
import { ProductDetailScreen } from './screens/ProductDetailScreen';
import { ThemeProvider, useTheme } from './ThemeContext';
import { errorMessage, isRegulatoryStatus } from './utils';

export default function App() {
  const theme = useThemePreference();
  return (
    <SafeAreaProvider>
      <ThemeProvider isDarkMode={theme.isDarkMode}>
        <AppContent theme={theme} />
      </ThemeProvider>
    </SafeAreaProvider>
  );
}

function AppContent({ theme }: { theme: ThemePreference }) {
  const { isDarkMode, styles } = useTheme();
  const { width } = useWindowDimensions();
  const isDesktop = width >= DESKTOP_BREAKPOINT;
  const isCompact = width < COMPACT_BREAKPOINT;

  const route = useCatalogRoute();
  const account = useAccountSession(theme);
  const { cart } = account;
  const departments = useDepartments();
  const catalog = useProductCatalog();
  const detail = useProductDetail(route.currentProductId);
  const address = useDeliveryAddress();
  const chat = useChat();

  const cartModal = useDisclosure();
  const checkoutModal = useDisclosure();
  const ordersModal = useDisclosure();
  const accountModal = useDisclosure();
  const uploadModal = useDisclosure();
  const refillModal = useDisclosure();
  const assistantModal = useDisclosure();
  const [highlightedOrderId, setHighlightedOrderId] = useState<string | null>(null);
  const resumeCheckoutAfterAuthentication = useRef(false);

  const scrollRef = useRef<ScrollViewInstance>(null);
  const sectionOffsets = useRef({ mainGrid: 0, concernsCard: 0 }); // layout data only; no re-render needed

  const estimatedSubtotal = cart.hasUnpricedItems ? 'Unavailable' : `₹${cart.total.toFixed(2)}`;
  const toggleTheme = () => theme.toggleTheme(account.accountToken, account.setAccountUser);

  useEffect(() => {
    const subscription = BackHandler.addEventListener('hardwareBackPress', () => {
      if (route.screen.type === 'product') {
        route.goBack();
        return true;
      }
      if (route.screen.type === 'catalog') {
        route.goHome();
        return true;
      }
      return false;
    });
    return () => subscription.remove();
  }, [route.goBack, route.goHome, route.screen.type]);

  function navigateTo(section: HomeSection) {
    switch (section) {
      case 'home':
        route.goHome();
        scrollRef.current?.scrollTo({ y: 0, animated: true });
        break;
      case 'support':
        cartModal.open();
        break;
      case 'products':
        catalog.resetRefinements();
        route.goCatalog();
        break;
      case 'health':
        scrollRef.current?.scrollTo({
          y: sectionOffsets.current.mainGrid + sectionOffsets.current.concernsCard,
          animated: true,
        });
        break;
    }
  }

  function openCatalog(departmentId = '') {
    catalog.clearFilters();
    catalog.setSelectedDepartment(departmentId);
    route.goCatalog();
  }

  async function continueToCheckout() {
    if (!account.accountToken) {
      resumeCheckoutAfterAuthentication.current = true;
      cartModal.close();
      accountModal.open();
      return;
    }
    if (!cart.items.length) return;

    cart.setError('');
    try {
      await cart.waitForPendingChanges();
      cartModal.close();
      checkoutModal.open();
    } catch (error: unknown) {
      cart.setError(errorMessage(error, 'Unexpected cart error.'));
    }
  }

  function closeAccountModal() {
    resumeCheckoutAfterAuthentication.current = false;
    accountModal.close();
  }

  async function handleAuthenticated(session: AuthSession, mergeId: string) {
    await account.handleAuthenticated(session, mergeId);
    if (!resumeCheckoutAfterAuthentication.current) return;
    resumeCheckoutAfterAuthentication.current = false;
    accountModal.close();
    checkoutModal.open();
  }

  function retryCatalog() {
    departments.retry();
    catalog.retry();
  }

  const isOverlayOpen =
    cartModal.visible
    || checkoutModal.visible
    || ordersModal.visible
    || accountModal.visible
    || uploadModal.visible
    || refillModal.visible
    || assistantModal.visible
    || address.pickerVisible;
  const showFloatingBasket = cart.count > 0 && !isOverlayOpen;

  return (
    <SafeAreaView edges={['top', 'right', 'bottom', 'left']} style={styles.screen}>
      <BackgroundLayer />
      <StatusBar style={isDarkMode ? 'light' : 'dark'} />
      {theme.themeError ? (
        <Text accessibilityRole="alert" style={styles.themeError}>{theme.themeError}</Text>
      ) : null}

      {route.screen.type === 'home' ? (
        <HomeScreen
          accountUser={account.accountUser}
          cartCount={cart.count}
          deliveryAddress={address.deliveryAddress}
          departmentError={departments.error}
          departments={departments.departments}
          departmentsLoading={departments.isLoading}
          isCompact={isCompact}
          isDesktop={isDesktop}
          isRestoringAccount={account.isRestoring}
          isThemeSaving={theme.isThemeSaving}
          onClearSearch={catalog.clearFilters}
          onNavigate={navigateTo}
          onOpenAccount={accountModal.open}
          onOpenAssistant={assistantModal.open}
          onOpenBasket={cartModal.open}
          onOpenDepartment={openCatalog}
          onOpenLocationPicker={address.openPicker}
          onOpenRefill={refillModal.open}
          onOpenUpload={uploadModal.open}
          onRetryDepartments={departments.retry}
          onSearchChange={(text) => {
            catalog.setSearchQuery(text);
            catalog.setSelectedDepartment('');
          }}
          onSectionLayout={(section, y) => {
            sectionOffsets.current[section] = y;
          }}
          onToggleTheme={toggleTheme}
          scrollRef={scrollRef}
          searchQuery={catalog.searchQuery}
          selectedDepartment={catalog.selectedDepartment}
        />
      ) : route.screen.type === 'catalog' ? (
        <CatalogScreen
          cart={cart.byId}
          departmentId={catalog.selectedDepartment}
          departments={departments.departments}
          dosageForm={catalog.dosageForm}
          error={catalog.error || departments.error}
          hasMore={catalog.hasMore}
          isCompact={isCompact}
          isDesktop={isDesktop}
          isLoading={catalog.isLoading || departments.isLoading}
          isLoadingMore={catalog.isLoadingMore}
          isThemeSaving={theme.isThemeSaving}
          loadMoreError={catalog.loadMoreError}
          onAdd={cart.addToCart}
          onBack={route.goHome}
          onClear={catalog.clearFilters}
          onLoadMore={catalog.loadMore}
          onOpenAccount={accountModal.open}
          onOpenBasket={cartModal.open}
          onOpenProduct={(product) => route.openProduct(product.id)}
          onRetry={retryCatalog}
          onSearch={catalog.setSearchQuery}
          onSelectDepartment={catalog.setSelectedDepartment}
          onSelectForm={catalog.setDosageForm}
          onSelectRegulatoryStatus={(value) => catalog.setRegulatoryStatus(isRegulatoryStatus(value) ? value : '')}
          onToggleTheme={toggleTheme}
          products={catalog.products}
          regulatoryStatus={catalog.regulatoryStatus}
          search={catalog.searchQuery}
        />
      ) : (
        <ProductDetailScreen
          error={detail.error}
          isDesktop={isDesktop}
          isLoading={detail.isLoading}
          isThemeSaving={theme.isThemeSaving}
          onAdd={() => {
            if (detail.product) cart.addToCart(detail.product);
          }}
          onBack={route.goBack}
          onOpenAccount={accountModal.open}
          onOpenBasket={cartModal.open}
          onRetry={detail.retry}
          onToggleTheme={toggleTheme}
          product={detail.product}
          quantity={route.currentProductId ? cart.byId[route.currentProductId]?.quantity ?? 0 : 0}
        />
      )}

      {showFloatingBasket ? (
        <Pressable
          accessibilityLabel={`Open basket, ${cart.count} ${cart.count === 1 ? 'item' : 'items'}`}
          accessibilityRole="button"
          onPress={cartModal.open}
          style={({ pressed }) => [styles.floatingBasket, pressed && styles.pressed]}
        >
          <View style={styles.floatingBasketBag}>
            <View style={styles.floatingBasketHandle} />
            <View style={styles.floatingBasketBody}>
              <Text style={styles.floatingBasketPlus}>+</Text>
            </View>
          </View>
          <View style={styles.floatingBasketBadge}>
            <Text style={styles.floatingBasketBadgeText}>{cart.count > 99 ? '99+' : cart.count}</Text>
          </View>
        </Pressable>
      ) : null}
      <Pressable
        accessibilityLabel="Chat with the pharmacy assistant"
        accessibilityRole="button"
        onPress={assistantModal.open}
        style={({ pressed }) => [
          styles.floatingChat,
          showFloatingBasket && styles.floatingChatAboveBasket,
          pressed && styles.pressed,
        ]}
      >
        <Text style={styles.floatingChatIcon}>•••</Text>
        {isDesktop ? <Text style={styles.floatingChatLabel}>Ask our pharmacy team</Text> : null}
      </Pressable>

      <AssistantModal
        error={chat.error}
        input={chat.input}
        isSending={chat.isSending}
        messages={chat.messages}
        onClose={assistantModal.close}
        onInputChange={chat.setInput}
        onSend={chat.send}
        visible={assistantModal.visible}
      />
      <CartModal
        accountUser={account.accountUser}
        error={cart.error}
        isDesktop={isDesktop}
        isSignedIn={Boolean(account.accountToken)}
        items={cart.items}
        onChangeQuantity={cart.changeQuantity}
        onCheckout={continueToCheckout}
        onClose={cartModal.close}
        subtotal={estimatedSubtotal}
        visible={cartModal.visible}
      />
      <InfoModal
        closeLabel="Close information"
        copy="Prescription upload and pharmacist review are part of a later phase. You can shop general OTC items without uploading a prescription."
        icon="↑"
        onClose={uploadModal.close}
        title="Prescription support is on its way"
        visible={uploadModal.visible}
      />
      <InfoModal
        closeLabel="Close refill information"
        copy="Refill suggestions and repeat purchases are planned for a later phase. You can review your pharmacy order requests from your account."
        icon="↻"
        onClose={refillModal.close}
        title="Your regulars, made easier"
        visible={refillModal.visible}
      />
      <LocationModal
        error={address.error}
        isFetching={address.isFetching}
        manualAddress={address.manualAddress}
        onClose={address.closePicker}
        onManualAddressChange={address.setManualAddress}
        onSaveManualAddress={address.saveManualAddress}
        onUseCurrentLocation={address.useCurrentLocation}
        visible={address.pickerVisible}
      />

      <AccountModal
        accessToken={account.accountToken}
        initialError={account.accountError}
        isDarkMode={isDarkMode}
        onAuthenticated={handleAuthenticated}
        onClose={closeAccountModal}
        onProfileUpdated={account.setAccountUser}
        onSignedOut={account.handleSignedOut}
        onViewOrders={() => {
          closeAccountModal();
          ordersModal.open();
        }}
        user={account.accountUser}
        visible={accountModal.visible}
      />
      <CheckoutModal
        accessToken={account.accountToken}
        basketItems={cart.items.map(({ product, quantity }) => ({ id: product.id, name: product.name, quantity }))}
        customerMobile={account.accountUser?.mobile ?? null}
        customerName={account.accountUser?.name ?? null}
        estimatedSubtotal={estimatedSubtotal}
        isDarkMode={isDarkMode}
        onClose={checkoutModal.close}
        onOrderCreated={(order) => {
          cart.clearCart();
          setHighlightedOrderId(order.id);
          checkoutModal.close();
          ordersModal.open();
        }}
        visible={checkoutModal.visible}
      />
      <OrdersModal
        accessToken={account.accountToken}
        highlightedOrderId={highlightedOrderId}
        isDarkMode={isDarkMode}
        onClose={ordersModal.close}
        visible={ordersModal.visible}
      />
    </SafeAreaView>
  );
}

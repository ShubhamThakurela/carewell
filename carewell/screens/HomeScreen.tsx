import { Fragment, useEffect, useState } from 'react';
import type { Ref } from 'react';
import { ActivityIndicator, BackHandler, Pressable, ScrollView, Text, TextInput, View, useWindowDimensions } from 'react-native';
import type { ScrollViewInstance } from 'react-native';
import type { AuthUser } from '../authApi';
import type { CatalogDepartment } from '../catalogApi';
import { AnimatedLogo } from '../components/AnimatedLogo';
import { PillCluster } from '../components/PillCluster';
import { ThemeToggle } from '../components/ThemeToggle';
import { categoryIcons, searchHints } from '../constants';
import { useTheme } from '../ThemeContext';
import { getDepartmentVisual } from '../utils';

export type HomeSection = 'home' | 'products' | 'health' | 'support';

// ---------- static content (was hand-written JSX, repeated 3x each) ----------

const MENU_ITEMS: { section: HomeSection; label: string }[] = [
  { section: 'home', label: 'Home' },
  { section: 'products', label: 'Medicines' },
  { section: 'health', label: 'Health concerns' },
  { section: 'support', label: 'Basket' },
];

const STEPS = [
  { number: '01', title: 'Find what you need', copy: 'Search or browse with ease.' },
  { number: '02', title: 'Choose with confidence', copy: 'Get help from our pharmacy team.' },
  { number: '03', title: 'Get it your way', copy: 'Delivery or convenient pickup.' },
];

const FULFILLMENT = [
  { icon: '↗', iconStyle: 'deliveryIcon', title: 'Home delivery', subtitle: 'Check your pincode at checkout' },
  { icon: '⌂', iconStyle: 'pickupIcon', title: 'Store pickup', subtitle: 'Choose a time that works for you' },
] as const;

const TRUST_ITEMS = [
  { icon: '✓', title: 'Your local pharmacy', copy: 'A familiar team, right here' },
  { icon: '♡', title: 'Human support', copy: 'Talk with our pharmacy team' },
  { icon: '⌂', title: 'Your choice', copy: 'Delivery or store pickup' },
];

// ---------- sections ----------

function LocationBar({ address, onPress }: { address: string; onPress: () => void }) {
  const { styles } = useTheme();
  return (
    <Pressable
      accessibilityLabel={address ? `Delivery address: ${address}` : 'Choose delivery address'}
      accessibilityRole="button"
      onPress={onPress}
      style={styles.locationBar}
    >
      <View style={styles.locationIconWrap}>
        <Text style={styles.locationIcon}>⌖</Text>
      </View>
      <View style={styles.locationCopy}>
        <Text style={styles.locationOverline}>DELIVER TO</Text>
        <Text numberOfLines={1} style={styles.locationAddress}>{address || 'Choose a delivery address'}</Text>
      </View>
      <Text style={styles.locationChevron}>⌄</Text>
    </Pressable>
  );
}

type HeaderProps = {
  isCompact: boolean;
  cartCount: number;
  accountUser: AuthUser | null;
  isRestoringAccount: boolean;
  isThemeSaving: boolean;
  onToggleTheme: () => void;
  onOpenBasket: () => void;
  onOpenAccount: () => void;
  onNavigate: (section: HomeSection) => void;
};

function HomeHeader({
  isCompact, cartCount, accountUser, isRestoringAccount, isThemeSaving,
  onToggleTheme, onOpenBasket, onOpenAccount, onNavigate,
}: HeaderProps) {
  const { styles } = useTheme();
  const [menuExpanded, setMenuExpanded] = useState(false);
  const { width, height } = useWindowDimensions();
  const logoSize = Math.min(isCompact ? 128 : 176, Math.max(88, Math.min(width * 0.38, height * 0.4)));

  useEffect(() => {
    if (!menuExpanded) return undefined;
    const subscription = BackHandler.addEventListener('hardwareBackPress', () => {
      setMenuExpanded(false);
      return true;
    });
    return () => subscription.remove();
  }, [menuExpanded]);

  const navigate = (section: HomeSection) => {
    setMenuExpanded(false);
    onNavigate(section);
  };

  return (
    <>
      <View style={[styles.header, { minHeight: logoSize + 24 }]}>
        <View style={styles.headerBrandGroup}>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={menuExpanded ? 'Close navigation menu' : 'Open navigation menu'}
            accessibilityState={{ expanded: menuExpanded }}
            onPress={() => setMenuExpanded((expanded) => !expanded)}
            style={({ pressed }) => [styles.menuToggle, pressed && styles.menuTogglePressed]}
          >
            <View style={styles.menuIcon}>
              <View style={[styles.menuIconBar, menuExpanded ? styles.menuIconTopOpen : styles.menuIconTop]} />
              <View style={[styles.menuIconBar, styles.menuIconMiddle, menuExpanded && styles.menuIconMiddleOpen]} />
              <View style={[styles.menuIconBar, menuExpanded ? styles.menuIconBottomOpen : styles.menuIconBottom]} />
            </View>
          </Pressable>
        </View>

        <View style={styles.headerBrandCenter}>
          <PillCluster isCompact={isCompact} side="left" />
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Home"
            onPress={() => navigate('home')}
            style={[styles.brand, { width: logoSize + 8, height: logoSize + 8 }]}
          >
            <AnimatedLogo contentFit="contain" style={[styles.brandVideo, { width: logoSize, height: logoSize }]} />
          </Pressable>
          <PillCluster isCompact={isCompact} side="right" />
        </View>

        <View style={styles.headerActions}>
          <ThemeToggle isSaving={isThemeSaving} onToggle={onToggleTheme} />
          <Pressable
            accessibilityLabel={`Open basket, ${cartCount} items`}
            accessibilityRole="button"
            onPress={onOpenBasket}
            style={styles.cartStackButton}
          >
            <View style={styles.cartBagIcon}>
              <View style={styles.cartBagHandle} />
              <View style={styles.cartBagBody}>
                <View style={styles.cartBagStripe} />
              </View>
            </View>
            <Text style={styles.cartStackLabel}>Basket</Text>
            <Text style={styles.cartStackCount}>{cartCount} {cartCount === 1 ? 'item' : 'items'}</Text>
          </Pressable>
          <Pressable
            accessibilityLabel={accountUser ? 'Open account profile' : 'Sign in to Carewell'}
            accessibilityRole="button"
            onPress={onOpenAccount}
            style={styles.profileStack}
          >
            <View style={styles.profileAvatar}>
              <Text style={styles.profileInitials}>{accountUser?.name?.trim().slice(0, 1).toUpperCase() ?? 'CW'}</Text>
            </View>
            <Text numberOfLines={1} style={styles.profileStackLabel}>
              {accountUser?.name ?? (isRestoringAccount ? 'Checking' : 'Sign in')}
            </Text>
            {accountUser?.role ? <Text numberOfLines={1} style={styles.profileSub}>{accountUser.role}</Text> : null}
          </Pressable>
        </View>
      </View>

      {menuExpanded ? (
        <View accessibilityRole="menu" style={styles.menuPanel}>
          {MENU_ITEMS.map(({ section, label }) => (
            <Pressable
              accessibilityRole="menuitem"
              key={section}
              onPress={() => navigate(section)}
              style={styles.menuItem}
            >
              <Text style={styles.menuItemText}>
                {section === 'support' && cartCount ? `Basket (${cartCount})` : label}
              </Text>
            </Pressable>
          ))}
        </View>
      ) : null}
    </>
  );
}

type HeroProps = {
  isDesktop: boolean;
  searchQuery: string;
  onSearchChange: (text: string) => void;
  onClearSearch: () => void;
  onSearchSubmit: () => void;
  onOpenUpload: () => void;
  onOpenAssistant: () => void;
};

function HeroArt({ isDesktop }: { isDesktop: boolean }) {
  const { styles } = useTheme();
  return (
    <View style={[styles.heroArt, isDesktop && styles.heroArtDesktop]}>
      <View style={styles.artOrbLarge} />
      <View style={styles.artOrbSmall} />
      <View style={styles.artSun} />
      <View style={styles.artTag}>
        <Text style={styles.artTagIcon}>✦</Text>
        <View>
          <Text style={styles.artTagTitle}>Care, close to home</Text>
          <Text style={styles.artTagCopy}>A little help goes a long way</Text>
        </View>
      </View>
      <View style={styles.artBottle}>
        <View style={styles.artBottleCap} />
        <View style={styles.artBottleBody}>
          <View style={styles.artBottleStripe}>
            <Text style={styles.artBottlePlus}>+</Text>
          </View>
          <Text style={styles.artBottleLabel}>CAREWELL</Text>
        </View>
      </View>
      <View style={styles.artCapsule}>
        <View style={styles.artCapsuleHalfLight} />
        <View style={styles.artCapsuleHalfTeal} />
      </View>
      <View style={styles.artTabletOne} />
      <View style={styles.artTabletTwo} />
      <View style={styles.artCaption}>
        <View style={styles.artCaptionMark}><Text style={styles.artCaptionPlus}>+</Text></View>
        <Text style={styles.artCaptionText}>A healthier day, at your pace.</Text>
      </View>
    </View>
  );
}

function Hero({ isDesktop, searchQuery, onSearchChange, onClearSearch, onSearchSubmit, onOpenUpload, onOpenAssistant }: HeroProps) {
  const { isDarkMode, styles } = useTheme();
  return (
    <View style={[styles.hero, isDesktop && styles.heroDesktop]}>
      <View style={[styles.heroCopy, isDesktop && styles.heroCopyDesktop]}>
        <View style={styles.neighborhoodPill}>
          <View style={styles.onlineDot} />
          <Text style={styles.neighborhoodText}>YOUR NEIGHBORHOOD PHARMACY</Text>
        </View>
        <Text style={[styles.heroTitle, isDesktop && styles.heroTitleDesktop]}>
          Feel better.{'\n'}We’re right here.
        </Text>
        <Text style={styles.heroDescription}>Everyday essentials and trusted pharmacy care, made easier to find.</Text>

        <View style={styles.searchWrap}>
          <View style={styles.searchBox}>
            <Text style={styles.searchIcon}>⌕</Text>
            <TextInput
              accessibilityLabel="Search by medicine, symptom, condition, or salt"
              onChangeText={onSearchChange}
              onSubmitEditing={onSearchSubmit}
              placeholder="Medicine, symptom, condition, salt..."
              placeholderTextColor={isDarkMode ? '#AABBB6' : '#7E928E'}
              returnKeyType="search"
              style={styles.searchInput}
              value={searchQuery}
            />
            {searchQuery ? (
              <Pressable accessibilityLabel="Clear search" onPress={onClearSearch}>
                <Text style={styles.clearSearch}>×</Text>
              </Pressable>
            ) : null}
            <Pressable
              accessibilityLabel="Show matching products"
              accessibilityRole="button"
              onPress={onSearchSubmit}
              style={styles.searchAction}
            >
              <Text style={styles.searchActionText}>Search</Text>
            </Pressable>
          </View>
          <View style={styles.searchHintRow}>
            {searchHints.map((hint) => <Text key={hint} style={styles.searchHint}>{hint}</Text>)}
          </View>
        </View>

        <View style={styles.heroActions}>
          <Pressable
            accessibilityRole="button"
            onPress={onOpenUpload}
            style={({ pressed }) => [styles.uploadButton, pressed && styles.pressed]}
          >
            <Text style={styles.uploadIcon}>↑</Text>
            <Text style={styles.uploadButtonText}>Upload prescription</Text>
          </Pressable>
          <Pressable accessibilityRole="button" onPress={onOpenAssistant} style={styles.pharmacistButton}>
            <Text style={styles.pharmacistButtonIcon}>◌</Text>
            <Text style={styles.pharmacistButtonText}>Ask our pharmacy team</Text>
          </Pressable>
        </View>
        <Text style={styles.heroFootnote}>Shopping for general medicines? No prescription needed.</Text>
      </View>
      <HeroArt isDesktop={isDesktop} />
    </View>
  );
}

type DepartmentsProps = {
  isDesktop: boolean;
  departments: CatalogDepartment[];
  isLoading: boolean;
  error: string;
  selectedDepartment: string;
  onRetry: () => void;
  onOpenDepartment: (departmentId: string) => void;
};

function DepartmentsSection({ isDesktop, departments, isLoading, error, selectedDepartment, onRetry, onOpenDepartment }: DepartmentsProps) {
  const { styles } = useTheme();
  return (
    <View style={styles.sectionBlock}>
      <View style={styles.sectionHeadingRow}>
        <View>
          <Text style={styles.sectionEyebrow}>A GOOD PLACE TO START</Text>
          <Text style={styles.sectionTitle}>Shop by department</Text>
        </View>
        <Text style={styles.sectionCounter}>{String(departments.length).padStart(2, '0')} DEPARTMENTS</Text>
      </View>
      <View style={[styles.departmentGrid, isDesktop && styles.departmentGridDesktop]}>
        {isLoading ? (
          <View style={styles.catalogLoading}>
            <ActivityIndicator color="#0F9D8A" />
            <Text style={styles.catalogLoadingText}>Loading departments...</Text>
          </View>
        ) : error ? (
          <View style={styles.catalogError}>
            <Text style={styles.catalogErrorTitle}>Couldn’t load departments</Text>
            <Text style={styles.catalogErrorText}>{error}</Text>
            <Pressable accessibilityRole="button" onPress={onRetry} style={styles.retryButton}>
              <Text style={styles.retryButtonText}>Try again</Text>
            </Pressable>
          </View>
        ) : (
          departments.map((department, index) => {
            const visual = getDepartmentVisual(department.slug);
            const selected = selectedDepartment === department.id;
            return (
              <Pressable
                accessibilityRole="button"
                accessibilityState={{ selected }}
                key={department.id}
                onPress={() => onOpenDepartment(department.id)}
                style={[styles.departmentCard, isDesktop && styles.departmentCardDesktop, selected && styles.departmentCardSelected]}
              >
                <View style={[styles.departmentIcon, { backgroundColor: visual.color }]}>
                  <Text style={styles.departmentIconText}>{visual.icon}</Text>
                </View>
                <Text numberOfLines={2} style={styles.departmentName}>{department.name}</Text>
                {index === 0 ? <Text style={styles.departmentCaption}>Everyday essentials</Text> : null}
              </Pressable>
            );
          })
        )}
      </View>
    </View>
  );
}

type ConcernsProps = {
  departments: CatalogDepartment[];
  selectedDepartment: string;
  onOpenDepartment: (departmentId: string) => void;
  onLayoutY: (y: number) => void;
};

function ConcernsCard({ departments, selectedDepartment, onOpenDepartment, onLayoutY }: ConcernsProps) {
  const { styles } = useTheme();
  return (
    <View onLayout={(event) => onLayoutY(event.nativeEvent.layout.y)} style={styles.concernsCard}>
      <View style={styles.concernsHeader}>
        <View>
          <Text style={styles.sectionEyebrow}>FROM YOUR MEDICINE DATA</Text>
          <Text style={styles.sectionTitle}>Browse categories</Text>
        </View>
        <View style={styles.concernsHeart}><Text style={styles.concernsHeartText}>♡</Text></View>
      </View>
      <Text style={styles.concernsIntro}>Find medicines grouped by the categories in your database.</Text>
      <View style={styles.concernsGrid}>
        {departments.map((department, index) => {
          const selected = selectedDepartment === department.id;
          return (
            <Pressable
              accessibilityRole="button"
              accessibilityState={{ selected }}
              key={department.id}
              onPress={() => onOpenDepartment(selected ? '' : department.id)}
              style={[styles.concernItem, selected && styles.concernItemSelected]}
            >
              <View style={[styles.concernIcon, { backgroundColor: getDepartmentVisual(department.slug).color }]}>
                <Text style={styles.concernIconText}>{categoryIcons[index % categoryIcons.length]}</Text>
              </View>
              <Text numberOfLines={2} style={styles.concernName}>{department.name}</Text>
            </Pressable>
          );
        })}
      </View>
      <Text style={styles.concernsFootnote}>Category data is informational; ask a pharmacist for medical advice.</Text>
    </View>
  );
}

function HowCarewellWorks({ isDesktop }: { isDesktop: boolean }) {
  const { styles } = useTheme();
  return (
    <View style={[styles.sectionBlock, styles.howCarewellSection]}>
      <View style={styles.sectionHeadingRow}>
        <View>
          <Text style={styles.sectionEyebrow}>SMALL STEPS, BETTER DAYS</Text>
          <Text style={styles.sectionTitle}>How Carewell works</Text>
        </View>
      </View>
      <View style={[styles.stepsRow, isDesktop && styles.stepsRowDesktop]}>
        {STEPS.map((step, index) => (
          <Fragment key={step.number}>
            {index > 0 ? (
              <View style={[styles.stepConnector, !isDesktop && styles.stepConnectorMobile]}>
                <Text style={styles.stepConnectorText}>{isDesktop ? '→' : '↓'}</Text>
              </View>
            ) : null}
            <View style={[styles.stepCard, isDesktop && styles.stepCardDesktop]}>
              <View style={styles.stepNumber}><Text style={styles.stepNumberText}>{step.number}</Text></View>
              <Text style={styles.stepTitle}>{step.title}</Text>
              <Text style={styles.stepCopy}>{step.copy}</Text>
            </View>
          </Fragment>
        ))}
      </View>
    </View>
  );
}

function SideColumn({ isDesktop, onOpenRefill }: { isDesktop: boolean; onOpenRefill: () => void }) {
  const { styles } = useTheme();
  return (
    <View style={[styles.sideColumn, isDesktop && styles.sideColumnDesktop]}>
      <View style={[styles.fulfillmentCard, isDesktop && styles.fulfillmentCardDesktop]}>
        <Text style={styles.sectionEyebrow}>MADE FOR YOUR DAY</Text>
        <Text style={styles.sectionTitle}>Care that fits your life</Text>
        {FULFILLMENT.map((option, index) => (
          <Fragment key={option.title}>
            {index > 0 ? <View style={styles.fulfillmentDivider} /> : null}
            <View style={styles.fulfillmentOption}>
              <View style={[styles.fulfillmentIcon, styles[option.iconStyle]]}>
                <Text style={styles.fulfillmentIconText}>{option.icon}</Text>
              </View>
              <View style={styles.fulfillmentCopy}>
                <Text style={styles.fulfillmentTitle}>{option.title}</Text>
                <Text style={styles.fulfillmentSubtitle}>{option.subtitle}</Text>
              </View>
            </View>
          </Fragment>
        ))}
      </View>

      <View style={styles.refillCard}>
        <View style={styles.refillIcon}><Text style={styles.refillIconText}>↻</Text></View>
        <View style={styles.refillCopy}>
          <Text style={styles.refillTitle}>Your regular essentials</Text>
          <Text style={styles.refillSubtitle}>A quicker way to shop again.</Text>
        </View>
        <Pressable accessibilityRole="button" onPress={onOpenRefill} style={styles.refillArrow}>
          <Text style={styles.refillArrowText}>→</Text>
        </Pressable>
      </View>
    </View>
  );
}

function TrustStrip({ isDesktop }: { isDesktop: boolean }) {
  const { styles } = useTheme();
  return (
    <View style={[styles.trustStrip, isDesktop && styles.trustStripDesktop]}>
      {TRUST_ITEMS.map((item, index) => (
        <Fragment key={item.title}>
          {index > 0 ? <View style={[styles.trustDivider, isDesktop && styles.trustDividerDesktop]} /> : null}
          <View style={[styles.trustItem, isDesktop && styles.trustItemDesktop]}>
            <View style={styles.trustIcon}><Text style={styles.trustIconText}>{item.icon}</Text></View>
            <View>
              <Text style={styles.trustTitle}>{item.title}</Text>
              <Text style={styles.trustCopy}>{item.copy}</Text>
            </View>
          </View>
        </Fragment>
      ))}
    </View>
  );
}

function Footer() {
  const { styles } = useTheme();
  return (
    <View style={styles.footer}>
      <View style={styles.footerBrand}>
        <View style={styles.footerMark}><Text style={styles.footerPlus}>+</Text></View>
        <Text style={styles.footerName}>Carewell Pharmacy</Text>
      </View>
      <Text style={styles.footerNote}>Here for your health, every day.</Text>
    </View>
  );
}

// ---------- screen ----------

type HomeScreenProps = {
  scrollRef: Ref<ScrollViewInstance>;
  isDesktop: boolean;
  isCompact: boolean;
  deliveryAddress: string;
  cartCount: number;
  accountUser: AuthUser | null;
  isRestoringAccount: boolean;
  isThemeSaving: boolean;
  searchQuery: string;
  departments: CatalogDepartment[];
  departmentsLoading: boolean;
  departmentError: string;
  selectedDepartment: string;
  onOpenLocationPicker: () => void;
  onToggleTheme: () => void;
  onOpenBasket: () => void;
  onOpenAccount: () => void;
  onNavigate: (section: HomeSection) => void;
  onSearchChange: (text: string) => void;
  onClearSearch: () => void;
  onOpenUpload: () => void;
  onOpenAssistant: () => void;
  onOpenRefill: () => void;
  onOpenDepartment: (departmentId: string) => void;
  onRetryDepartments: () => void;
  onSectionLayout: (section: 'mainGrid' | 'concernsCard', y: number) => void;
};

export function HomeScreen(props: HomeScreenProps) {
  const { styles } = useTheme();
  const { isDesktop } = props;

  return (
    <ScrollView ref={props.scrollRef} contentContainerStyle={styles.scrollContent}>
      <View style={[styles.page, isDesktop && styles.pageDesktop]}>
        <LocationBar address={props.deliveryAddress} onPress={props.onOpenLocationPicker} />
        <HomeHeader
          accountUser={props.accountUser}
          cartCount={props.cartCount}
          isCompact={props.isCompact}
          isRestoringAccount={props.isRestoringAccount}
          isThemeSaving={props.isThemeSaving}
          onNavigate={props.onNavigate}
          onOpenAccount={props.onOpenAccount}
          onOpenBasket={props.onOpenBasket}
          onToggleTheme={props.onToggleTheme}
        />
        <Hero
          isDesktop={isDesktop}
          onClearSearch={props.onClearSearch}
          onOpenAssistant={props.onOpenAssistant}
          onOpenUpload={props.onOpenUpload}
          onSearchChange={props.onSearchChange}
          onSearchSubmit={() => props.onNavigate('products')}
          searchQuery={props.searchQuery}
        />

        <View
          onLayout={(event) => props.onSectionLayout('mainGrid', event.nativeEvent.layout.y)}
          style={[styles.mainGrid, isDesktop && styles.mainGridDesktop]}
        >
          <View style={[styles.mainColumn, isDesktop && styles.mainColumnDesktop]}>
            <DepartmentsSection
              departments={props.departments}
              error={props.departmentError}
              isDesktop={isDesktop}
              isLoading={props.departmentsLoading}
              onOpenDepartment={props.onOpenDepartment}
              onRetry={props.onRetryDepartments}
              selectedDepartment={props.selectedDepartment}
            />
            <ConcernsCard
              departments={props.departments}
              onLayoutY={(y) => props.onSectionLayout('concernsCard', y)}
              onOpenDepartment={props.onOpenDepartment}
              selectedDepartment={props.selectedDepartment}
            />
            <HowCarewellWorks isDesktop={isDesktop} />
          </View>
          <SideColumn isDesktop={isDesktop} onOpenRefill={props.onOpenRefill} />
        </View>

        <TrustStrip isDesktop={isDesktop} />
        <Footer />
      </View>
    </ScrollView>
  );
}

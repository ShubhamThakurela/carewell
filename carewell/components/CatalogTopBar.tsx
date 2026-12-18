import { Pressable, Text, View } from 'react-native';
import { useTheme } from '../ThemeContext';
import { ThemeToggle } from './ThemeToggle';

type Props = {
  backLabel: string;
  isThemeSaving: boolean;
  onBack: () => void;
  onOpenAccount: () => void;
  onOpenBasket: () => void;
  onToggleTheme: () => void;
};

/** Shared by the catalog and product-detail screens (it was duplicated in both). */
export function CatalogTopBar({ backLabel, isThemeSaving, onBack, onOpenAccount, onOpenBasket, onToggleTheme }: Props) {
  const { styles } = useTheme();
  return (
    <View style={styles.catalogTopBar}>
      <Pressable accessibilityRole="button" onPress={onBack} style={styles.backButton}>
        <Text style={styles.backButtonText}>‹</Text>
        <Text numberOfLines={1} style={styles.backButtonLabel}>{backLabel}</Text>
      </Pressable>
      <View style={styles.catalogTopActions}>
        <Pressable accessibilityRole="button" onPress={onOpenAccount} style={styles.catalogBasketButton}>
          <Text style={styles.catalogBasketLabel}>Account</Text>
        </Pressable>
        <Pressable accessibilityRole="button" onPress={onOpenBasket} style={styles.catalogBasketButton}>
          <Text style={styles.catalogBasketLabel}>View basket</Text>
        </Pressable>
        <ThemeToggle isSaving={isThemeSaving} onToggle={onToggleTheme} />
      </View>
    </View>
  );
}

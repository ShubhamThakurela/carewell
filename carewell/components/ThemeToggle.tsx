import { Switch, Text, View } from 'react-native';
import { useTheme } from '../ThemeContext';

type Props = { isSaving: boolean; onToggle: () => void };

export function ThemeToggle({ isSaving, onToggle }: Props) {
  const { isDarkMode, styles } = useTheme();
  return (
    <View style={styles.themeControl}>
      <Text style={styles.themeModeLabel}>{isDarkMode ? 'Dark' : 'Light'}</Text>
      <Switch
        accessibilityLabel={`Switch to ${isDarkMode ? 'light' : 'dark'} mode`}
        accessibilityRole="switch"
        accessibilityState={{ checked: isDarkMode, disabled: isSaving }}
        disabled={isSaving}
        ios_backgroundColor="#C7D9D4"
        onValueChange={onToggle}
        thumbColor="#FFFFFF"
        trackColor={{ false: '#C7D9D4', true: '#0F9D8A' }}
        value={isDarkMode}
      />
    </View>
  );
}

import { Text, View } from 'react-native';
import type { RegulatoryStatus } from '../catalogApi';
import { useTheme } from '../ThemeContext';

export function RegulatoryBadge({ status }: { status: RegulatoryStatus }) {
  const { styles } = useTheme();
  const isRx = status === 'Rx';
  return (
    <View style={[styles.kindBadge, isRx && styles.rxBadge]}>
      <Text style={[styles.kindBadgeText, isRx && styles.rxBadgeText]}>{status}</Text>
    </View>
  );
}

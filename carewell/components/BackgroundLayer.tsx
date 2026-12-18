import { View } from 'react-native';
import { useTheme } from '../ThemeContext';
import { AnimatedLogo } from './AnimatedLogo';

export function BackgroundLayer() {
  const { isDarkMode, styles } = useTheme();
  return (
    <View style={styles.backgroundVideoLayer}>
      <AnimatedLogo contentFit="cover" style={styles.backgroundVideo} />
      <View
        style={[
          styles.backgroundVideoTint,
          { backgroundColor: isDarkMode ? 'rgba(12, 17, 22, 0.78)' : 'rgba(255, 255, 255, 0.78)' },
        ]}
      />
    </View>
  );
}

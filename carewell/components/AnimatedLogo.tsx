import { Image as ExpoImage } from 'expo-image';
import type { ComponentProps } from 'react';
import { useTheme } from '../ThemeContext';

const LOGO_LIGHT = require('../assets/animated-logo-transparent.webp');
const LOGO_DARK = require('../assets/animated-logo-transparent-dark.webp');

type Props = {
  contentFit: 'cover' | 'contain';
  style: ComponentProps<typeof ExpoImage>['style'];
};

/** The theme-aware animated logo was copy-pasted three times in App.tsx. */
export function AnimatedLogo({ contentFit, style }: Props) {
  const { isDarkMode } = useTheme();
  return <ExpoImage autoplay contentFit={contentFit} source={isDarkMode ? LOGO_DARK : LOGO_LIGHT} style={style} />;
}

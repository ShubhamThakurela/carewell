import { createContext, useContext, useMemo } from 'react';
import type { ReactNode } from 'react';
import { useAppStyles } from './appStyles';

type AppStyles = ReturnType<typeof useAppStyles>;
type ThemeContextValue = { isDarkMode: boolean; styles: AppStyles };

const ThemeContext = createContext<ThemeContextValue | null>(null);

/** Computes the styles once and shares them, so components no longer need an `isDarkMode` prop. */
export function ThemeProvider({ isDarkMode, children }: { isDarkMode: boolean; children: ReactNode }) {
  const styles = useAppStyles(isDarkMode);
  const value = useMemo(() => ({ isDarkMode, styles }), [isDarkMode, styles]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeContextValue {
  const value = useContext(ThemeContext);
  if (!value) throw new Error('useTheme must be used inside <ThemeProvider>.');
  return value;
}

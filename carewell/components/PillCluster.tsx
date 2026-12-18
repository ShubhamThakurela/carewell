import { View } from 'react-native';
import { useTheme } from '../ThemeContext';

type Pill = { rotate: string; main: string; light: string; desktopOnly?: boolean };

const PINK = { main: '#EF6E91', light: '#FFE7EE' };
const TEAL = { main: '#49B8A7', light: '#DDF5EF' };
const AMBER = { main: '#F3B44E', light: '#FFF0D0' };

// Six near-identical capsule blocks in App.tsx are now just data.
const PILLS: Record<'left' | 'right', Pill[]> = {
  left: [
    { rotate: '-28deg', ...PINK },
    { rotate: '24deg', ...TEAL },
    { rotate: '-12deg', ...AMBER, desktopOnly: true },
  ],
  right: [
    { rotate: '22deg', ...TEAL },
    { rotate: '-25deg', ...PINK },
    { rotate: '12deg', ...AMBER, desktopOnly: true },
  ],
};

type Props = { side: 'left' | 'right'; isCompact: boolean };

export function PillCluster({ side, isCompact }: Props) {
  const { styles } = useTheme();
  const pills = PILLS[side].filter((pill) => !(isCompact && pill.desktopOnly));
  return (
    <View
      style={[
        styles.headerPillCluster,
        side === 'left' ? styles.headerPillClusterLeft : styles.headerPillClusterRight,
        side === 'right' && isCompact && styles.headerPillClusterRightCompact,
      ]}
    >
      {pills.map((pill) => (
        <View
          key={`${side}-${pill.rotate}`}
          style={[styles.headerPillCapsule, isCompact && styles.headerPillCapsuleCompact, { transform: [{ rotate: pill.rotate }] }]}
        >
          <View style={[styles.headerPillHalf, { backgroundColor: pill.main }]} />
          <View style={[styles.headerPillHalf, styles.headerPillSecondHalf, { backgroundColor: pill.light }]} />
        </View>
      ))}
    </View>
  );
}

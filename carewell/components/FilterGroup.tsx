import { Pressable, ScrollView, Text, View } from 'react-native';
import { useTheme } from '../ThemeContext';

type Props = {
  label: string;
  options: string[];
  value: string;
  onSelect: (value: string) => void;
};

export function FilterGroup({ label, options, value, onSelect }: Props) {
  const { styles } = useTheme();
  return (
    <View style={styles.filterGroup}>
      <Text style={styles.filterLabel}>{label}</Text>
      <ScrollView horizontal showsHorizontalScrollIndicator={false}>
        <View style={styles.filterOptions}>
          {options.map((option) => {
            const optionValue = option === 'All' ? '' : option;
            const selected = value === optionValue;
            return (
              <Pressable
                accessibilityRole="button"
                accessibilityState={{ selected }}
                key={option}
                onPress={() => onSelect(optionValue)}
                style={[styles.filterChip, selected && styles.filterChipSelected]}
              >
                <Text style={[styles.filterChipText, selected && styles.filterChipTextSelected]}>{option}</Text>
              </Pressable>
            );
          })}
        </View>
      </ScrollView>
    </View>
  );
}

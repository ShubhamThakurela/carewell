import { ActivityIndicator, Pressable, Text, View } from 'react-native';
import { useTheme } from '../ThemeContext';

type Props = {
  hasMore: boolean;
  isLoading: boolean;
  error: string;
  onLoadMore: () => void;
};

export function LoadMoreControl({ hasMore, isLoading, error, onLoadMore }: Props) {
  const { styles } = useTheme();
  if (!hasMore && !error) return null;
  return (
    <View style={styles.loadMoreContainer}>
      {error ? <Text style={styles.loadMoreError}>{error}</Text> : null}
      <Pressable
        accessibilityRole="button"
        disabled={isLoading}
        onPress={onLoadMore}
        style={({ pressed }) => [
          styles.loadMoreButton,
          isLoading && styles.loadMoreButtonDisabled,
          pressed && styles.pressed,
        ]}
      >
        {isLoading ? (
          <ActivityIndicator color="#0B7C6D" size="small" />
        ) : (
          <Text style={styles.loadMoreButtonText}>{error ? 'Try loading again' : 'Load more products'}</Text>
        )}
      </Pressable>
    </View>
  );
}

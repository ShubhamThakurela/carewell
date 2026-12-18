import { useEffect, useState } from 'react';
import { Image } from 'react-native';
import type { ImageStyle, StyleProp } from 'react-native';

type Props = {
  imageUrl: string | undefined;
  accessibilityLabel: string;
  style: StyleProp<ImageStyle>;
};

export function ProductImage({ imageUrl, accessibilityLabel, style }: Props) {
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    setUnavailable(false);
  }, [imageUrl]);

  if (!imageUrl || unavailable) return null;
  return (
    <Image
      accessibilityLabel={accessibilityLabel}
      onError={() => setUnavailable(true)}
      resizeMode="contain"
      source={{ uri: imageUrl }}
      style={style}
    />
  );
}

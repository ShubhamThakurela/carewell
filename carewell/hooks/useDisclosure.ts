import { useCallback, useState } from 'react';

/** Replaces the repeated `[xVisible, setXVisible] = useState(false)` pairs. */
export function useDisclosure(initial = false) {
  const [visible, setVisible] = useState(initial);
  const open = useCallback(() => setVisible(true), []);
  const close = useCallback(() => setVisible(false), []);
  return { visible, open, close };
}

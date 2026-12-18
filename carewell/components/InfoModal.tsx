import { Modal, Pressable, Text, View } from 'react-native';
import { useTheme } from '../ThemeContext';

type Props = {
  visible: boolean;
  onClose: () => void;
  closeLabel: string;
  icon: string;
  title: string;
  copy: string;
};

/** Replaces the two copy-pasted "prescription upload" and "refill" modals. */
export function InfoModal({ visible, onClose, closeLabel, icon, title, copy }: Props) {
  const { styles } = useTheme();
  return (
    <Modal animationType="fade" onRequestClose={onClose} transparent visible={visible}>
      <View style={styles.modalBackdrop}>
        <View style={styles.infoModal}>
          <Pressable accessibilityLabel={closeLabel} accessibilityRole="button" onPress={onClose} style={styles.infoClose}>
            <Text style={styles.closeButtonText}>×</Text>
          </Pressable>
          <View style={styles.infoIcon}><Text style={styles.infoIconText}>{icon}</Text></View>
          <Text style={styles.infoTitle}>{title}</Text>
          <Text style={styles.infoCopy}>{copy}</Text>
          <Pressable onPress={onClose} style={styles.infoButton}>
            <Text style={styles.infoButtonText}>Continue browsing</Text>
          </Pressable>
        </View>
      </View>
    </Modal>
  );
}

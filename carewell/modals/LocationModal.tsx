import { ActivityIndicator, KeyboardAvoidingView, Modal, Platform, Pressable, Text, TextInput, View } from 'react-native';
import { useTheme } from '../ThemeContext';

type Props = {
  visible: boolean;
  onClose: () => void;
  manualAddress: string;
  onManualAddressChange: (text: string) => void;
  error: string;
  isFetching: boolean;
  onUseCurrentLocation: () => void;
  onSaveManualAddress: () => void;
};

export function LocationModal({
  visible, onClose, manualAddress, onManualAddressChange, error, isFetching, onUseCurrentLocation, onSaveManualAddress,
}: Props) {
  const { isDarkMode, styles } = useTheme();
  return (
    <Modal animationType="fade" onRequestClose={onClose} transparent visible={visible}>
      <View style={styles.modalBackdrop}>
        <KeyboardAvoidingView
          behavior={Platform.OS === 'ios' ? 'padding' : undefined}
          style={[styles.locationModal, isDarkMode && styles.locationModalDark]}
        >
          <View style={styles.locationModalHeader}>
            <Text style={[styles.locationModalTitle, isDarkMode && styles.locationModalTitleDark]}>
              Set delivery location
            </Text>
            <Pressable
              accessibilityLabel="Close delivery location picker"
              accessibilityRole="button"
              onPress={onClose}
              style={styles.closeButton}
            >
              <Text style={[styles.closeButtonText, isDarkMode && styles.locationCloseTextDark]}>×</Text>
            </Pressable>
          </View>
          <Text style={[styles.locationModalCopy, isDarkMode && styles.locationModalCopyDark]}>
            Choose where you would like your order delivered.
          </Text>
          <Pressable
            accessibilityRole="button"
            disabled={isFetching}
            onPress={onUseCurrentLocation}
            style={[styles.locationCurrentButton, isFetching && styles.locationActionDisabled]}
          >
            {isFetching ? (
              <ActivityIndicator color="#FFFFFF" />
            ) : (
              <Text style={styles.locationCurrentButtonText}>⌖  Use current location</Text>
            )}
          </Pressable>
          <Text style={[styles.locationOr, isDarkMode && styles.locationModalCopyDark]}>OR ENTER AN ADDRESS</Text>
          <TextInput
            accessibilityLabel="Delivery address"
            autoCapitalize="words"
            onChangeText={onManualAddressChange}
            onSubmitEditing={onSaveManualAddress}
            placeholder="Street, area, city"
            placeholderTextColor={isDarkMode ? '#8D9A96' : '#879792'}
            returnKeyType="done"
            style={[styles.locationInput, isDarkMode && styles.locationInputDark]}
            value={manualAddress}
          />
          {error ? <Text accessibilityRole="alert" style={styles.locationError}>{error}</Text> : null}
          <Pressable
            accessibilityRole="button"
            disabled={isFetching}
            onPress={onSaveManualAddress}
            style={[styles.locationSaveButton, isFetching && styles.locationActionDisabled]}
          >
            <Text style={styles.locationSaveButtonText}>Save address</Text>
          </Pressable>
        </KeyboardAvoidingView>
      </View>
    </Modal>
  );
}

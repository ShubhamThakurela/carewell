import { ActivityIndicator, KeyboardAvoidingView, Modal, Platform, Pressable, ScrollView, Text, TextInput, View } from 'react-native';
import type { ChatMessage } from '../hooks/useChat';
import { useTheme } from '../ThemeContext';

type Props = {
  visible: boolean;
  onClose: () => void;
  messages: ChatMessage[];
  input: string;
  onInputChange: (text: string) => void;
  isSending: boolean;
  error: string;
  onSend: () => void;
};

export function AssistantModal({ visible, onClose, messages, input, onInputChange, isSending, error, onSend }: Props) {
  const { isDarkMode, styles } = useTheme();
  const sendDisabled = !input.trim() || isSending;

  return (
    <Modal animationType="fade" onRequestClose={onClose} transparent visible={visible}>
      <View style={styles.modalBackdrop}>
        <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={styles.chatModal}>
          <View style={styles.chatHeader}>
            <View style={styles.chatBrand}>
              <View style={styles.chatBrandMark}><Text style={styles.chatBrandPlus}>+</Text></View>
              <View>
                <Text style={styles.chatTitle}>Carewell pharmacy team</Text>
                <Text style={styles.chatSubtitle}>Here to help you find your way</Text>
              </View>
            </View>
            <Pressable accessibilityLabel="Close assistant" accessibilityRole="button" onPress={onClose} style={styles.closeButton}>
              <Text style={styles.closeButtonText}>×</Text>
            </Pressable>
          </View>

          <ScrollView contentContainerStyle={styles.messageList}>
            {messages.map((message) => (
              <View
                key={message.id}
                style={[styles.messageBubble, message.role === 'user' ? styles.userMessage : styles.assistantMessage]}
              >
                <Text style={[styles.messageText, message.role === 'user' && styles.userMessageText]}>
                  {message.content}
                </Text>
              </View>
            ))}
            {isSending ? (
              <View style={[styles.messageBubble, styles.assistantMessage, styles.loadingBubble]}>
                <ActivityIndicator color="#0F9D8A" size="small" />
                <Text style={styles.loadingText}>Thinking...</Text>
              </View>
            ) : null}
            {error ? <Text style={styles.errorText}>{error}</Text> : null}
          </ScrollView>

          <View style={styles.chatDisclaimer}>
            <Text style={styles.chatDisclaimerText}>For medical advice, please consult a doctor.</Text>
          </View>
          <View style={styles.composer}>
            <TextInput
              accessibilityLabel="Message pharmacy assistant"
              editable={!isSending}
              onChangeText={onInputChange}
              onSubmitEditing={onSend}
              placeholder="Ask us a question..."
              placeholderTextColor={isDarkMode ? '#AABBB6' : '#7E928E'}
              returnKeyType="send"
              style={styles.composerInput}
              value={input}
            />
            <Pressable
              accessibilityLabel="Send message"
              accessibilityRole="button"
              disabled={sendDisabled}
              onPress={onSend}
              style={[styles.sendButton, sendDisabled && styles.sendButtonDisabled]}
            >
              <Text style={styles.sendButtonText}>Send</Text>
            </Pressable>
          </View>
        </KeyboardAvoidingView>
      </View>
    </Modal>
  );
}

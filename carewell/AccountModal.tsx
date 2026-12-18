import { useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import {
  ApiRequestError,
  logout,
  requestOtp,
  updateProfile,
  verifyOtp,
} from './authApi';
import type { AuthSession, AuthUser, OtpChallenge } from './authApi';
import { clearAuthToken, saveAuthToken } from './authStorage';

type AccountModalProps = {
  visible: boolean;
  isDarkMode: boolean;
  user: AuthUser | null;
  accessToken: string | null;
  initialError: string;
  onClose: () => void;
  onViewOrders: () => void;
  onAuthenticated: (session: AuthSession, mergeId: string) => Promise<void>;
  onProfileUpdated: (user: AuthUser) => void;
  onSignedOut: () => void;
};

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : 'Unexpected account error.';
}

export function AccountModal({
  visible,
  isDarkMode,
  user,
  accessToken,
  initialError,
  onClose,
  onViewOrders,
  onAuthenticated,
  onProfileUpdated,
  onSignedOut,
}: AccountModalProps) {
  const [mobile, setMobile] = useState('+91 ');
  const [otpChallenge, setOtpChallenge] = useState<OtpChallenge | null>(null);
  const [otp, setOtp] = useState('');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [verifiedSession, setVerifiedSession] = useState<AuthSession | null>(null);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [isBusy, setIsBusy] = useState(false);
  const styles = useMemo(
    () => StyleSheet.create(isDarkMode ? {
      ...styleDefinitions,
      backdrop: { ...styleDefinitions.backdrop, backgroundColor: 'rgba(0, 0, 0, 0.72)' },
      modal: { ...styleDefinitions.modal, backgroundColor: '#1D2927' },
      header: { ...styleDefinitions.header, borderBottomColor: '#35433F' },
      title: { ...styleDefinitions.title, color: '#E7EFEC' },
      closeText: { ...styleDefinitions.closeText, color: '#B8C8C3' },
      intro: { ...styleDefinitions.intro, color: '#AABBB6' },
      label: { ...styleDefinitions.label, color: '#B8C8C3' },
      readOnlyValue: { ...styleDefinitions.readOnlyValue, color: '#E7EFEC' },
      input: {
        ...styleDefinitions.input,
        borderColor: '#42514C',
        color: '#E7EFEC',
        backgroundColor: '#24332F',
      },
      secondaryButtonText: { ...styleDefinitions.secondaryButtonText, color: '#64C9B6' },
      developmentCode: { ...styleDefinitions.developmentCode, color: '#E6ADA2' },
      successMessage: { ...styleDefinitions.successMessage, color: '#64C9B6' },
      footerNote: { ...styleDefinitions.footerNote, color: '#AABBB6' },
    } : styleDefinitions),
    [isDarkMode],
  );

  useEffect(() => {
    if (!visible) return;
    setError(initialError);
    setMessage('');
    if (user) {
      setOtpChallenge(null);
      setOtp('');
      setVerifiedSession(null);
      setName(user.name ?? '');
      setEmail(user.email ?? '');
    }
  }, [visible, user, initialError]);

  const handleRequestOtp = async () => {
    setIsBusy(true);
    setError('');
    setMessage('');
    try {
      const challenge = await requestOtp(mobile);
      setVerifiedSession(null);
      setOtpChallenge(challenge);
      setOtp(challenge.debug_otp);
      setMessage(challenge.message);
    } catch (requestError: unknown) {
      setError(errorMessage(requestError));
    } finally {
      setIsBusy(false);
    }
  };

  const handleVerifyOtp = async () => {
    if (!otpChallenge) return;
    setIsBusy(true);
    setError('');
    try {
      const session = verifiedSession
        ?? await verifyOtp(otpChallenge.challenge_id, mobile, otp.trim());
      setVerifiedSession(session);
      await onAuthenticated(session, otpChallenge.challenge_id);
      await saveAuthToken(session.access_token);
      setOtpChallenge(null);
      setOtp('');
      setVerifiedSession(null);
      setMessage('You are signed in.');
    } catch (verificationError: unknown) {
      setError(errorMessage(verificationError));
    } finally {
      setIsBusy(false);
    }
  };

  const handleProfileSave = async () => {
    if (!accessToken) return;
    setIsBusy(true);
    setError('');
    setMessage('');
    try {
      const updatedUser = await updateProfile(accessToken, {
        name: name.trim() || null,
        email: email.trim() || null,
      });
      onProfileUpdated(updatedUser);
      setMessage('Profile saved.');
    } catch (profileError: unknown) {
      setError(errorMessage(profileError));
    } finally {
      setIsBusy(false);
    }
  };

  const handleSignOut = async () => {
    if (!accessToken) return;
    setIsBusy(true);
    setError('');
    try {
      await logout(accessToken);
      await clearAuthToken();
      onSignedOut();
      setMessage('');
    } catch (logoutError: unknown) {
      if (logoutError instanceof ApiRequestError && logoutError.status === 401) {
        await clearAuthToken();
        onSignedOut();
      } else {
        setError(errorMessage(logoutError));
      }
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <Modal
      animationType="fade"
      onRequestClose={onClose}
      transparent
      visible={visible}
    >
      <View style={styles.backdrop}>
        <ScrollView contentContainerStyle={styles.modalScroll}>
          <View accessibilityViewIsModal style={styles.modal}>
            <View style={styles.header}>
              <View>
                <Text style={styles.eyebrow}>CAREWELL ACCOUNT</Text>
                <Text style={styles.title}>{user ? 'Your profile' : 'Sign in'}</Text>
              </View>
              <Pressable
                accessibilityLabel="Close account"
                accessibilityRole="button"
                onPress={onClose}
                style={styles.closeButton}
              >
                <Text style={styles.closeText}>×</Text>
              </Pressable>
            </View>

            {user ? (
              <View style={styles.content}>
                <Text style={styles.label}>Mobile number</Text>
                <Text style={styles.readOnlyValue}>{user.mobile}</Text>
                <Text style={styles.label}>Account role</Text>
                <Text style={styles.readOnlyValue}>{user.role}</Text>

                <Text style={styles.label}>Name</Text>
                <TextInput
                  accessibilityLabel="Profile name"
                  onChangeText={setName}
                  placeholder="Your name"
                  placeholderTextColor="#8B9D98"
                  style={styles.input}
                  value={name}
                />
                <Text style={styles.label}>Email (optional)</Text>
                <TextInput
                  accessibilityLabel="Profile email"
                  autoCapitalize="none"
                  keyboardType="email-address"
                  onChangeText={setEmail}
                  placeholder="you@example.com"
                  placeholderTextColor="#8B9D98"
                  style={styles.input}
                  value={email}
                />

                <Pressable
                  accessibilityRole="button"
                  disabled={isBusy}
                  onPress={onViewOrders}
                  style={styles.secondaryButton}
                >
                  <Text style={styles.secondaryButtonText}>Order history</Text>
                </Pressable>
                <Pressable
                  accessibilityRole="button"
                  disabled={isBusy}
                  onPress={handleProfileSave}
                  style={[styles.primaryButton, isBusy && styles.disabledButton]}
                >
                  {isBusy ? (
                    <ActivityIndicator color="#FFFFFF" />
                  ) : (
                    <Text style={styles.primaryButtonText}>Save profile</Text>
                  )}
                </Pressable>
                <Pressable
                  accessibilityRole="button"
                  disabled={isBusy}
                  onPress={handleSignOut}
                  style={styles.secondaryButton}
                >
                  <Text style={styles.secondaryButtonText}>Sign out</Text>
                </Pressable>
              </View>
            ) : (
              <View style={styles.content}>
                <Text style={styles.intro}>
                  Sign in with your mobile number. New accounts start with customer access.
                </Text>
                <Text style={styles.label}>Mobile number</Text>
                <TextInput
                  accessibilityLabel="Mobile number"
                  autoComplete="tel"
                  keyboardType="phone-pad"
                  onChangeText={setMobile}
                  placeholder="+91 9876543210"
                  placeholderTextColor="#8B9D98"
                  style={styles.input}
                  value={mobile}
                />
                {otpChallenge ? (
                  <>
                    <Text style={styles.label}>One-time code</Text>
                    <TextInput
                      accessibilityLabel="One-time code"
                      autoComplete="one-time-code"
                      keyboardType="number-pad"
                      maxLength={6}
                      onChangeText={setOtp}
                      placeholder="6-digit code"
                      placeholderTextColor="#8B9D98"
                      style={styles.input}
                      value={otp}
                    />
                    <Text style={styles.developmentCode}>
                      Local development code: {otpChallenge.debug_otp}
                    </Text>
                    <Pressable
                      accessibilityRole="button"
                      disabled={isBusy || otp.trim().length !== 6}
                      onPress={handleVerifyOtp}
                      style={[
                        styles.primaryButton,
                        (isBusy || otp.trim().length !== 6) && styles.disabledButton,
                      ]}
                    >
                      {isBusy ? (
                        <ActivityIndicator color="#FFFFFF" />
                      ) : (
                        <Text style={styles.primaryButtonText}>
                          {verifiedSession ? 'Retry sign in' : 'Verify and sign in'}
                        </Text>
                      )}
                    </Pressable>
                    <Pressable
                      accessibilityRole="button"
                      disabled={isBusy}
                      onPress={handleRequestOtp}
                      style={styles.secondaryButton}
                    >
                      <Text style={styles.secondaryButtonText}>Request a new code</Text>
                    </Pressable>
                  </>
                ) : (
                  <Pressable
                    accessibilityRole="button"
                    disabled={isBusy}
                    onPress={handleRequestOtp}
                    style={[styles.primaryButton, isBusy && styles.disabledButton]}
                  >
                    {isBusy ? (
                      <ActivityIndicator color="#FFFFFF" />
                    ) : (
                      <Text style={styles.primaryButtonText}>Generate development OTP</Text>
                    )}
                  </Pressable>
                )}
              </View>
            )}

            {message ? <Text style={styles.successMessage}>{message}</Text> : null}
            {error ? <Text accessibilityRole="alert" style={styles.errorMessage}>{error}</Text> : null}
            <Text style={styles.footerNote}>
              Development OTP only; no SMS is sent. Never use this sign-in mode in production.
            </Text>
          </View>
        </ScrollView>
      </View>
    </Modal>
  );
}

const styleDefinitions = {
  backdrop: {
    flex: 1,
    justifyContent: 'center',
    backgroundColor: 'rgba(23, 45, 41, 0.42)',
    padding: 18,
  },
  modalScroll: { flexGrow: 1, justifyContent: 'center', alignItems: 'center' },
  modal: {
    width: '100%',
    maxWidth: 450,
    borderRadius: 22,
    backgroundColor: '#FFFFFF',
    overflow: 'hidden',
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: 20,
    borderBottomWidth: 1,
    borderBottomColor: '#E7EFEC',
  },
  eyebrow: { color: '#0F9D8A', fontSize: 9, letterSpacing: 1, fontWeight: '900' },
  title: { color: '#203D38', fontSize: 22, fontWeight: '800', marginTop: 4 },
  closeButton: { width: 36, height: 36, alignItems: 'center', justifyContent: 'center' },
  closeText: { color: '#6E817C', fontSize: 28, lineHeight: 32 },
  content: { padding: 20 },
  intro: { color: '#70857F', fontSize: 12, lineHeight: 18, marginBottom: 8 },
  label: { color: '#58726C', fontSize: 10, fontWeight: '800', marginTop: 12, marginBottom: 6 },
  readOnlyValue: { color: '#203D38', fontSize: 12, fontWeight: '700' },
  input: {
    minHeight: 44,
    borderWidth: 1,
    borderColor: '#D7E6E2',
    borderRadius: 11,
    color: '#203D38',
    fontSize: 13,
    paddingHorizontal: 12,
    backgroundColor: '#FFFFFF',
  },
  primaryButton: {
    minHeight: 44,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: 11,
    backgroundColor: '#0F9D8A',
    paddingHorizontal: 14,
    marginTop: 18,
  },
  primaryButtonText: { color: '#FFFFFF', fontSize: 11, fontWeight: '900' },
  disabledButton: { opacity: 0.6 },
  secondaryButton: { minHeight: 40, alignItems: 'center', justifyContent: 'center', marginTop: 6 },
  secondaryButtonText: { color: '#0B7C6D', fontSize: 10, fontWeight: '800' },
  developmentCode: { color: '#8E655D', fontSize: 10, marginTop: 8 },
  successMessage: { color: '#0B7C6D', fontSize: 10, paddingHorizontal: 20 },
  errorMessage: { color: '#A64235', fontSize: 10, lineHeight: 15, paddingHorizontal: 20, marginTop: 6 },
  footerNote: { color: '#8A9A96', fontSize: 9, lineHeight: 14, padding: 20, paddingTop: 12 },
} as const;

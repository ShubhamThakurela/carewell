import { API_BASE_URL } from './catalogApi';

export type AuthUser = {
  id: string;
  mobile: string;
  name: string | null;
  email: string | null;
  role: 'CUSTOMER' | 'PHARMACIST' | 'STAFF' | 'ADMIN';
  language: 'EN' | 'HI';
  large_text: boolean;
  dark_mode: boolean;
};

export type OtpChallenge = {
  challenge_id: string;
  expires_at: string;
  debug_otp: string;
  message: string;
};

export type AuthSession = {
  access_token: string;
  token_type: 'bearer';
  expires_at: string;
  user: AuthUser;
};

export type ProfileUpdate = Partial<
  Pick<AuthUser, 'name' | 'email' | 'language' | 'large_text' | 'dark_mode'>
>;

export class ApiRequestError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = 'ApiRequestError';
  }
}

async function request<T>(
  path: string,
  options: {
    method?: 'GET' | 'POST' | 'PATCH';
    body?: object;
    token?: string;
  } = {},
): Promise<T> {
  const headers: Record<string, string> = {};
  if (options.body) headers['Content-Type'] = 'application/json';
  if (options.token) headers.Authorization = `Bearer ${options.token}`;

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: options.method ?? 'GET',
    headers,
    body: options.body ? JSON.stringify(options.body) : undefined,
  });
  if (!response.ok) {
    const body = await response.text();
    let message = body || `Account request failed (${response.status}).`;
    if (body) {
      try {
        const parsed: unknown = JSON.parse(body);
        if (
          typeof parsed === 'object'
          && parsed !== null
          && 'detail' in parsed
          && typeof parsed.detail === 'string'
        ) {
          message = parsed.detail;
        }
      } catch {
        message = body;
      }
    }
    throw new ApiRequestError(message, response.status);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function requestOtp(mobile: string): Promise<OtpChallenge> {
  return request('/api/auth/request-otp', {
    method: 'POST',
    body: { mobile },
  });
}

export function verifyOtp(
  challengeId: string,
  mobile: string,
  code: string,
): Promise<AuthSession> {
  return request('/api/auth/verify-otp', {
    method: 'POST',
    body: { challenge_id: challengeId, mobile, code },
  });
}

export function getProfile(token: string): Promise<AuthUser> {
  return request('/api/me', { token });
}

export function updateProfile(token: string, profile: ProfileUpdate): Promise<AuthUser> {
  return request('/api/me', {
    method: 'PATCH',
    body: profile,
    token,
  });
}

export function logout(token: string): Promise<void> {
  return request('/api/auth/logout', {
    method: 'POST',
    token,
  });
}

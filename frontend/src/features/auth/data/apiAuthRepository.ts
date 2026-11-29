import { ApiError, NetworkError, type HttpClient } from '@/shared/api/httpClient';

import type { AuthRepository } from '../application/interfaces';
import { AuthError } from '../domain/errors';
import { isGender, type User } from '../domain/types';

/** The backend's shape (backend/app/api/auth/schemas.py), snake_case as sent over HTTP. */
export type UserDto = {
  id: number;
  email?: string | null;
  first_name?: string | null;
  surname?: string | null;
  gender?: string | null;
  deletes_sign_in?: boolean;
};

export function toUser(dto: UserDto): User {
  return {
    id: dto.id,
    email: dto.email ?? null,
    firstName: dto.first_name ?? null,
    surname: dto.surname ?? null,
    gender: isGender(dto.gender) ? dto.gender : null,
    deletesSignIn: dto.deletes_sign_in === true,
  };
}

/** HTTP failure -> the auth error the app understands. A 503 (Microsoft's keys unreachable) is not a sign-out. */
export function toAuthError(error: unknown): AuthError {
  if (error instanceof AuthError) return error;
  if (error instanceof NetworkError) return new AuthError('network', error.message);
  if (error instanceof ApiError) {
    if (error.status === 401) return new AuthError('session-expired', error.detail);
    return new AuthError('unexpected', error.detail);
  }
  return new AuthError('unexpected', error instanceof Error ? error.message : String(error));
}

/** AuthRepository against the Fatourati backend: GET /auth/me (creates the account the first time) and DELETE. */
export class ApiAuthRepository implements AuthRepository {
  private readonly http: HttpClient;

  constructor(http: HttpClient) {
    this.http = http;
  }

  async currentUser(accessToken: string): Promise<User> {
    try {
      return toUser(await this.http.request<UserDto>('/auth/me', { auth: accessToken }));
    } catch (error) {
      throw toAuthError(error);
    }
  }

  /** Sent with the session's token, so a rejected one is refreshed and tried once more, as any request. */
  async deleteAccount(): Promise<void> {
    try {
      await this.http.request('/auth/me', { method: 'DELETE' });
    } catch (error) {
      throw toAuthError(error);
    }
  }
}

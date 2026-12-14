import { ApiError, NetworkError, type HttpClient } from '@/shared/api/httpClient';

import type { NotificationsRepository } from '../application/notificationsService';
import { NotificationsError, type NotificationList } from '../domain';

type NotificationDto = { id: number; kind: string; title: string; body: string; data: Record<string, unknown> | null; read: boolean; created_at: string };

function toError(error: unknown): NotificationsError {
  if (error instanceof NetworkError) return new NotificationsError('network', error.message);
  if (error instanceof ApiError && error.status >= 400 && error.status < 500 && error.status !== 401) return new NotificationsError('rejected', error.detail);
  if (error instanceof ApiError) return new NotificationsError('unexpected', error.detail);
  return new NotificationsError('unexpected', error instanceof Error ? error.message : String(error));
}

/** NotificationsRepository against GET /notifications, GET /notifications/unread-count and POST /notifications/read-all. */
export class ApiNotificationsRepository implements NotificationsRepository {
  private readonly http: HttpClient;

  constructor(http: HttpClient) {
    this.http = http;
  }

  async list(): Promise<NotificationList> {
    try {
      const dto = await this.http.request<{ items: NotificationDto[]; unread_count: number }>('/notifications');
      return {
        items: dto.items.map((item) => ({
          id: item.id,
          kind: item.kind,
          title: item.title,
          body: item.body,
          data: item.data ?? {},
          read: item.read,
          createdAt: item.created_at,
        })),
        unreadCount: dto.unread_count,
      };
    } catch (error) {
      throw toError(error);
    }
  }

  async unreadCount(): Promise<number> {
    try {
      return (await this.http.request<{ unread_count: number }>('/notifications/unread-count')).unread_count;
    } catch (error) {
      throw toError(error);
    }
  }

  async markRead(id: number): Promise<void> {
    try {
      await this.http.request(`/notifications/${id}/read`, { method: 'POST' });
    } catch (error) {
      throw toError(error);
    }
  }

  async markAllRead(): Promise<void> {
    try {
      await this.http.request('/notifications/read-all', { method: 'POST' });
    } catch (error) {
      throw toError(error);
    }
  }
}

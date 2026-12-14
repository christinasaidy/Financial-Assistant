import { NotificationsError, type NotificationList } from '../domain';

/** What NotificationsService needs from the backend (data/apiNotificationsRepository.ts). Throws NotificationsError. */
export interface NotificationsRepository {
  /** The 50 most recent, newest first. The backend adds subscription reminders that have come due first. */
  list(): Promise<NotificationList>;
  unreadCount(): Promise<number>;
  markAllRead(): Promise<void>;
  /** One notification, when it was tapped. */
  markRead(id: number): Promise<void>;
}

function asNotificationsError(error: unknown): NotificationsError {
  if (error instanceof NotificationsError) return error;
  return new NotificationsError('unexpected', error instanceof Error ? error.message : String(error));
}

/** The Notifications page and the bell's dot (D065). */
export class NotificationsService {
  private readonly repository: NotificationsRepository;

  constructor(repository: NotificationsRepository) {
    this.repository = repository;
  }

  async load(): Promise<NotificationList> {
    try {
      return await this.repository.list();
    } catch (error) {
      throw asNotificationsError(error);
    }
  }

  /** For the dot on the bell; 0 when it cannot be had (the dot is a hint, never an error). */
  async unreadCount(): Promise<number> {
    try {
      return await this.repository.unreadCount();
    } catch {
      return 0;
    }
  }

  /** Tapped: this one counts as read; never an error on screen. */
  async markRead(id: number): Promise<void> {
    try {
      await this.repository.markRead(id);
    } catch {
      // Read marks catch up next time.
    }
  }

  /** Seen: everything on the page counts as read, except a question still to answer (the backend keeps it unread). */
  async markAllRead(): Promise<void> {
    try {
      await this.repository.markAllRead();
    } catch {
      // Read marks catch up next time.
    }
  }
}

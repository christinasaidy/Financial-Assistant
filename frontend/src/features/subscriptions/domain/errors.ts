/** Why subscriptions could not load or save, in terms the screen can act on. The data layer turns HTTP failures into these. */
export type SubscriptionsErrorCode =
  /** The phone could not reach the backend. */
  | 'network'
  /** The backend refused it, with a message it sends ("This payment was already answered"). */
  | 'rejected'
  /** The backend answered with an error, or with something the app cannot read. */
  | 'unexpected';

export class SubscriptionsError extends Error {
  readonly code: SubscriptionsErrorCode;

  constructor(code: SubscriptionsErrorCode, message: string) {
    super(message);
    this.name = 'SubscriptionsError';
    this.code = code;
  }
}

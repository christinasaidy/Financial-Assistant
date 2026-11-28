/** What the screens say when signing in or deleting the account fails. */
import { AuthError } from '../domain/errors';

export const serverMessages = {
  network: "Can't reach Fatourati. Check your connection and try again.",
  unexpected: 'Fatourati could not finish this. Try again in a moment.',
} as const;

/** Null when there is nothing to say: the person closed the page themselves. */
export function messageForError(error: unknown): string | null {
  if (!(error instanceof AuthError)) return serverMessages.unexpected;
  if (error.code === 'cancelled') return null;
  return error.code === 'network' ? serverMessages.network : serverMessages.unexpected;
}

/** "May not be": without an answer, the app cannot know whether the backend got the request. */
export const deleteAccountMessages = {
  network: "Can't reach Fatourati, so your account may not be deleted. Check your connection and try again.",
  unexpected: 'Fatourati could not delete your account. Try again in a moment.',
} as const;

export function messageForDeleteError(error: unknown): string {
  return error instanceof AuthError && error.code === 'network' ? deleteAccountMessages.network : deleteAccountMessages.unexpected;
}

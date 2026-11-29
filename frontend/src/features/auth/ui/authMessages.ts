/** Every sentence the sign-in and create-account screens can show when something needs fixing. */
import { AuthError, type AuthErrorCode } from '../domain/errors';
import {
  MAX_EMAIL_LENGTH,
  MAX_NAME_LENGTH,
  MAX_PASSWORD_LENGTH,
  MIN_PASSWORD_LENGTH,
  type CodeProblem,
  type ConfirmProblem,
  type EmailProblem,
  type FirstNameProblem,
  type GenderProblem,
  type PasswordProblem,
  type SurnameProblem,
} from '../domain/validation';

export type FormProblem =
  | EmailProblem
  | PasswordProblem
  | FirstNameProblem
  | SurnameProblem
  | GenderProblem
  | CodeProblem
  | ConfirmProblem;

export const problemMessages: Record<FormProblem, string> = {
  'email-missing': 'Enter your email.',
  'email-invalid': 'Enter an email like name@example.com.',
  'email-too-long': `Emails can be at most ${MAX_EMAIL_LENGTH} characters.`,
  'password-missing': 'Enter your password.',
  'password-too-short': `Use at least ${MIN_PASSWORD_LENGTH} characters.`,
  'password-too-long': `Use at most ${MAX_PASSWORD_LENGTH} characters.`,
  'first-name-missing': 'Enter your first name.',
  'first-name-too-long': `Use at most ${MAX_NAME_LENGTH} characters.`,
  'first-name-unsavable': 'Your first name has a character that cannot be saved. Remove it and try again.',
  'surname-missing': 'Enter your family name.',
  'surname-too-long': `Use at most ${MAX_NAME_LENGTH} characters.`,
  'surname-unsavable': 'Your family name has a character that cannot be saved. Remove it and try again.',
  'gender-missing': 'Choose Female, Male or Prefer not to say.',
  'code-missing': 'Enter the code from the email.',
  'confirm-missing': 'Enter the password again.',
  'confirm-mismatch': 'The passwords do not match.',
};

/** The hint under the new password, before anything goes wrong. Microsoft asks for a mix, not only length. */
export const passwordHint = `At least ${MIN_PASSWORD_LENGTH} characters, mixing capitals, numbers or symbols`;

type ServerErrorCode = Exclude<AuthErrorCode, 'session-expired' | 'cancelled'>;

export const serverMessages: Record<ServerErrorCode, string> = {
  'invalid-credentials': 'Wrong email or password.',
  'email-taken': 'An account already uses this email.',
  'password-weak': 'Too easy to guess. Mix small and capital letters, numbers and symbols.',
  'password-banned': 'This password is too common. Choose another.',
  'password-refused': 'This password cannot be used. Choose another.',
  'password-reused': 'Choose a password you have not used recently.',
  'password-changed': 'Your password is changed. Sign in to continue.',
  'reset-failed': 'Your password was not changed. Start again.',
  'reset-unconfirmed': 'We could not confirm the change. Try signing in with the new password.',
  'wrong-code': 'That code is not right. Check the email and try again.',
  'code-expired': 'That code has expired. Start again to get a new one.',
  'too-many-attempts': 'Too many tries. Wait a few minutes and try again.',
  'account-created': 'Your account is ready. Sign in to continue.',
  network: "Can't reach Fatourati. Check your connection and try again.",
  unexpected: 'Fatourati could not finish this. Try again in a moment.',
};

/** The field a message belongs under; null puts it above the button, because it is about the whole form. */
export type MessageField = 'email' | 'password' | 'code' | null;

const fields: Partial<Record<ServerErrorCode, MessageField>> = {
  'email-taken': 'email',
  'password-weak': 'password',
  'password-banned': 'password',
  'password-refused': 'password',
  'password-reused': 'password',
  'wrong-code': 'code',
};

export function messageForError(error: unknown): { field: MessageField; message: string } {
  if (!(error instanceof AuthError) || error.code === 'session-expired' || error.code === 'cancelled') {
    return { field: null, message: serverMessages.unexpected };
  }
  return { field: fields[error.code] ?? null, message: serverMessages[error.code] };
}

/** "May not be": without an answer, the app cannot know whether the backend got the request. */
export const deleteAccountMessages = {
  network: "Can't reach Fatourati, so your account may not be deleted. Check your connection and try again.",
  unexpected: 'Fatourati could not delete your account. Try again in a moment.',
} as const;

export function messageForDeleteError(error: unknown): string {
  return error instanceof AuthError && error.code === 'network' ? deleteAccountMessages.network : deleteAccountMessages.unexpected;
}

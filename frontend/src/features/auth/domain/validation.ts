/**
 * The checks the sign-in and create-account forms run before calling Microsoft Entra. The email and name limits
 * are the backend's (backend/app/domain/users/user.py) and the password lengths are Entra's. Entra checks
 * everything itself too, including how strong a password is.
 *
 * The checks return problem codes, not sentences: the words are the screens' job (ui/authMessages.ts).
 */
import { isGender, type Gender } from './types';

/** user.py MAX_EMAIL_LENGTH. */
export const MAX_EMAIL_LENGTH = 254;
/** Entra's shortest and longest password. */
export const MIN_PASSWORD_LENGTH = 8;
export const MAX_PASSWORD_LENGTH = 256;
/** user.py MAX_NAME_LENGTH: first and family names. */
export const MAX_NAME_LENGTH = 50;

/** user.py _EMAIL_PATTERN: something@something.something, no spaces. */
const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export type EmailProblem = 'email-missing' | 'email-invalid' | 'email-too-long';
export type PasswordProblem = 'password-missing' | 'password-too-short' | 'password-too-long';
export type FirstNameProblem = 'first-name-missing' | 'first-name-too-long' | 'first-name-unsavable';
export type SurnameProblem = 'surname-missing' | 'surname-too-long' | 'surname-unsavable';
export type GenderProblem = 'gender-missing';
export type CodeProblem = 'code-missing';
export type ConfirmProblem = 'confirm-missing' | 'confirm-mismatch';

export type SignInForm = { email: string; password: string };
export type SignInProblems = { email?: EmailProblem; password?: 'password-missing' };

export type SignUpForm = {
  firstName: string;
  surname: string;
  email: string;
  password: string;
  confirm: string;
  gender: Gender | null;
};
export type SignUpProblems = {
  firstName?: FirstNameProblem;
  surname?: SurnameProblem;
  email?: EmailProblem;
  password?: PasswordProblem;
  confirm?: ConfirmProblem;
  gender?: GenderProblem;
};

/**
 * Length as Python counts it (code points), so an emoji counts once, as it does on the backend.
 * JavaScript's `.length` would count it twice.
 */
function characters(text: string): number {
  return [...text].length;
}

/** The backend trims and lower-cases the email before checking it (normalize_email). */
export function checkEmail(raw: string): EmailProblem | null {
  const email = raw.trim().toLowerCase();
  if (email.length === 0) return 'email-missing';
  if (characters(email) > MAX_EMAIL_LENGTH) return 'email-too-long';
  if (!EMAIL_PATTERN.test(email)) return 'email-invalid';
  return null;
}

/** Only the length is checked here. The password is never trimmed: spaces are part of it. */
export function checkNewPassword(password: string): PasswordProblem | null {
  if (password.length === 0) return 'password-missing';
  if (characters(password) < MIN_PASSWORD_LENGTH) return 'password-too-short';
  if (characters(password) > MAX_PASSWORD_LENGTH) return 'password-too-long';
  return null;
}

/** Trimmed, then 1 to 50 characters, and no NUL (PostgreSQL cannot store it). */
export function checkFirstName(raw: string): FirstNameProblem | null {
  const problem = nameProblem(raw);
  return problem ? `first-name-${problem}` : null;
}

export function checkSurname(raw: string): SurnameProblem | null {
  const problem = nameProblem(raw);
  return problem ? `surname-${problem}` : null;
}

function nameProblem(raw: string): 'missing' | 'too-long' | 'unsavable' | null {
  const name = raw.trim();
  if (name.length === 0) return 'missing';
  if (characters(name) > MAX_NAME_LENGTH) return 'too-long';
  if (name.includes('\u0000')) return 'unsavable';
  return null;
}

export function checkGender(gender: Gender | null): GenderProblem | null {
  return isGender(gender) ? null : 'gender-missing';
}

/**
 * Sign in only needs something in both fields and an email-shaped email. The password's length is not
 * checked: a wrong password gets the one generic answer, as any other wrong password does.
 */
export function validateSignIn(form: SignInForm): SignInProblems {
  const problems: SignInProblems = {};
  const email = checkEmail(form.email);
  if (email) problems.email = email;
  if (form.password.length === 0) problems.password = 'password-missing';
  return problems;
}

export function validateSignUp(form: SignUpForm): SignUpProblems {
  const problems: SignUpProblems = {};
  const firstName = checkFirstName(form.firstName);
  if (firstName) problems.firstName = firstName;
  const surname = checkSurname(form.surname);
  if (surname) problems.surname = surname;
  const email = checkEmail(form.email);
  if (email) problems.email = email;
  const password = checkNewPassword(form.password);
  if (password) problems.password = password;
  const confirm = checkConfirmation(form.password, form.confirm);
  if (confirm) problems.confirm = confirm;
  const gender = checkGender(form.gender);
  if (gender) problems.gender = gender;
  return problems;
}

export type SignUpTextField = 'firstName' | 'surname' | 'email' | 'password' | 'confirm';
export type SignUpTextProblem = FirstNameProblem | SurnameProblem | EmailProblem | PasswordProblem | ConfirmProblem;

/** One typed field of create account, as validateSignUp checks it (the confirmation needs the password too). */
export function checkSignUpField(field: SignUpTextField, form: SignUpForm): SignUpTextProblem | null {
  switch (field) {
    case 'firstName':
      return checkFirstName(form.firstName);
    case 'surname':
      return checkSurname(form.surname);
    case 'email':
      return checkEmail(form.email);
    case 'password':
      return checkNewPassword(form.password);
    case 'confirm':
      return checkConfirmation(form.password, form.confirm);
  }
}

/** The new password typed a second time, exactly: nothing is trimmed. */
export function checkConfirmation(password: string, confirm: string): ConfirmProblem | null {
  if (confirm.length === 0) return 'confirm-missing';
  return confirm === password ? null : 'confirm-mismatch';
}

/** The code is compared by Microsoft; here it only has to be there. */
export function checkCode(raw: string): CodeProblem | null {
  return raw.trim().length === 0 ? 'code-missing' : null;
}

export function hasProblems(problems: object): boolean {
  return Object.keys(problems).length > 0;
}

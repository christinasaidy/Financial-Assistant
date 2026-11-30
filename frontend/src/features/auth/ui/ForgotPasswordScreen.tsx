import { useRef, useState, type ComponentRef } from 'react';
import { AccessibilityInfo, type TextInput } from 'react-native';

import { TextField } from '@/shared/ui';

import { AuthError, type AuthErrorCode } from '../domain/errors';
import type { PendingCode, VerifiedReset } from '../domain/types';
import { checkCode, checkConfirmation, checkEmail, checkNewPassword } from '../domain/validation';
import { messageForError, problemMessages } from './authMessages';
import { AuthScreenLayout, type SwitchLinkProps } from './AuthScreenLayout';
import { CodeField, NewPasswordField } from './fields';
import { useSession } from './SessionProvider';
import { useSignedOutAgain } from './useSignedOutAgain';

type Step =
  | { name: 'email' }
  | { name: 'code'; pending: PendingCode; resent: boolean }
  | { name: 'password'; reset: VerifiedReset }
  /** Nothing left to do here: the password is changed (or may be), and signing in is next. */
  | { name: 'done' };

/** After these the code cannot be used any more, so the reset starts again from the email. */
const startAgain: readonly AuthErrorCode[] = ['code-expired', 'reset-failed'];
const signInNext: readonly AuthErrorCode[] = ['password-changed', 'reset-unconfirmed'];

/** The same words whether or not an account uses the email: the screen does not tell which emails have one. */
function sentByEmail(email: string, resent: boolean): string {
  return `If an account uses ${email}, we sent it ${resent ? 'a new code' : 'a code'}. It may be in spam.`;
}

const signInLink: SwitchLinkProps ={ question: 'Remembered it?', label: 'Sign in', href: '/sign-in', dismissTo: true };

/**
 * Forgot password (D060), in the sign-in frame: the email, then the code Microsoft Entra emails, then the new
 * password twice, which signs in. Checked when the button is pressed, as on the other two screens.
 */
export function ForgotPasswordScreen() {
  const { startPasswordReset, resendResetCode, verifyResetCode, completePasswordReset } = useSession();
  const [step, setStep] = useState<Step>({ name: 'email' });
  const [email, setEmail] = useState('');
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [confirmError, setConfirmError] = useState<string | null>(null);
  const confirmInput = useRef<ComponentRef<typeof TextInput>>(null);
  /** About the one field the step shows. */
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);

  function ready() {
    submitting.current = false;
    setBusy(false);
  }

  function go(next: Step) {
    setStep(next);
    setCode('');
    setPassword('');
    setConfirm('');
    setFieldError(null);
    setConfirmError(null);
  }

  useSignedOutAgain(() => {
    ready();
    go({ name: 'email' });
    setFormError(null);
  });

  function edit(setValue: (value: string) => void) {
    return (value: string) => {
      setValue(value);
      setFieldError(null);
      setFormError(null);
    };
  }

  function refuse(message: string) {
    setFieldError(message);
    AccessibilityInfo.announceForAccessibility(message);
  }

  function explain(error: unknown) {
    const code = error instanceof AuthError ? error.code : null;
    if (code && startAgain.includes(code)) go({ name: 'email' });
    if (code && signInNext.includes(code)) go({ name: 'done' });
    const { field, message } = messageForError(error);
    if (field) setFieldError(message);
    else setFormError(message);
    AccessibilityInfo.announceForAccessibility(message);
  }

  /** One call at a time. `true` from `work` keeps the screen busy, because it is about to be replaced. */
  async function run(work: () => Promise<boolean | void>) {
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setFormError(null);
    try {
      if (await work()) return;
    } catch (error) {
      explain(error);
    }
    ready();
  }

  const frame = { eyebrow: 'Reset password', formError, busy };

  if (step.name === 'code') {
    const { pending, resent } = step;
    const verify = () => {
      if (submitting.current) return;
      const problem = checkCode(code);
      if (problem) return refuse(problemMessages[problem]);
      void run(async () => go({ name: 'password', reset: await verifyResetCode(pending, code) }));
    };
    const resend = () =>
      void run(async () => {
        go({ name: 'code', pending: await resendResetCode(pending), resent: true });
        AccessibilityInfo.announceForAccessibility('If an account uses this email, we sent it a new code.');
      });
    return (
      <AuthScreenLayout
        {...frame}
        key="code"
        heading="Check your email."
        sentence={sentByEmail(pending.email, resent)}
        submitLabel="Verify"
        onSubmit={verify}
        links={[{ question: 'No email?', label: 'Send a new code', onPress: resend }, signInLink]}
      >
        <CodeField value={code} length={pending.codeLength} onChangeText={edit(setCode)} error={fieldError} onSubmit={verify} />
      </AuthScreenLayout>
    );
  }

  if (step.name === 'password') {
    const { reset } = step;
    const save = () => {
      if (submitting.current) return;
      const problem = checkNewPassword(password);
      const mismatch = checkConfirmation(password, confirm);
      setConfirmError(mismatch ? problemMessages[mismatch] : null);
      if (problem) return refuse(problemMessages[problem]);
      if (mismatch) {
        confirmInput.current?.focus();
        AccessibilityInfo.announceForAccessibility(problemMessages[mismatch]);
        return;
      }
      void run(async () => {
        await completePasswordReset(reset, password);
        // Signed in: this screen is about to be replaced by the tabs, so it stays busy until then.
        return true;
      });
    };
    return (
      <AuthScreenLayout
        {...frame}
        key="password"
        heading="Choose a new password."
        sentence={`For ${reset.email}.`}
        submitLabel="Save password"
        onSubmit={save}
        links={[signInLink]}
      >
        <NewPasswordField
          label="New password"
          value={password}
          onChangeText={edit(setPassword)}
          error={fieldError}
          returnKeyType="next"
          submitBehavior="submit"
          onSubmitEditing={() => confirmInput.current?.focus()}
        />
        <NewPasswordField
          ref={confirmInput}
          label="Confirm password"
          value={confirm}
          onChangeText={(value) => {
            setConfirm(value);
            setConfirmError(null);
            setFormError(null);
          }}
          error={confirmError}
          hint={false}
          returnKeyType="go"
          onSubmitEditing={save}
        />
      </AuthScreenLayout>
    );
  }

  if (step.name === 'done') {
    return (
      <AuthScreenLayout
        {...frame}
        key="done"
        heading="Almost there."
        sentence="Go back and sign in."
        links={[{ ...signInLink, question: 'Ready?' }]}
      />
    );
  }

  const send = () => {
    if (submitting.current) return;
    const problem = checkEmail(email);
    if (problem) return refuse(problemMessages[problem]);
    void run(async () => go({ name: 'code', pending: await startPasswordReset(email), resent: false }));
  };
  return (
    <AuthScreenLayout
      {...frame}
      key="email"
      heading="Forgot your password?"
      sentence="We will email you a code to set a new one."
      submitLabel="Send code"
      onSubmit={send}
      links={[signInLink]}
    >
      <TextField
        label="Email"
        value={email}
        onChangeText={edit(setEmail)}
        error={fieldError}
        placeholder="name@example.com"
        keyboardType="email-address"
        textContentType="username"
        autoComplete="email"
        autoCapitalize="none"
        autoCorrect={false}
        spellCheck={false}
        returnKeyType="go"
        onSubmitEditing={send}
      />
    </AuthScreenLayout>
  );
}

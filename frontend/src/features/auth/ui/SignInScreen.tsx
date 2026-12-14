import { Link } from 'expo-router';
import { useRef, useState, type ComponentRef } from 'react';
import { AccessibilityInfo, Pressable, StyleSheet, type TextInput } from 'react-native';

import { AppText, TextField } from '@/shared/ui';

import { AuthError } from '../domain/errors';
import { checkEmail, hasProblems, validateSignIn } from '../domain/validation';
import { messageForError, problemMessages } from './authMessages';
import { AuthScreenLayout } from './AuthScreenLayout';
import { useSession } from './SessionProvider';
import { useSignedOutAgain } from './useSignedOutAgain';

type Errors = { email: string | null; password: string | null };
const noErrors: Errors = { email: null, password: null };

/**
 * Sign in (design/screens/02-sign-in.png; Continue with Google where the design had Apple, D061), checked by Microsoft Entra.
 * The email is checked when it is left with something typed in it, and from then on at every keystroke (D095); SIGN IN
 * checks both fields. The password's message goes away as soon as it is edited. Once signed in, the session moves to the tabs by
 * itself (app/_layout.tsx).
 */
export function SignInScreen() {
  const { signIn, signInWithGoogle } = useSession();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [errors, setErrors] = useState<Errors>(noErrors);
  const [formError, setFormError] = useState<string | null>(null);
  /** Which button is working. */
  const [working, setWorking] = useState<'password' | 'google' | null>(null);
  const submitting = useRef(false);
  const emailInput = useRef<ComponentRef<typeof TextInput>>(null);
  const passwordInput = useRef<ComponentRef<typeof TextInput>>(null);
  /** The email was left with something typed in it: it is checked at every keystroke from then on (D095). */
  const emailLeft = useRef(false);

  function ready() {
    submitting.current = false;
    setWorking(null);
  }

  useSignedOutAgain(() => {
    ready();
    setPassword('');
  });

  function emailMessage(value: string): string | null {
    const problem = checkEmail(value);
    return problem ? problemMessages[problem] : null;
  }

  function edit(field: keyof Errors, setValue: (value: string) => void) {
    return (value: string) => {
      setValue(value);
      if (field === 'email' && (emailLeft.current || errors.email)) setErrors((current) => ({ ...current, email: emailMessage(value) }));
      else if (errors[field]) setErrors((current) => ({ ...current, [field]: null }));
      if (formError) setFormError(null);
    };
  }

  /** Leaving the email checks it, unless it is empty: an empty field is only flagged by SIGN IN. */
  function leaveEmail() {
    if (email === '') return;
    emailLeft.current = true;
    setErrors((current) => ({ ...current, email: emailMessage(email) }));
  }

  async function submit() {
    if (submitting.current) return;
    const problems = validateSignIn({ email, password });
    const found: Errors = {
      email: problems.email ? problemMessages[problems.email] : null,
      password: problems.password ? problemMessages[problems.password] : null,
    };
    setErrors(found);
    setFormError(null);
    if (hasProblems(problems)) {
      (problems.email ? emailInput : passwordInput).current?.focus();
      AccessibilityInfo.announceForAccessibility((found.email ?? found.password) as string);
      return;
    }

    await run('password', () => signIn(email, password));
  }

  async function google() {
    if (submitting.current) return;
    setErrors(noErrors);
    setFormError(null);
    await run('google', signInWithGoogle);
  }

  async function run(which: 'password' | 'google', work: () => Promise<unknown>) {
    submitting.current = true;
    setWorking(which);
    try {
      await work();
      // Signed in: this screen is about to be replaced by the tabs, so it stays busy until then.
    } catch (error) {
      ready();
      // Closing Google's page needs no explanation.
      if (error instanceof AuthError && error.code === 'cancelled') return;
      const { field, message } = messageForError(error);
      if (field === 'email') setErrors({ ...noErrors, email: message });
      else setFormError(message);
      AccessibilityInfo.announceForAccessibility(message);
    }
  }

  return (
    <AuthScreenLayout
      eyebrow="Sign in"
      heading="Let’s flatten these out."
      sentence="Welcome back. Your receipts are where you left them."
      formError={formError}
      submitLabel="Sign in"
      onSubmit={() => void submit()}
      busy={working === 'password'}
      alternative={{
        label: 'Continue with Google',
        onPress: () => void google(),
        busy: working === 'google',
        disabled: working === 'password',
      }}
      links={[{ question: 'New to Fatourati?', label: 'Create an account', href: '/sign-up' }]}
    >
      <TextField
        ref={emailInput}
        label="Email"
        value={email}
        onChangeText={edit('email', setEmail)}
        onBlur={leaveEmail}
        error={errors.email}
        placeholder="name@example.com"
        keyboardType="email-address"
        textContentType="username"
        autoComplete="email"
        autoCapitalize="none"
        autoCorrect={false}
        spellCheck={false}
        returnKeyType="next"
        submitBehavior="submit"
        onSubmitEditing={() => passwordInput.current?.focus()}
      />
      <TextField
        ref={passwordInput}
        label="Password"
        value={password}
        onChangeText={edit('password', setPassword)}
        error={errors.password}
        password
        labelAction={<ForgotLink />}
        textContentType="password"
        autoComplete="current-password"
        autoCapitalize="none"
        autoCorrect={false}
        spellCheck={false}
        returnKeyType="go"
        onSubmitEditing={() => void submit()}
      />
    </AuthScreenLayout>
  );
}

/** "Forgot?" beside the password's label, as designed (design/reference/02-sign-in.html). */
function ForgotLink() {
  return (
    <Link href="/forgot-password" asChild>
      <Pressable accessibilityRole="link" accessibilityLabel="Forgot password?" hitSlop={8} style={styles.forgot}>
        <AppText size={13} weight={500} color="cobalt">
          Forgot?
        </AppText>
      </Pressable>
    </Link>
  );
}

const styles = StyleSheet.create({
  forgot: { minHeight: 32, justifyContent: 'center' },
});

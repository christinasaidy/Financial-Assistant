import { useRef, useState, type ComponentRef } from 'react';
import { AccessibilityInfo, Keyboard, type TextInput } from 'react-native';

import { TextField } from '@/shared/ui';

import { AuthError } from '../domain/errors';
import type { Gender, PendingCode } from '../domain/types';
import { checkCode, hasProblems, validateSignUp } from '../domain/validation';
import { messageForError, problemMessages } from './authMessages';
import { AuthScreenLayout } from './AuthScreenLayout';
import { CodeField, NewPasswordField } from './fields';
import { GenderChoice } from './GenderChoice';
import { useSession } from './SessionProvider';
import { useSignedOutAgain } from './useSignedOutAgain';

type Field = 'firstName' | 'surname' | 'email' | 'password' | 'confirm' | 'gender';
type Errors = Record<Field, string | null>;
const noErrors: Errors = { firstName: null, surname: null, email: null, password: null, confirm: null, gender: null };
/** Top to bottom, as on screen. */
const fieldOrder: readonly Field[] = ['firstName', 'surname', 'email', 'password', 'confirm', 'gender'];

/**
 * Create account (D040, D041, D056): first name, family name, email, password twice and gender, all required. Checked
 * when CREATE ACCOUNT is pressed, not while typing; a field's message goes away as soon as it is edited. Then
 * Microsoft Entra emails a code, typed on the second step of this same screen. With the right code the account is
 * signed in and the session moves to the tabs by itself.
 */
export function SignUpScreen() {
  const { startSignUp, resendSignUpCode, completeSignUp } = useSession();
  const [firstName, setFirstName] = useState('');
  const [surname, setSurname] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [gender, setGender] = useState<Gender | null>(null);
  const [errors, setErrors] = useState<Errors>(noErrors);
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  /** Set once the code is on its way: the screen then asks for it. */
  const [pending, setPending] = useState<PendingCode | null>(null);
  const [code, setCode] = useState('');
  const [codeError, setCodeError] = useState<string | null>(null);
  const [resent, setResent] = useState(false);
  /** The account was made but signing in failed: all that is left is to sign in. */
  const [created, setCreated] = useState(false);
  const submitting = useRef(false);
  const firstNameInput = useRef<ComponentRef<typeof TextInput>>(null);
  const surnameInput = useRef<ComponentRef<typeof TextInput>>(null);
  const emailInput = useRef<ComponentRef<typeof TextInput>>(null);
  const passwordInput = useRef<ComponentRef<typeof TextInput>>(null);
  const confirmInput = useRef<ComponentRef<typeof TextInput>>(null);

  function ready() {
    submitting.current = false;
    setBusy(false);
  }

  /** Back to the details, keeping what was typed. */
  function leaveCodeStep() {
    setPending(null);
    setCode('');
    setCodeError(null);
    setResent(false);
    setCreated(false);
  }

  useSignedOutAgain(() => {
    ready();
    leaveCodeStep();
    setPassword('');
    setConfirm('');
    setFormError(null);
  });

  function clear(field: Field) {
    if (errors[field]) setErrors((current) => ({ ...current, [field]: null }));
    if (formError) setFormError(null);
  }

  function edit(field: Exclude<Field, 'gender'>, setValue: (value: string) => void) {
    return (value: string) => {
      setValue(value);
      clear(field);
    };
  }

  /** Puts a refusal where it belongs and reads it out. */
  function explain(error: unknown) {
    const { field, message } = messageForError(error);
    if (field === 'email' || field === 'password') {
      leaveCodeStep();
      setErrors({ ...noErrors, [field]: message });
    } else if (field === 'code') setCodeError(message);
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
      if (error instanceof AuthError && error.code === 'code-expired') leaveCodeStep();
      if (error instanceof AuthError && error.code === 'account-created') setCreated(true);
      explain(error);
    }
    ready();
  }

  async function submit() {
    if (submitting.current) return;
    const problems = validateSignUp({ firstName, surname, email, password, confirm, gender });
    const found = { ...noErrors };
    for (const field of fieldOrder) {
      const problem = problems[field];
      if (problem) found[field] = problemMessages[problem];
    }
    setErrors(found);
    setFormError(null);
    // `!gender` is implied by the problems; it is repeated so TypeScript knows gender is set below.
    if (hasProblems(problems) || !gender) {
      // Move to the first field to fix (the keyboard closes if it is the gender) and say what is wrong.
      const first = fieldOrder.find((field) => found[field]) ?? 'gender';
      const inputs = {
        firstName: firstNameInput,
        surname: surnameInput,
        email: emailInput,
        password: passwordInput,
        confirm: confirmInput,
      };
      if (first === 'gender') Keyboard.dismiss();
      else inputs[first].current?.focus();
      AccessibilityInfo.announceForAccessibility(found[first] ?? problemMessages['gender-missing']);
      return;
    }

    await run(async () => {
      setPending(await startSignUp({ firstName, surname, email, password, gender }));
    });
  }

  async function verify(waiting: PendingCode) {
    if (submitting.current) return;
    const problem = checkCode(code);
    if (problem) {
      setCodeError(problemMessages[problem]);
      AccessibilityInfo.announceForAccessibility(problemMessages[problem]);
      return;
    }
    await run(async () => {
      await completeSignUp(waiting, code);
      // Signed in: this screen is about to be replaced by the tabs, so it stays busy until then.
      return true;
    });
  }

  async function resend(waiting: PendingCode) {
    await run(async () => {
      setPending(await resendSignUpCode(waiting));
      setCode('');
      setCodeError(null);
      setResent(true);
      AccessibilityInfo.announceForAccessibility('We sent a new code.');
    });
  }

  const toSignIn = { label: 'Sign in', href: '/sign-in', dismissTo: true } as const;

  if (pending) {
    return (
      <AuthScreenLayout
        key="code"
        eyebrow="Create account"
        heading="Check your email."
        sentence={`${resent ? 'We sent a new code' : 'We sent a code'} to ${pending.email}. It may be in spam.`}
        formError={formError}
        submitLabel="Verify"
        onSubmit={() => void verify(pending)}
        busy={busy}
        links={
          created
            ? [{ question: 'Account ready.', ...toSignIn }]
            : [
                { question: 'No email?', label: 'Send a new code', onPress: () => void resend(pending) },
                {
                  question: 'Wrong address?',
                  label: 'Change your details',
                  onPress: () => {
                    if (submitting.current) return;
                    leaveCodeStep();
                    setFormError(null);
                  },
                },
              ]
        }
      >
        <CodeField
          value={code}
          length={pending.codeLength}
          onChangeText={(value) => {
            setCode(value);
            setCodeError(null);
            setFormError(null);
          }}
          error={codeError}
          onSubmit={() => void verify(pending)}
        />
      </AuthScreenLayout>
    );
  }

  return (
    <AuthScreenLayout
      key="details"
      eyebrow="Create account"
      heading="Start a fresh invoice."
      sentence="Keep every receipt in one place, in dollars and pounds."
      formError={formError}
      submitLabel="Create account"
      onSubmit={() => void submit()}
      busy={busy}
      links={[{ question: 'Already have an account?', ...toSignIn }]}
    >
      <TextField
        ref={firstNameInput}
        label="First name"
        value={firstName}
        onChangeText={edit('firstName', setFirstName)}
        error={errors.firstName}
        textContentType="givenName"
        autoComplete="given-name"
        autoCapitalize="words"
        autoCorrect={false}
        returnKeyType="next"
        submitBehavior="submit"
        onSubmitEditing={() => surnameInput.current?.focus()}
      />
      <TextField
        ref={surnameInput}
        label="Family name"
        value={surname}
        onChangeText={edit('surname', setSurname)}
        error={errors.surname}
        textContentType="familyName"
        autoComplete="family-name"
        autoCapitalize="words"
        autoCorrect={false}
        returnKeyType="next"
        submitBehavior="submit"
        onSubmitEditing={() => emailInput.current?.focus()}
      />
      <TextField
        ref={emailInput}
        label="Email"
        value={email}
        onChangeText={edit('email', setEmail)}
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
      <NewPasswordField
        ref={passwordInput}
        label="Password"
        value={password}
        onChangeText={edit('password', setPassword)}
        error={errors.password}
        returnKeyType="next"
        submitBehavior="submit"
        onSubmitEditing={() => confirmInput.current?.focus()}
      />
      <NewPasswordField
        ref={confirmInput}
        label="Confirm password"
        value={confirm}
        onChangeText={edit('confirm', setConfirm)}
        error={errors.confirm}
        hint={false}
        // Gender is not a text field: with it chosen, the return key creates the account; without, it closes
        // the keyboard so the options can be seen.
        returnKeyType={gender ? 'go' : 'done'}
        onSubmitEditing={() => (gender ? void submit() : Keyboard.dismiss())}
      />
      <GenderChoice
        value={gender}
        onChange={(chosen) => {
          setGender(chosen);
          clear('gender');
        }}
        error={errors.gender}
      />
    </AuthScreenLayout>
  );
}

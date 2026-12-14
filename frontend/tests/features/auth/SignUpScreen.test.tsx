import { fireEvent, screen, testRouter, waitFor } from 'expo-router/testing-library';
import { AccessibilityInfo, Keyboard } from 'react-native';

import type { AuthErrorCode } from '@/features/auth/domain/errors';

import { renderAuthRoutes } from './authRoutes';
import { CODE, maya } from './fakes';

// The first render loads expo-router, which is slow on a cold cache.
jest.setTimeout(30_000);

let announce: jest.SpyInstance;
beforeEach(() => {
  announce = jest.spyOn(AccessibilityInfo, 'announceForAccessibility').mockImplementation(() => undefined);
});
afterEach(() => {
  jest.restoreAllMocks();
});

const rania = { firstName: 'Rania', surname: 'Haddad', email: 'rania@example.com', password: 'Manoushe-2026' };
type Form = typeof rania & { confirm: string };
const HINT = 'At least 8 characters, mixing capitals, numbers or symbols';

async function fill(values: Partial<Form>) {
  const { firstName, surname, email, password } = { ...rania, ...values };
  const confirm = values.confirm ?? password;
  await fireEvent.changeText(screen.getByLabelText('First name'), firstName);
  await fireEvent.changeText(screen.getByLabelText('Family name'), surname);
  await fireEvent.changeText(screen.getByLabelText('Email'), email);
  await fireEvent.changeText(screen.getByLabelText('Password'), password);
  await fireEvent.changeText(screen.getByLabelText('Confirm password'), confirm);
}

async function pressCreate() {
  await fireEvent.press(screen.getByRole('button', { name: 'Create account' }));
}

/** Fills the form and gets as far as the code step. */
async function askForCode(values: Partial<Form> = {}) {
  await fill(values);
  await fireEvent.press(screen.getByRole('radio', { name: 'Female' }));
  await pressCreate();
  await waitFor(() => expect(screen.getByRole('header', { name: 'Check your email.' })).toBeTruthy());
}

async function verify(code: string) {
  await fireEvent.changeText(screen.getByLabelText('Code'), code);
  await fireEvent.press(screen.getByRole('button', { name: 'Verify' }));
}

describe('SignUpScreen', () => {
  it('shows the approved layout with the gender choice and no Apple button', async () => {
    await renderAuthRoutes('/sign-up');
    expect(screen.getByLabelText('Fatourati')).toBeTruthy();
    expect(screen.getByRole('header', { name: 'Start a fresh invoice.' })).toBeTruthy();
    expect(screen.getByText('Keep every receipt in one place, in dollars and pounds.')).toBeTruthy();
    // Shown under the line; VoiceOver reads it as the field's hint instead, so it is not read twice.
    expect(screen.getByText(HINT, { includeHiddenElements: true })).toBeTruthy();
    expect(screen.getAllByRole('radio').map((radio) => radio.props.accessibilityLabel)).toEqual([
      'Female',
      'Male',
      'Prefer not to say',
    ]);
    expect(screen.getByText('Already have an account?')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Sign in' })).toBeTruthy();
    expect(screen.queryByText(/apple/i)).toBeNull();
  });

  it('sets up the fields for the keyboard and a new password', async () => {
    await renderAuthRoutes('/sign-up');
    expect(screen.getByLabelText('First name').props).toMatchObject({
      textContentType: 'givenName',
      autoComplete: 'given-name',
      autoCapitalize: 'words',
      returnKeyType: 'next',
    });
    expect(screen.getByLabelText('Family name').props).toMatchObject({
      textContentType: 'familyName',
      autoComplete: 'family-name',
      autoCapitalize: 'words',
      returnKeyType: 'next',
    });
    expect(screen.getByLabelText('Email').props).toMatchObject({
      keyboardType: 'email-address',
      textContentType: 'username',
      autoCapitalize: 'none',
      returnKeyType: 'next',
    });
    expect(screen.getByLabelText('Password').props).toMatchObject({
      secureTextEntry: true,
      textContentType: 'newPassword',
      autoComplete: 'new-password',
      accessibilityHint: HINT,
      returnKeyType: 'next',
    });
    expect(screen.getByLabelText('Confirm password').props).toMatchObject({
      secureTextEntry: true,
      textContentType: 'newPassword',
      autoComplete: 'new-password',
      returnKeyType: 'done',
    });
  });

  it('asks for the password twice, and for the same one', async () => {
    const { provider } = await renderAuthRoutes('/sign-up');
    await fill({ confirm: '' });
    await fireEvent.press(screen.getByRole('radio', { name: 'Female' }));
    await pressCreate();
    expect(screen.getByText('Enter the password again.')).toBeTruthy();

    await fireEvent.changeText(screen.getByLabelText('Confirm password'), 'Manoushe-2025');
    await pressCreate();
    expect(screen.getByText('The passwords do not match.')).toBeTruthy();
    expect(announce).toHaveBeenCalledWith('The passwords do not match.');
    expect(provider.calls).toEqual([]);

    await fireEvent.changeText(screen.getByLabelText('Confirm password'), rania.password);
    await pressCreate();
    await waitFor(() => expect(screen.getByRole('header', { name: 'Check your email.' })).toBeTruthy());
  });

  it('checks every field when the button is pressed, empty ones included, and does not call Microsoft', async () => {
    const { provider } = await renderAuthRoutes('/sign-up');
    await fill({ firstName: '   ', surname: '', email: 'rania@example', password: 'short' });
    expect(screen.queryByText('Enter your first name.')).toBeNull();

    await pressCreate();
    expect(screen.getByText('Enter your first name.')).toBeTruthy();
    expect(screen.getByText('Enter your family name.')).toBeTruthy();
    expect(screen.getByText('Enter an email like name@example.com.')).toBeTruthy();
    expect(screen.getByText('Use at least 8 characters.')).toBeTruthy();
    // The message takes the hint's place.
    expect(screen.queryByText(HINT, { includeHiddenElements: true })).toBeNull();
    expect(screen.getByText('Choose Female, Male or Prefer not to say.')).toBeTruthy();
    expect(announce).toHaveBeenCalledWith('Enter your first name.');
    expect(provider.calls).toEqual([]);
  });

  it('checks a field when it is left, and from then on at every keystroke (D095)', async () => {
    await renderAuthRoutes('/sign-up');
    const password = screen.getByLabelText('Password');
    await fireEvent.changeText(password, 'short');
    expect(screen.queryByText('Use at least 8 characters.')).toBeNull();
    await fireEvent(password, 'blur');
    expect(screen.getByText('Use at least 8 characters.')).toBeTruthy();
    expect(screen.queryByText(HINT, { includeHiddenElements: true })).toBeNull();
    await fireEvent.changeText(password, rania.password);
    expect(screen.queryByText('Use at least 8 characters.')).toBeNull();
    expect(screen.getByText(HINT, { includeHiddenElements: true })).toBeTruthy(); // the rules come back
    await fireEvent.changeText(password, 'short');
    expect(screen.getByText('Use at least 8 characters.')).toBeTruthy();

    const email = screen.getByLabelText('Email');
    await fireEvent.changeText(email, 'rania@example');
    await fireEvent(email, 'blur');
    expect(screen.getByText('Enter an email like name@example.com.')).toBeTruthy();
    await fireEvent.changeText(email, rania.email);
    expect(screen.queryByText('Enter an email like name@example.com.')).toBeNull();
  });

  it('tells as soon as the confirmation stops or starts matching the password (D095)', async () => {
    await renderAuthRoutes('/sign-up');
    await fireEvent.changeText(screen.getByLabelText('Password'), rania.password);
    const confirm = screen.getByLabelText('Confirm password');
    await fireEvent.changeText(confirm, 'Manoushe-2025');
    await fireEvent(confirm, 'blur');
    expect(screen.getByText('The passwords do not match.')).toBeTruthy();
    await fireEvent.changeText(confirm, rania.password);
    expect(screen.queryByText('The passwords do not match.')).toBeNull();
    await fireEvent.changeText(screen.getByLabelText('Password'), 'Manoushe-2027'); // the password changed under it
    expect(screen.getByText('The passwords do not match.')).toBeTruthy();
  });

  it('says nothing when an empty field is left', async () => {
    await renderAuthRoutes('/sign-up');
    await fireEvent(screen.getByLabelText('First name'), 'blur');
    await fireEvent(screen.getByLabelText('Email'), 'blur');
    expect(screen.queryByText('Enter your first name.')).toBeNull();
    expect(screen.queryByText('Enter your email.')).toBeNull();
  });

  it('asks only for the gender when everything else is right, and closes the keyboard to show it', async () => {
    const dismiss = jest.spyOn(Keyboard, 'dismiss');
    const { provider } = await renderAuthRoutes('/sign-up');
    await fill(rania);
    await pressCreate();
    expect(screen.getByText('Choose Female, Male or Prefer not to say.')).toBeTruthy();
    expect(dismiss).toHaveBeenCalled();
    expect(provider.calls).toEqual([]);

    await fireEvent.press(screen.getByRole('radio', { name: 'Prefer not to say' }));
    expect(screen.queryByText('Choose Female, Male or Prefer not to say.')).toBeNull();
  });

  it('emails a code, and the code creates the account and signs in', async () => {
    const { router, provider } = await renderAuthRoutes('/sign-up');
    await askForCode({ firstName: '  Rania ', email: ' Rania@Example.com' });
    expect(screen.getByText('We sent a code to rania@example.com. It may be in spam.')).toBeTruthy();
    expect(screen.getByLabelText('Code').props).toMatchObject({
      keyboardType: 'number-pad',
      textContentType: 'oneTimeCode',
      maxLength: 8,
    });
    expect(provider.accounts.has(rania.email)).toBe(false);

    await verify(` ${CODE} `);
    await waitFor(() => expect(screen.getByText('Signed in as Maya')).toBeTruthy());
    expect(router.getPathname()).toBe('/home');
    expect(provider.calls).toEqual([`signUp ${rania.email}`, `finish sign-up-1 ${CODE}`]);
    expect(provider.accounts.get(rania.email)).toMatchObject({ firstName: 'Rania', surname: 'Haddad', gender: 'female' });
  });

  it('asks for the code when it is empty, and says when it is wrong', async () => {
    const { provider } = await renderAuthRoutes('/sign-up');
    await askForCode();
    await fireEvent.press(screen.getByRole('button', { name: 'Verify' }));
    expect(screen.getByText('Enter the code from the email.')).toBeTruthy();
    expect(provider.calls).toHaveLength(1);

    await verify('00000000');
    expect(await screen.findByText('That code is not right. Check the email and try again.')).toBeTruthy();
    await verify(CODE);
    await waitFor(() => expect(screen.getByText('Signed in as Maya')).toBeTruthy());
  });

  it('sends a new code and uses it from then on', async () => {
    const { provider } = await renderAuthRoutes('/sign-up');
    await askForCode();
    await fireEvent.press(screen.getByRole('link', { name: 'Send a new code' }));
    expect(await screen.findByText('We sent a new code to rania@example.com. It may be in spam.')).toBeTruthy();
    await verify(CODE);
    await waitFor(() => expect(screen.getByText('Signed in as Maya')).toBeTruthy());
    expect(provider.calls).toContain(`finish sign-up-2 ${CODE}`);
  });

  it('goes back to the details, keeping what was typed', async () => {
    await renderAuthRoutes('/sign-up');
    await askForCode();
    await fireEvent.press(screen.getByRole('link', { name: 'Change your details' }));
    expect(screen.getByLabelText('First name').props.value).toBe('Rania');
    expect(screen.getByLabelText('Email').props.value).toBe(rania.email);
  });

  it('starts again when the code has expired', async () => {
    const { provider } = await renderAuthRoutes('/sign-up');
    await askForCode();
    provider.finishFails = 'code-expired';
    await verify(CODE);
    expect(await screen.findByText('That code has expired. Start again to get a new one.')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Create account' })).toBeTruthy();
  });

  it('sends them to sign in when the account was made but signing in failed', async () => {
    const { router, provider } = await renderAuthRoutes('/sign-up');
    await askForCode();
    provider.finishFails = 'account-created';
    await verify(CODE);
    expect(await screen.findByText('Your account is ready. Sign in to continue.')).toBeTruthy();
    expect(screen.queryByRole('link', { name: 'Send a new code' })).toBeNull();
    await fireEvent.press(screen.getByRole('link', { name: 'Sign in' }));
    await waitFor(() => expect(router.getPathname()).toBe('/sign-in'));
  });

  it('says under the email when an account already uses it', async () => {
    await renderAuthRoutes('/sign-up');
    await fill({ email: maya.email });
    await fireEvent.press(screen.getByRole('radio', { name: 'Female' }));
    await pressCreate();
    expect(await screen.findByText('An account already uses this email.')).toBeTruthy();
    expect(screen.getByLabelText('Email').props.accessibilityHint).toBe('An account already uses this email.');
    expect(announce).toHaveBeenCalledWith('An account already uses this email.');
    expect(screen.getByRole('button', { name: 'Create account' }).props.accessibilityState).toMatchObject({
      busy: false,
    });
  });

  it.each<[AuthErrorCode, string]>([
    ['password-weak', 'Too easy to guess. Mix small and capital letters, numbers and symbols.'],
    ['password-banned', 'This password is too common. Choose another.'],
    ['network', "Can't reach Fatourati. Check your connection and try again."],
    ['unexpected', 'Fatourati could not finish this. Try again in a moment.'],
  ])('explains a %s failure', async (code, message) => {
    const { provider } = await renderAuthRoutes('/sign-up');
    provider.signUpFails = code;
    await fill(rania);
    await fireEvent.press(screen.getByRole('radio', { name: 'Male' }));
    await pressCreate();
    expect(await screen.findByText(message)).toBeTruthy();
    expect(announce).toHaveBeenCalledWith(message);
  });

  it('goes back to sign in from the link, without stacking another sign in', async () => {
    const { router } = await renderAuthRoutes('/sign-in');
    await fireEvent.press(screen.getByRole('link', { name: 'Create an account' }));
    await waitFor(() => expect(router.getPathname()).toBe('/sign-up'));
    expect(testRouter.canGoBack()).toBe(true);

    await fireEvent.press(screen.getByRole('link', { name: 'Sign in' }));
    await waitFor(() => expect(router.getPathname()).toBe('/sign-in'));
    expect(testRouter.canGoBack()).toBe(false);
  });

  it('replaces itself with sign in when it was opened directly', async () => {
    const { router } = await renderAuthRoutes('/sign-up');
    await fireEvent.press(screen.getByRole('link', { name: 'Sign in' }));
    await waitFor(() => expect(router.getPathname()).toBe('/sign-in'));
    expect(screen.getByRole('header', { name: 'Let’s flatten these out.' })).toBeTruthy();
  });
});

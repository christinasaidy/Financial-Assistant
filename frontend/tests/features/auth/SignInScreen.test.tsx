import { act, fireEvent, renderRouter, screen, waitFor } from 'expo-router/testing-library';
import { AccessibilityInfo, StyleSheet } from 'react-native';

import { AuthService } from '@/features/auth/application/authService';
import { type AuthErrorCode } from '@/features/auth/domain/errors';
import { SessionProvider } from '@/features/auth/ui/SessionProvider';
import { SignInScreen } from '@/features/auth/ui/SignInScreen';
import { colors } from '@/shared/theme';

import { renderAuthRoutes } from './authRoutes';
import { FakeAuthRepository, FakeIdentityProvider, FakeTokenStore, maya } from './fakes';

// The first render loads expo-router, which is slow on a cold cache.
jest.setTimeout(30_000);

let announce: jest.SpyInstance;
beforeEach(() => {
  announce = jest.spyOn(AccessibilityInfo, 'announceForAccessibility').mockImplementation(() => undefined);
});
afterEach(() => {
  jest.restoreAllMocks();
});

function flat(style: unknown) {
  return StyleSheet.flatten(style as never) as Record<string, unknown>;
}

async function fill(email: string, password: string) {
  await fireEvent.changeText(screen.getByLabelText('Email'), email);
  await fireEvent.changeText(screen.getByLabelText('Password'), password);
}

async function pressSignIn() {
  await fireEvent.press(screen.getByRole('button', { name: 'Sign in' }));
}

describe('SignInScreen', () => {
  it('shows the approved layout: wordmark, title, sentence, two fields, the button and the link', async () => {
    await renderAuthRoutes('/sign-in');
    expect(screen.getByLabelText('Fatourati')).toBeTruthy();
    // The eyebrow and the button both read "Sign in".
    expect(screen.getAllByText('Sign in')).toHaveLength(2);
    expect(screen.getByRole('header', { name: 'Let’s flatten these out.' })).toBeTruthy();
    expect(screen.getByText('Welcome back. Your receipts are where you left them.')).toBeTruthy();
    expect(screen.getByText('New to Fatourati?')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Create an account' })).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Forgot password?' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Continue with Google' })).toBeTruthy();
    // Not offered (D059).
    expect(screen.queryByText(/apple/i)).toBeNull();
  });

  it('draws Home’s wordmark and slips like Home’s rows, the category words in their inks (D089)', async () => {
    await renderAuthRoutes('/sign-in');
    expect(screen.getByTestId('wordmark')).toBeTruthy();
    expect(screen.getAllByTestId('logo', { includeHiddenElements: true })).toHaveLength(1);
    expect(screen.queryByText('فاتورتي')).toBeNull();
    expect(screen.getAllByTestId('receipt-slip', { includeHiddenElements: true })).toHaveLength(4);
    const ink = (text: string) => flat(screen.getByText(text, { includeHiddenElements: true }).props.style).color;
    expect(screen.getByText('Spinneys', { includeHiddenElements: true })).toBeTruthy();
    expect(ink('Dining')).toBe(colors.inkDining);
    expect(ink('Over budget')).toBe(colors.redText);
  });

  it('sets up the fields for the keyboard and password autofill', async () => {
    await renderAuthRoutes('/sign-in');
    expect(screen.getByLabelText('Email').props).toMatchObject({
      keyboardType: 'email-address',
      textContentType: 'username',
      autoComplete: 'email',
      autoCapitalize: 'none',
      autoCorrect: false,
      returnKeyType: 'next',
      placeholder: 'name@example.com',
    });
    expect(screen.getByLabelText('Password').props).toMatchObject({
      secureTextEntry: true,
      textContentType: 'password',
      autoComplete: 'current-password',
      returnKeyType: 'go',
    });
  });

  it('shows and hides the password', async () => {
    await renderAuthRoutes('/sign-in');
    await fireEvent.press(screen.getByRole('button', { name: 'Show password' }));
    expect(screen.getByLabelText('Password').props.secureTextEntry).toBe(false);
    await fireEvent.press(screen.getByRole('button', { name: 'Hide password' }));
    expect(screen.getByLabelText('Password').props.secureTextEntry).toBe(true);
  });

  it('does not check a field while it is first typed, and checks both when the button is pressed', async () => {
    const { provider } = await renderAuthRoutes('/sign-in');
    await fireEvent.changeText(screen.getByLabelText('Email'), 'maya');
    expect(screen.queryByText('Enter an email like name@example.com.')).toBeNull();

    await pressSignIn();
    expect(screen.getByText('Enter an email like name@example.com.')).toBeTruthy();
    expect(screen.getByText('Enter your password.')).toBeTruthy();
    expect(flat(screen.getByText('Enter your password.').props.style).color).toBe(colors.redText);
    expect(announce).toHaveBeenCalledWith('Enter an email like name@example.com.');
    expect(provider.calls).toEqual([]);
  });

  it('asks for the email when it is empty', async () => {
    await renderAuthRoutes('/sign-in');
    await pressSignIn();
    expect(screen.getByText('Enter your email.')).toBeTruthy();
  });

  it('re-checks a flagged email at every keystroke, and removes the password message when it is edited', async () => {
    await renderAuthRoutes('/sign-in');
    await pressSignIn();
    await fireEvent.changeText(screen.getByLabelText('Email'), 'm');
    expect(screen.queryByText('Enter your email.')).toBeNull();
    expect(screen.getByText('Enter an email like name@example.com.')).toBeTruthy();
    await fireEvent.changeText(screen.getByLabelText('Email'), 'maya@example.com');
    expect(screen.queryByText('Enter an email like name@example.com.')).toBeNull();
    expect(screen.getByText('Enter your password.')).toBeTruthy();
    await fireEvent.changeText(screen.getByLabelText('Password'), 'p');
    expect(screen.queryByText('Enter your password.')).toBeNull();
  });

  it('checks the email when it is left, and from then on at every keystroke (D095)', async () => {
    await renderAuthRoutes('/sign-in');
    const email = screen.getByLabelText('Email');
    await fireEvent.changeText(email, 'maya');
    expect(screen.queryByText('Enter an email like name@example.com.')).toBeNull();
    await fireEvent(email, 'blur');
    expect(screen.getByText('Enter an email like name@example.com.')).toBeTruthy();
    await fireEvent.changeText(email, 'maya@example.com');
    expect(screen.queryByText('Enter an email like name@example.com.')).toBeNull();
    await fireEvent.changeText(email, 'maya@');
    expect(screen.getByText('Enter an email like name@example.com.')).toBeTruthy();
  });

  it('says nothing when an empty email is left', async () => {
    await renderAuthRoutes('/sign-in');
    await fireEvent(screen.getByLabelText('Email'), 'blur');
    expect(screen.queryByText('Enter your email.')).toBeNull();
  });

  it('signs in and lets the session move to the signed-in routes', async () => {
    const { router, provider, repository } = await renderAuthRoutes('/sign-in');
    await fill(`  ${maya.email} `, maya.password);
    await pressSignIn();
    await waitFor(() => expect(screen.getByText('Signed in as Maya')).toBeTruthy());
    expect(router.getPathname()).toBe('/home');
    expect(provider.calls).toEqual([`signIn ${maya.email}`]);
    expect(repository.calls).toEqual(['me access-1']);
  });

  it('signs in from the return key of the password field', async () => {
    await renderAuthRoutes('/sign-in');
    await fill(maya.email, maya.password);
    await fireEvent(screen.getByLabelText('Password'), 'submitEditing');
    await waitFor(() => expect(screen.getByText('Signed in as Maya')).toBeTruthy());
  });

  it('is busy while signing in and ignores more presses', async () => {
    const { provider } = await renderAuthRoutes('/sign-in');
    let finish: () => void = () => undefined;
    const signIn = provider.signIn.bind(provider);
    const spy = jest.spyOn(provider, 'signIn').mockImplementation(
      (email, password) =>
        new Promise((resolve, reject) => {
          finish = () => void signIn(email, password).then(resolve, reject);
        }),
    );
    await fill(maya.email, maya.password);
    await pressSignIn();
    const button = screen.getByRole('button', { name: 'Sign in' });
    expect(button.props.accessibilityState).toMatchObject({ busy: true, disabled: true });
    await fireEvent(screen.getByLabelText('Password'), 'submitEditing');
    expect(spy).toHaveBeenCalledTimes(1);

    await act(async () => finish());
    await waitFor(() => expect(screen.getByText('Signed in as Maya')).toBeTruthy());
  });

  it('is ready again after signing out when the screen was kept alive under the tabs (as iOS does)', async () => {
    const provider = new FakeIdentityProvider();
    const service = new AuthService(provider, new FakeAuthRepository(), new FakeTokenStore());
    // No guard: the screen stays mounted through the sign-in, like the native stack keeps it on the iPhone.
    function Layout() {
      return (
        <SessionProvider authService={service}>
          <SignInScreen />
        </SessionProvider>
      );
    }
    await renderRouter({ _layout: Layout, index: () => null }, { initialUrl: '/' });

    await fill(maya.email, maya.password);
    await pressSignIn();
    await waitFor(() => expect(service.currentUser()).not.toBeNull());
    expect(screen.getByRole('button', { name: 'Sign in' }).props.accessibilityState).toMatchObject({ busy: true });

    await act(() => service.signOut());
    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'Sign in' }).props.accessibilityState).toMatchObject({
        busy: false,
        disabled: false,
      }),
    );
    expect(screen.getByLabelText('Password').props.value).toBe('');

    await fill(maya.email, maya.password);
    await pressSignIn();
    await waitFor(() => expect(service.currentUser()).not.toBeNull());
    expect(provider.calls.filter((call) => call.startsWith('signIn'))).toHaveLength(2);
  });

  it('says the email or password is wrong, without saying which', async () => {
    await renderAuthRoutes('/sign-in');
    await fill(maya.email, 'not-her-password');
    await pressSignIn();
    expect(await screen.findByText('Wrong email or password.')).toBeTruthy();
    expect(announce).toHaveBeenCalledWith('Wrong email or password.');
    expect(screen.getByRole('button', { name: 'Sign in' }).props.accessibilityState).toMatchObject({ busy: false });

    // Editing clears the message; the next try works.
    await fireEvent.changeText(screen.getByLabelText('Password'), maya.password);
    expect(screen.queryByText('Wrong email or password.')).toBeNull();
    await pressSignIn();
    await waitFor(() => expect(screen.getByText('Signed in as Maya')).toBeTruthy());
  });

  it.each<[AuthErrorCode, string]>([
    ['network', "Can't reach Fatourati. Check your connection and try again."],
    ['unexpected', 'Fatourati could not finish this. Try again in a moment.'],
    ['too-many-attempts', 'Too many tries. Wait a few minutes and try again.'],
  ])('explains a %s failure', async (code, message) => {
    const { provider } = await renderAuthRoutes('/sign-in');
    provider.signInFails = code;
    await fill(maya.email, maya.password);
    await pressSignIn();
    expect(await screen.findByText(message)).toBeTruthy();
    expect(announce).toHaveBeenCalledWith(message);
  });

  it('goes to password reset from "Forgot?" beside the password', async () => {
    const { router } = await renderAuthRoutes('/sign-in');
    await fireEvent.press(screen.getByRole('link', { name: 'Forgot password?' }));
    await waitFor(() => expect(router.getPathname()).toBe('/forgot-password'));
  });

  it('signs in with Google without asking for an email or password', async () => {
    const { provider } = await renderAuthRoutes('/sign-in');
    await fireEvent.press(screen.getByRole('button', { name: 'Continue with Google' }));
    await waitFor(() => expect(screen.getByText('Signed in as Maya')).toBeTruthy());
    expect(provider.calls).toEqual(['google']);
  });

  it('says nothing when Google is closed, and is ready again', async () => {
    const { provider } = await renderAuthRoutes('/sign-in');
    announce.mockClear();
    provider.googleFails = 'cancelled';
    await fireEvent.press(screen.getByRole('button', { name: 'Continue with Google' }));
    await waitFor(() => expect(provider.calls).toEqual(['google']));
    for (const name of ['Sign in', 'Continue with Google']) {
      expect(screen.getByRole('button', { name }).props.accessibilityState).toMatchObject({ busy: false, disabled: false });
    }
    expect(screen.queryByText(/could not|can't reach/i)).toBeNull();
    expect(announce).not.toHaveBeenCalled();
  });

  it('explains a Google failure', async () => {
    const { provider } = await renderAuthRoutes('/sign-in');
    provider.googleFails = 'network';
    await fireEvent.press(screen.getByRole('button', { name: 'Continue with Google' }));
    expect(await screen.findByText("Can't reach Fatourati. Check your connection and try again.")).toBeTruthy();
  });

  it('goes to create account from the link', async () => {
    const { router } = await renderAuthRoutes('/sign-in');
    await fireEvent.press(screen.getByRole('link', { name: 'Create an account' }));
    await waitFor(() => expect(router.getPathname()).toBe('/sign-up'));
    expect(screen.getByRole('header', { name: 'Start a fresh invoice.' })).toBeTruthy();
  });
});

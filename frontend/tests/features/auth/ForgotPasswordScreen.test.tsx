import { fireEvent, screen, waitFor } from 'expo-router/testing-library';
import { AccessibilityInfo } from 'react-native';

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

const NEW_PASSWORD = 'Labneh-2027!';

async function press(name: string) {
  await fireEvent.press(screen.getByRole('button', { name }));
}

async function askForCode(email: string = maya.email) {
  await fireEvent.changeText(screen.getByLabelText('Email'), email);
  await press('Send code');
}

async function verify(code: string) {
  await fireEvent.changeText(screen.getByLabelText('Code'), code);
  await press('Verify');
}

async function reachNewPassword() {
  await askForCode();
  await verify(CODE);
  await waitFor(() => expect(screen.getByRole('header', { name: 'Choose a new password.' })).toBeTruthy());
}

async function save(password: string, confirm: string = password) {
  await fireEvent.changeText(screen.getByLabelText('New password'), password);
  await fireEvent.changeText(screen.getByLabelText('Confirm password'), confirm);
  await press('Save password');
}

describe('ForgotPasswordScreen', () => {
  it('takes the email, the code and the new password, then signs in', async () => {
    const { router, provider } = await renderAuthRoutes('/forgot-password');
    expect(screen.getByRole('header', { name: 'Forgot your password?' })).toBeTruthy();
    await askForCode('  Maya@Example.com ');
    expect(await screen.findByText(`If an account uses ${maya.email}, we sent it a code. It may be in spam.`)).toBeTruthy();

    await verify(CODE);
    expect(await screen.findByText(`For ${maya.email}.`)).toBeTruthy();
    await save(NEW_PASSWORD);

    await waitFor(() => expect(screen.getByText('Signed in as Maya')).toBeTruthy());
    expect(router.getPathname()).toBe('/home');
    expect(provider.calls).toEqual([`reset ${maya.email}`, `verify sign-up-1 ${CODE}`, 'save verified']);
    expect(provider.accounts.get(maya.email)?.password).toBe(NEW_PASSWORD);
  });

  it('checks each step before calling Microsoft', async () => {
    const { provider } = await renderAuthRoutes('/forgot-password');
    await press('Send code');
    expect(screen.getByText('Enter your email.')).toBeTruthy();
    expect(provider.calls).toEqual([]);

    await askForCode();
    await press('Verify');
    expect(screen.getByText('Enter the code from the email.')).toBeTruthy();

    await verify(CODE);
    await save('short');
    expect(screen.getByText('Use at least 8 characters.')).toBeTruthy();
    expect(provider.calls).toHaveLength(2);
  });

  it('saves only when the password is typed the same twice', async () => {
    const { provider } = await renderAuthRoutes('/forgot-password');
    await reachNewPassword();
    await save(NEW_PASSWORD, 'Labneh-2026!');
    expect(screen.getByText('The passwords do not match.')).toBeTruthy();
    expect(provider.calls).not.toContain('save verified');

    await save(NEW_PASSWORD);
    await waitFor(() => expect(screen.getByText('Signed in as Maya')).toBeTruthy());
  });

  it('does not tell whether an account uses the email', async () => {
    const { provider } = await renderAuthRoutes('/forgot-password');
    await askForCode('nobody@example.com');
    expect(await screen.findByText('If an account uses nobody@example.com, we sent it a code. It may be in spam.')).toBeTruthy();

    await verify(CODE);
    expect(await screen.findByText('That code is not right. Check the email and try again.')).toBeTruthy();
    expect(announce).toHaveBeenCalledWith('That code is not right. Check the email and try again.');
    expect(provider.calls).not.toContain('save verified');
  });

  it('says when the code is wrong, and can send a new one', async () => {
    const { provider } = await renderAuthRoutes('/forgot-password');
    await askForCode();
    await verify('00000000');
    expect(await screen.findByText('That code is not right. Check the email and try again.')).toBeTruthy();

    await fireEvent.press(screen.getByRole('link', { name: 'Send a new code' }));
    expect(await screen.findByText(`If an account uses ${maya.email}, we sent it a new code. It may be in spam.`)).toBeTruthy();
    await verify(CODE);
    expect(await screen.findByRole('header', { name: 'Choose a new password.' })).toBeTruthy();
    expect(provider.calls).toContain(`verify sign-up-2 ${CODE}`);
  });

  it.each<[AuthErrorCode, string]>([
    ['password-weak', 'Too easy to guess. Mix small and capital letters, numbers and symbols.'],
    ['password-reused', 'Choose a password you have not used recently.'],
    ['network', "Can't reach Fatourati. Check your connection and try again."],
  ])('stays on the new password after %s', async (code, message) => {
    const { provider } = await renderAuthRoutes('/forgot-password');
    await reachNewPassword();
    provider.saveFails = code;
    await save(NEW_PASSWORD);
    expect(await screen.findByText(message)).toBeTruthy();

    provider.saveFails = null;
    await save(NEW_PASSWORD);
    await waitFor(() => expect(screen.getByText('Signed in as Maya')).toBeTruthy());
  });

  it.each<[AuthErrorCode, string]>([
    ['code-expired', 'That code has expired. Start again to get a new one.'],
    ['reset-failed', 'Your password was not changed. Start again.'],
  ])('starts again from the email after %s', async (code, message) => {
    const { provider } = await renderAuthRoutes('/forgot-password');
    await reachNewPassword();
    provider.saveFails = code;
    await save(NEW_PASSWORD);
    expect(await screen.findByText(message)).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Send code' })).toBeTruthy();
  });

  it.each<[AuthErrorCode, string]>([
    ['password-changed', 'Your password is changed. Sign in to continue.'],
    ['reset-unconfirmed', 'We could not confirm the change. Try signing in with the new password.'],
  ])('only offers signing in after %s', async (code, message) => {
    const { router, provider } = await renderAuthRoutes('/forgot-password');
    await reachNewPassword();
    provider.saveFails = code;
    await save(NEW_PASSWORD);
    expect(await screen.findByText(message)).toBeTruthy();
    expect(screen.queryByRole('button')).toBeNull();
    await fireEvent.press(screen.getByRole('link', { name: 'Sign in' }));
    await waitFor(() => expect(router.getPathname()).toBe('/sign-in'));
  });
});

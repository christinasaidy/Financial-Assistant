/** The sign-in screen (D054) in a small router guarded the way app/_layout.tsx is. */
import { Stack } from 'expo-router';
import { fireEvent, renderRouter, screen, waitFor } from 'expo-router/testing-library';
import { Text } from 'react-native';

import { AuthService } from '@/features/auth/application/authService';
import { serverMessages } from '@/features/auth/ui/authMessages';
import { SessionProvider, useSession } from '@/features/auth/ui/SessionProvider';
import { SignInScreen } from '@/features/auth/ui/SignInScreen';

import { FakeAuthRepository, FakeIdentityProvider, FakeTokenStore } from './fakes';

jest.setTimeout(30_000);

function Guarded() {
  const { status } = useSession();
  return (
    <Stack screenOptions={{ headerShown: false }}>
      <Stack.Protected guard={status !== 'signedIn'}>
        <Stack.Screen name="sign-in" />
      </Stack.Protected>
      <Stack.Protected guard={status === 'signedIn'}>
        <Stack.Screen name="home" />
      </Stack.Protected>
    </Stack>
  );
}

function Home() {
  return <Text>Signed in as {useSession().user?.firstName}</Text>;
}

async function render() {
  const provider = new FakeIdentityProvider();
  const service = new AuthService(provider, new FakeAuthRepository(), new FakeTokenStore());
  function Layout() {
    return (
      <SessionProvider authService={service}>
        <Guarded />
      </SessionProvider>
    );
  }
  await renderRouter({ _layout: Layout, 'sign-in': SignInScreen, home: Home }, { initialUrl: '/sign-in' });
  return { provider };
}

const press = () => fireEvent.press(screen.getByRole('button', { name: 'Continue' }));

describe('Sign in', () => {
  it('has the heading, the sentence and one button, and no fields', async () => {
    await render();
    expect(screen.getByRole('header', { name: 'Let’s flatten these out.' })).toBeTruthy();
    expect(screen.getByText('Welcome back. Your receipts are where you left them.')).toBeTruthy();
    expect(screen.getAllByRole('button')).toHaveLength(1);
    expect(screen.queryByLabelText('Email')).toBeNull();
    expect(screen.queryByText('Create an account')).toBeNull();
  });

  it('signs in and goes to the app', async () => {
    await render();
    await press();
    await waitFor(() => expect(screen.getByText('Signed in as Christina')).toBeTruthy());
  });

  it('says nothing when the person closes the page, and can be pressed again', async () => {
    const { provider } = await render();
    provider.signInFails = 'cancelled';
    await press();
    await waitFor(() => expect(provider.calls).toEqual(['signIn']));
    expect(screen.queryByText(serverMessages.network)).toBeNull();
    expect(screen.queryByText(serverMessages.unexpected)).toBeNull();
    await press();
    await waitFor(() => expect(provider.calls).toEqual(['signIn', 'signIn']));
  });

  it.each(['network', 'unexpected'] as const)('says why it failed (%s)', async (code) => {
    const { provider } = await render();
    provider.signInFails = code;
    await press();
    await waitFor(() => expect(screen.getByText(serverMessages[code])).toBeTruthy());
  });
});

/**
 * The three auth screens inside a small router that guards them the way app/_layout.tsx does, with an
 * AuthService built on fakes. Lets a test press the links and see the session move to "home".
 */
import { Stack } from 'expo-router';
import { renderRouter } from 'expo-router/testing-library';
import { Text } from 'react-native';

import { AuthService } from '@/features/auth/application/authService';
import { ForgotPasswordScreen } from '@/features/auth/ui/ForgotPasswordScreen';
import { SessionProvider, useSession } from '@/features/auth/ui/SessionProvider';
import { SignInScreen } from '@/features/auth/ui/SignInScreen';
import { SignUpScreen } from '@/features/auth/ui/SignUpScreen';

import { FakeAuthRepository, FakeIdentityProvider, FakeTokenStore, maya } from './fakes';

function Guarded() {
  const { status } = useSession();
  return (
    <Stack screenOptions={{ headerShown: false }}>
      <Stack.Protected guard={status !== 'signedIn'}>
        <Stack.Screen name="sign-in" />
        <Stack.Screen name="sign-up" />
        <Stack.Screen name="forgot-password" />
      </Stack.Protected>
      <Stack.Protected guard={status === 'signedIn'}>
        <Stack.Screen name="home" />
      </Stack.Protected>
    </Stack>
  );
}

function Home() {
  const { user } = useSession();
  return <Text>Signed in as {user?.firstName}</Text>;
}

/** Renders the auth routes at `initialUrl`, with Maya's account already at the fake Microsoft. */
export async function renderAuthRoutes(initialUrl: '/sign-in' | '/sign-up' | '/forgot-password') {
  const provider = new FakeIdentityProvider();
  provider.accounts.set(maya.email, { ...maya });
  const repository = new FakeAuthRepository();
  repository.user = { id: 7, email: maya.email, firstName: 'Maya', surname: 'Khoury', gender: 'female' };
  const service = new AuthService(provider, repository, new FakeTokenStore());

  function Layout() {
    return (
      <SessionProvider authService={service}>
        <Guarded />
      </SessionProvider>
    );
  }

  const router = await renderRouter(
    {
      _layout: Layout,
      'sign-in': SignInScreen,
      'sign-up': SignUpScreen,
      'forgot-password': ForgotPasswordScreen,
      home: Home,
    },
    { initialUrl },
  );
  return { router, provider, repository, service };
}

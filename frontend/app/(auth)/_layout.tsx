import { Stack } from 'expo-router';

import { colors } from '@/shared/theme';

/** The signed-out screen: sign in. */
export default function AuthLayout() {
  return <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.bg } }} />;
}

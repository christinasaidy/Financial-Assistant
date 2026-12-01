// Runs before every test file.
// react-native-keyboard-controller is native: use the mock it ships (plain ScrollView, no keyboard).
// eslint-disable-next-line @typescript-eslint/no-require-imports -- jest.mock factories cannot use import
jest.mock('react-native-keyboard-controller', () => require('react-native-keyboard-controller/jest'));
// expo-secure-store has no Keychain under Jest: keep values in memory instead.
jest.mock('expo-secure-store', () => {
  const values = new Map<string, string>();
  return {
    getItemAsync: jest.fn(async (key: string) => values.get(key) ?? null),
    setItemAsync: jest.fn(async (key: string, value: string) => {
      values.set(key, value);
    }),
    deleteItemAsync: jest.fn(async (key: string) => {
      values.delete(key);
    }),
  };
});
// expo-crypto's randomUUID is native: under Jest use Node's, so a form's one-time key (D072) is a real key.
jest.mock('expo-crypto', () => ({
  ...jest.requireActual('expo-crypto'),
  // eslint-disable-next-line @typescript-eslint/no-require-imports -- jest.mock factories cannot use import
  randomUUID: () => require('node:crypto').randomUUID(),
}));

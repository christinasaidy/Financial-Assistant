/**
 * react-native-reanimated under Jest (package.json moduleNameMapper, through reanimated.js and reanimatedMock.js). It runs on the UI thread, and its own mock
 * loads the real package, which cannot start under Jest. The app only uses shared values and withTiming: a shared
 * value holds a plain value, and an animation jumps to its end. CommonJS, because expo-router's test helpers
 * require this module and patch its `default`.
 */
function useSharedValue(initial) {
  const shared = { value: initial, get: () => shared.value, set: (next) => void (shared.value = next) };
  return shared;
}

function withTiming(target) {
  return target;
}

module.exports = { useSharedValue, withTiming, default: {} };

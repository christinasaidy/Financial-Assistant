// react-native-reanimated/mock under Jest, which expo-router's test helpers load: its own file, or Jest would treat it
// as the module being mocked. See reanimatedStandIn.js.
module.exports = require('./reanimatedStandIn');

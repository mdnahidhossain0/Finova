/* global jest */
// Native keyboard module: use the library's own Jest mock.
jest.mock('react-native-keyboard-controller', () => require('react-native-keyboard-controller/jest'));

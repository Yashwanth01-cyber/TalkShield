const expoConfig = require("eslint-config-expo/flat");

module.exports = [
  ...expoConfig,
  {
    files: ["jest.setup.js", "**/*.test.ts", "**/*.test.tsx"],
    languageOptions: {
      globals: {
        jest: "readonly",
        describe: "readonly",
        it: "readonly",
        expect: "readonly",
        beforeEach: "readonly",
      },
    },
  },
];

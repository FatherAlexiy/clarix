import js from '@eslint/js';
import globals from 'globals';

export default [
  {
    ignores: ['staticfiles/**', 'node_modules/**', 'static/vendor/**'],
  },
  js.configs.recommended,
  {
    files: ['static/js/**/*.js'],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: 'module',
      globals: {
        ...globals.browser,
        // DOMPurify подключается скриптом в templates/index.html
        DOMPurify: 'readonly',
      },
    },
    rules: {
      // Проект сознательно использует console для WS/диагностики
      'no-console': 'off',
    },
  },
  {
    // E2E-спеки: browser-контекст внутри page.evaluate + node для конфига/хелперов
    files: ['e2e/**/*.js', 'playwright.config.js'],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: 'module',
      globals: {
        ...globals.browser,
        ...globals.node,
      },
    },
  },
  {
    // node:test юнит-тесты фронтенда
    files: ['tests/frontend/**/*.js'],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: 'module',
      globals: {
        ...globals.node,
      },
    },
  },
];

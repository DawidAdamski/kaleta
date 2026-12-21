import eslint from '@eslint/js';
import eslintConfigPrettier from 'eslint-config-prettier';
import eslintPluginVue from 'eslint-plugin-vue';
import typescriptEslint from 'typescript-eslint';

const NO_FLOAT_MONEY =
  'Amounts are strings: show them, never compute with them. Totals come from the API.';

export default typescriptEslint.config(
  { ignores: ['node_modules', '.cache', 'src/generated'] },
  {
    files: ['**/*.{ts,vue}'],
    extends: [
      eslint.configs.recommended,
      ...typescriptEslint.configs.strict,
      ...eslintPluginVue.configs['flat/recommended'],
    ],
    languageOptions: {
      ecmaVersion: 'latest',
      sourceType: 'module',
      parserOptions: { parser: typescriptEslint.parser },
    },
    linterOptions: { reportUnusedDisableDirectives: 'error' },
    rules: {
      // The size limits of plan spa-foundation, from the first day.
      complexity: ['error', 10],
      'max-depth': ['error', 3],
      'max-lines-per-function': ['error', 60],
      // TypeScript knows the globals; this rule does not.
      'no-undef': 'off',
      '@typescript-eslint/no-explicit-any': 'error',
      'no-restricted-globals': ['error', { name: 'parseFloat', message: NO_FLOAT_MONEY }],
      'no-restricted-properties': [
        'error',
        { object: 'Number', property: 'parseFloat', message: NO_FLOAT_MONEY },
      ],
      // Vue inserts it as markup, which is how a script gets into a page.
      'vue/no-v-html': 'error',
      'vue/block-lang': ['error', { script: { lang: 'ts' } }],
    },
  },
  eslintConfigPrettier,
);

import { expect, test, registerViaUi } from './helpers.js';

// E2E: настройки — тема, язык, лимиты.
// Запуск: docker-compose up -d && npm ci && npx playwright install chromium && npm run test:e2e

test('настройки: тема сохраняется и применяется', async ({ page }) => {
  await registerViaUi(page);

  await page.goto('/settings');
  await page.click('[data-settings-tab="appearance"]');
  await page.selectOption('#theme-select', 'light');
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');

  // Проверка сохранения: перезагрузка — тема остаётся
  await page.reload();
  await page.click('[data-settings-tab="appearance"]');
  await expect(page.locator('#theme-select')).toHaveValue('light');

  // Обратно в тёмную
  await page.selectOption('#theme-select', 'dark');
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
});

test('настройки: смена языка переключает интерфейс без потери введённого текста', async ({ page }) => {
  const { email } = await registerViaUi(page);

  await page.goto('/settings');
  // Вводим текст в поле имени, потом меняем язык — значение не должно потеряться
  await page.fill('#profile-name', 'E2E Tester');
  await page.fill('#profile-email', email);

  await page.click('[data-settings-tab="language"]');
  await page.selectOption('#lang-select', 'en');
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');
  await expect(page.locator('.sidebar-settings-tab').first()).toContainText('Profile');

  // Возвращаемся на профиль: введённые значения восстановлены
  await page.click('[data-settings-tab="profile"]');
  await expect(page.locator('#profile-name')).toHaveValue('E2E Tester');
  await expect(page.locator('#profile-email')).toHaveValue(email);

  // Заголовок на английском
  await page.goto('/notes');
  await expect(page.locator('#page-heading')).toContainText('My notes');
});

test('настройки: вкладка «Лимиты» показывает использование и лимиты', async ({ page }) => {
  await registerViaUi(page);

  await page.goto('/settings');
  await page.click('[data-settings-tab="limits"]');

  await expect(page.locator('#settings-content .settings-card').first()).toBeVisible();
  // Четыре строки использования: всего/архив/публичные/сессии
  await expect(page.locator('.settings-pref-row').first()).toBeVisible();
  // Прогресс-бары rate-лимитов: создание заметок и поиск
  await expect(page.locator('.limit-progress').first()).toBeVisible();
  await expect(page.locator('.limit-num').first()).toContainText(/\d+\s*\/\s*\d+/);
});

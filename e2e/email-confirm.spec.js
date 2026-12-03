import { expect, test, registerViaUi, confirmEmailPath } from './helpers.js';

// E2E: подтверждение смены email по ссылке из письма (токен пересобирается в web-контейнере).

test('смена email: письмо с подтверждением обновляет email', async ({ page }) => {
  await registerViaUi(page);
  const newEmail = `changed-${Date.now()}@example.com`;

  await page.goto('/settings');
  await page.fill('#profile-email', newEmail);
  await page.click('#profile-submit');
  // В настройках появляется плашка об ожидающем подтверждении
  await expect(page.locator('#profile-pending')).toContainText(newEmail);

  await page.goto(confirmEmailPath(newEmail));
  // Страница подтверждения: email обновлён
  await expect(page.locator('body')).toContainText(newEmail, { timeout: 15_000 });

  // В настройках теперь новый email и нет ожидающего подтверждения
  await page.goto('/settings');
  await expect(page.locator('#profile-email')).toHaveValue(newEmail);
});

test('смена email: кнопка «Отменить смену email» сбрасывает pending', async ({ page }) => {
  const { email } = await registerViaUi(page);

  await page.goto('/settings');
  await page.fill('#profile-email', `cancel-${Date.now()}@example.com`);
  await page.click('#profile-submit');
  await expect(page.locator('#profile-pending')).toBeVisible();

  await page.click('#cancel-pending-btn');
  await expect(page.locator('#profile-pending')).toHaveCount(0);

  // Повторно открываем профиль — pending email нет, email прежний
  await page.reload();
  await expect(page.locator('#profile-email')).toHaveValue(email);
});

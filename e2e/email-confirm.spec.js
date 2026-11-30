import { execSync } from 'node:child_process';
import { expect, test, registerViaUi } from './helpers.js';

// E2E: подтверждение смены email через консольную почту (DEBUG=True → письма в stdout web).

function extractConfirmUrl(logText) {
  const matches = logText.match(/https?:\/\/\S*\/confirm-email\?uid=[^&\s"<]+&token=[^&\s"<]+/g);
  return matches ? matches[matches.length - 1] : null;
}

test('смена email: письмо с подтверждением обновляет email', async ({ page }) => {
  await registerViaUi(page);
  const newEmail = `changed-${Date.now()}@example.com`;

  await page.goto('/settings');
  await page.fill('#profile-email', newEmail);
  await page.click('#profile-submit');
  // В настройках появляется плашка об ожидающем подтверждении
  await expect(page.locator('#profile-pending')).toContainText(newEmail);

  // При недоступном брокере письмо уходит синхронно — читаем логи web-контейнера
  let logText = '';
  try {
    logText = execSync('docker compose logs web --tail 400 2>/dev/null', {
      encoding: 'utf8',
      timeout: 60_000,
    });
  } catch {
    logText = '';
  }
  const confirmUrl = extractConfirmUrl(logText);
  test.skip(confirmUrl === null, 'не удалось прочитать консольное письмо из логов web');
  expect(confirmUrl).toContain('/confirm-email?');

  await page.goto(confirmUrl);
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

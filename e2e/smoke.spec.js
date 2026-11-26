import { expect, test } from '@playwright/test';

// E2E smoke: регистрация → создать заметку → публичная ссылка → удаление.
// Запуск: docker-compose up -d && npm ci && npx playwright install chromium && npm run test:e2e
// AI-пайплайн при фейковом ключе Groq завершится ошибкой — smoke этого не проверяет.

test('регистрация → создать заметку → публичная ссылка → удаление', async ({ page }) => {
  const email = `e2e-${Date.now()}@example.com`;
  const password = 'e2e-Smoke-Pass1';
  const title = `E2E заметка ${Date.now()}`;

  // Регистрация
  await page.goto('/register');
  await page.fill('#email', email);
  await page.fill('#password', password);
  await page.fill('#confirm', password);
  await page.click('#submit-btn');
  await expect(page).toHaveURL(/\/notes$/);

  // Создание заметки (Tiptap)
  await page.goto('/notes/create');
  await page.fill('#title', title);
  await page.locator('.tiptap-mount .ProseMirror').fill('Текст smoke-теста Clarix');
  await page.click('#submit-btn');
  await expect(page).toHaveURL(/\/notes\/[0-9a-f-]{36}$/);
  const noteUrl = page.url();
  const noteId = noteUrl.split('/').pop();

  // Публичная ссылка
  await page.click('#share-btn');
  await page.click('#make-public-btn');
  const pubUrl = await page.inputValue('#pub-url');
  expect(pubUrl).toContain('/public/');

  await page.goto(pubUrl);
  await expect(page.locator('.note-view-title')).toHaveText(title);

  // Удаление (через модалку подтверждения)
  await page.goto(noteUrl);
  await page.click('#delete-btn');
  await page.locator('.modal [data-confirm]').click();
  await expect(page).toHaveURL(/\/notes$/);
  await expect(page.locator(`.note-card[data-id="${noteId}"]`)).toHaveCount(0);
});

import { expect, test, registerViaUi } from './helpers.js';

// E2E: бесконечный скролл — создаём 23 заметки (> PAGE_SIZE 20) и догружаем до конца.

test('все заметки: бесконечный скролл догружает все 23 карточки', async ({ page }) => {
  await registerViaUi(page);

  // 23 заметки через API (сессия уже в cookies браузера)
  await page.evaluate(async () => {
    const csrf = document.cookie.match(/(?:^|; )csrftoken=([^;]*)/)?.[1] || '';
    for (let i = 1; i <= 23; i++) {
      const res = await fetch('/api/notes/', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
        credentials: 'include',
        body: JSON.stringify({
          title: `Скролл-заметка ${String(i).padStart(2, '0')}`,
          content: `Содержимое заметки номер ${i} для e2e-скролла.`,
        }),
      });
      if (res.status === 429) await new Promise(r => setTimeout(r, 1500));
    }
  });

  await page.goto('/notes');

  // Счётчик показывает «23 заметки» — полный total известен сразу
  await expect(page.locator('#notes-count')).toContainText('23');

  const firstCard = page.locator('.note-card').first();
  await expect(firstCard).toBeVisible();

  // Скроллим к sentinel, пока не догрузим всё
  for (let i = 0; i < 5; i++) {
    const cards = await page.locator('.note-card').count();
    if (cards >= 23) break;
    await page.mouse.wheel(0, 20000);
    await page.waitForTimeout(800);
  }

  await expect(page.locator('.note-card')).toHaveCount(23);
  // Дозагрузка завершена — счётчик больше не показывает «из …»
  await expect(page.locator('#notes-count')).not.toContainText('из');
});

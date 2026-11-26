import { expect, test as base } from '@playwright/test';

// Общий хелпер e2e-сценариев: регистрация уникального пользователя через UI.

export const test = base;
export { expect };

export async function registerViaUi(page) {
  const email = `e2e-${Date.now()}-${Math.floor(Math.random() * 1000)}@example.com`;
  const password = 'e2e-Smoke-Pass1';

  await page.goto('/register');
  await page.fill('#email', email);
  await page.fill('#password', password);
  await page.fill('#confirm', password);
  await page.click('#submit-btn');
  await expect(page).toHaveURL(/\/notes$/);

  return { email, password };
}

export async function logout(page) {
  await page.click('#sidebar-logout');
  await expect(page).toHaveURL(/\/login$/);
}

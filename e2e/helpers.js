import { execSync } from 'node:child_process';
import { expect, test as base } from '@playwright/test';

// Общий хелпер e2e-сценариев: регистрация уникального пользователя через UI.

export const test = base;
export { expect };

function _extractVerifyLink() {
  const logs = execSync('docker compose logs web --since 5m', { encoding: 'utf8' });
  const matches = logs.match(/https?:\/\/[^\s"']*\/verify-email\?[^\s"']*/g);
  if (!matches) throw new Error('verification link not found in docker logs');
  return matches[matches.length - 1].replace(/&amp;/g, '&');
}

export async function registerViaUi(page) {
  const email = `e2e-${Date.now()}-${Math.floor(Math.random() * 1000)}@example.com`;
  const password = 'e2e-Smoke-Pass1';

  await page.goto('/register');
  await page.fill('#email', email);
  await page.fill('#password', password);
  await page.fill('#confirm', password);
  await page.click('#submit-btn');
  await expect(page).toHaveURL(/\/register$/);
  await expect(page.locator('.auth-card-title')).toHaveText(/проверьте почту|check your inbox/i);

  const verifyUrl = _extractVerifyLink();
  await page.goto(verifyUrl.replace(/^https?:\/\/[^/]+/, ''));
  await expect(page.locator('.auth-card-title')).toHaveText(/email подтверждён|email verified/i);

  await page.goto('/login');
  await page.fill('#email', email);
  await page.fill('#password', password);
  await page.click('#submit-btn');
  await expect(page).toHaveURL(/\/notes$/);

  return { email, password };
}

export async function logout(page) {
  await page.click('#sidebar-logout');
  await expect(page).toHaveURL(/\/login$/);
}

import { execSync } from 'node:child_process';
import { expect, test as base } from '@playwright/test';

// Общий хелпер e2e-сценариев: регистрация уникального пользователя через UI.

export const test = base;
export { expect };

function _tokenPair(email) {
  const py = [
    'from django.db.models import Q',
    'from django.contrib.auth import get_user_model',
    'from django.contrib.auth.tokens import default_token_generator as gen',
    'from django.utils.encoding import force_bytes',
    'from django.utils.http import urlsafe_base64_encode',
    `u = get_user_model().objects.get(Q(email__iexact='${email}') | Q(pending_email__iexact='${email}'))`,
    'print(urlsafe_base64_encode(force_bytes(u.pk)), gen.make_token(u))',
  ].join('; ');
  const out = execSync(
    `docker compose exec -T web python manage.py shell --no-imports -c "${py}"`,
    {
      encoding: 'utf8',
      timeout: 60_000,
    },
  );
  const lines = out.trim().split('\n');
  const [uid, token] = lines[lines.length - 1].trim().split(/\s+/);
  if (!uid || !token) throw new Error('failed to regenerate verification token in web container');
  return { uid, token };
}

export function confirmEmailPath(email) {
  const { uid, token } = _tokenPair(email);
  return `/confirm-email?uid=${uid}&token=${token}`;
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

  const { uid, token } = _tokenPair(email);
  await page.goto(`/verify-email?uid=${uid}&token=${token}`);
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

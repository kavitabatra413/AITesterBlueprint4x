```typescript
import { test, expect } from '@playwright/test';

test.describe('VWO Login Suite', () => {
  const validEmail = 'valid_user@example.com';
  const validPassword = 'Passw0rd!';
  const wrongPassword = 'wrongpass';
  const dashboardSelector = '[data-testid="dashboard"]';

  test('TC‑01 – Happy‑Path: Successful login', async ({ page }) => {
    await page.goto('/login');
    await page.getByLabel('Email').fill(validEmail);
    await page.getByLabel('Password').fill(validPassword);
    await page.getByRole('button', { name: 'Sign in' }).click();

    await expect(page).toHaveURL(/\/dashboard$/);
    await expect(page.getByTestId('dashboard')).toBeVisible();
  });

  test('TC‑04 – Negative: Missing required fields', async ({ page }) => {
    await page.goto('/login');
    await page.getByRole('button', { name: 'Sign in' }).click();

    await expect(
      page.getByLabel('Email').locator('xpath=following-sibling::span[contains(text(),"This field is required.")]')
    ).toBeVisible();
    await expect(
      page.getByLabel('Password').locator('xpath=following-sibling::span[contains(text(),"This field is required.")]')
    ).toBeVisible();
  });

  test('TC‑08 – Security: HTTPS enforcement on login request', async ({ page }) => {
    await page.goto('/login');
    await page.getByLabel('Email').fill(validEmail);
    await page.getByLabel('Password').fill(validPassword);

    const [loginRequest, loginResponse] = await Promise.all([
      page.waitForRequest('**/api/auth/login'),
      page.waitForResponse('**/api/auth/login'),
      page.getByRole('button', { name: 'Sign in' }).click(),
    ]);

    expect(loginRequest.url()).toContain('https://');
    expect(loginRequest.method()).toBe('POST');
    expect(loginRequest.headers()).not.toHaveProperty('location');

    const json = await loginResponse.json();
    expect(json).toHaveProperty('token');
  });

  test('TC‑09 – Security: JWT stored in HttpOnly cookie', async ({ page }) => {
    await page.goto('/login');
    await page.getByLabel('Email').fill(validEmail);
    await page.getByLabel('Password').fill(validPassword);
    await page.getByRole('button', { name: 'Sign in' }).click();

    const cookies = await page.context().cookies();
    const authCookie = cookies.find((c) => c.name === 'auth_token');
    expect(authCookie).toBeDefined();
    if (authCookie) {
      expect(authCookie.httpOnly).toBeTruthy();
      expect(authCookie.secure).toBeTruthy();
      expect(authCookie.sameSite).toBe('Strict');
    }
  });

  test('TC‑10 – Edge: Account lockout after 5 failed attempts', async ({ page }) => {
    await page.goto('/login');
    for (let attempt = 1; attempt <= 6; attempt++) {
      await page.getByLabel('Email').fill(validEmail);
      await page.getByLabel('Password').fill(wrongPassword);
      await page.getByRole('button', { name: 'Sign in' }).click();

      if (attempt <= 5) {
        await expect(page.getByText('Incorrect password.')).toBeVisible();
      } else {
        await expect(
          page.getByText(/Account locked\. Try again in \d+ minutes\./)
        ).toBeVisible();
      }
    }
  });
});
```
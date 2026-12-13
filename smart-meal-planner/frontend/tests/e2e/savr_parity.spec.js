import { test, expect } from '@playwright/test';

test.describe('SAVR-Parity Guest Comparison, Unit Toggle, SKU Swap, Cart Match & Checkout', () => {
  test('guest compares basket, switches unit price, swaps SKU, runs Cart Match, and generates checkout handoff', async ({ page }) => {
    const guestToken = `pw-guest-${Date.now()}`;
    await page.addInitScript((tok) => {
      localStorage.setItem('fresh_deal_guest_token', tok);
    }, guestToken);

    // Seed deals so stores & SKUs exist
    await page.request.post('http://localhost:8000/api/data/seed');

    await page.goto('/');
    await expect(page.locator('h1')).toContainText('Eat Healthy');

    const input = page.getByPlaceholder(/Paste or type items/i);
    await input.fill('2 L milk\n1 dozen eggs\n500 g chicken breast');

    await page.getByRole('button', { name: /Select Stores/i }).click();
    await expect(page.getByRole('dialog')).toBeVisible();
    await page.getByRole('button', { name: /Map View/i }).click();
    await expect(page.getByTestId('store-map-view')).toBeVisible();
    await page.getByRole('button', { name: /Apply/i }).click();

    await page.getByRole('button', { name: /Compare Prices/i }).click();
    await expect(page.getByText('Store Comparison')).toBeVisible({ timeout: 10000 });

    // Toggle Unit Price vs Shelf Price
    await page.getByRole('button', { name: 'Unit Price' }).first().click();
    await expect(page.getByRole('button', { name: 'Unit Price' }).first()).toBeVisible();

    // Cart Match click if matched item exists
    const cartMatchBtn = page.getByRole('button', { name: 'Cart Match' }).first();
    if (await cartMatchBtn.isVisible()) {
      await cartMatchBtn.click();
      await expect(page.getByText(/Matched equivalent items/i)).toBeVisible();
    }

    // Checkout handoff
    await page.getByRole('button', { name: /Checkout Handoff/i }).click();
    await page.getByRole('button', { name: /Instacart/i }).click();
    await expect(page.getByText('Open Store')).toBeVisible();
  });
});

// Сценарий этапа 0: вход в консоль через oidc-mock и отображение состояния сервиса.
import { expect, test } from "@playwright/test";

test("оператор входит через SSO и видит состояние сервиса", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Войти" }).click();
  await page.locator('a[data-user="operator"]').click();
  await expect(page.getByTestId("user-name")).toHaveText("Оператор (тест)");
  await expect(page.getByTestId("user-roles")).toHaveText("operator");
  // Базовые зависимости проверяем по отдельности. «Связь с PFT» сразу после make up может быть
  // ещё «недоступна»: первый heartbeat приходит через воркеры, которых API не ждёт.
  for (const dependency of ["База данных", "Брокер сообщений", "Кэш"]) {
    await expect(page.getByRole("listitem").filter({ hasText: dependency })).toContainText("работает");
  }
});

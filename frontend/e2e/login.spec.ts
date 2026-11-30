// Сценарий этапа 0: вход в консоль через oidc-mock и отображение состояния сервиса.
import { expect, test } from "@playwright/test";

test("оператор входит через SSO и видит состояние сервиса", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Войти" }).click();
  await page.locator('a[data-user="operator"]').click();
  await expect(page.getByTestId("user-name")).toHaveText("Оператор (тест)");
  await expect(page.getByTestId("user-roles")).toHaveText("operator");
  await expect(page.getByText("База данных")).toBeVisible();
  await expect(page.getByText("недоступна")).toHaveCount(0);
});

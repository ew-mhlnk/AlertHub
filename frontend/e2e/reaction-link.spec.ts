// Сценарий этапа 3: реакция по одноразовой ссылке (FR-34; AGENTS 4, п. 17).
// API подменяется через page.route: проверяется поведение страницы, а не бэкенд (его проверяют тесты backend).
import { expect, test } from "@playwright/test";

const TOKEN = "e2e-token-0123456789abcdef";

test("открытие ссылки не тратит токен, реакция — только кнопкой, второй раз — «ссылка использована»", async ({ page }) => {
  let used = false;
  let posts = 0;
  await page.route(`**/api/v1/reaction-links/${TOKEN}`, (route) =>
    used
      ? route.fulfill({ status: 410, json: { code: "link_gone", message: "Ссылка уже использована" } })
      : route.fulfill({
          json: {
            alert_type_code: "FR-1",
            alert_title: "Температура в камере вне диапазона",
            severity: "medium",
            tms_trip_id: "T-100",
            triggered_at: "2026-11-30T09:00:00Z",
            allowed_reactions: ["acknowledged", "rejected", "help_requested"],
            expires_at: "2026-12-01T09:00:00Z",
          },
        }),
  );
  await page.route(`**/api/v1/reaction-links/${TOKEN}/reactions`, (route) => {
    posts += 1;
    used = true;
    return route.fulfill({
      json: {
        alert_id: "a",
        assignment_id: "b",
        assignment_status: "acknowledged",
        alert_status: "acknowledged",
        next_token: null,
      },
    });
  });

  await page.goto(`/r/${TOKEN}`);
  await expect(page.getByTestId("alert-title")).toHaveText("Температура в камере вне диапазона");
  expect(posts).toBe(0);
  await page.getByRole("button", { name: "Принял" }).click();
  await expect(page.getByRole("status")).toContainText("Реакция «Принял» принята");
  expect(posts).toBe(1);

  await page.reload();
  await expect(page.getByRole("status")).toContainText("уже использована");
});

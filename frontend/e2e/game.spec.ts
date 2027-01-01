import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  // Do not load public map tiles on CI. Leaflet still handles all interactions.
  await page.route("https://tile.openstreetmap.org/**", (route) =>
    route.fulfill({
      contentType: "image/svg+xml",
      body: '<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"/>',
    }),
  );
  await page.goto("/");
});

test("complete a city game and replay its shared challenge", async ({
  page,
  isMobile,
  context,
}) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  if (isMobile) await page.getByRole("switch").click();
  await page.getByRole("searchbox").fill("Voron");
  await page.getByRole("button", { name: "Voronezh", exact: true }).click();
  const play = page.getByText("Play · Voronezh");
  expect((await play.boundingBox())?.height).toBeGreaterThanOrEqual(40);
  const first = page.waitForResponse((r) => r.url().endsWith("/games/"));
  await play.click();
  const original = await (await first).json();
  for (let n = 1; n <= 5; n++) {
    await expect(page.getByText(`${n} / 5`, { exact: true })).toBeVisible();
    const confirm = page.getByText("Confirm guess");
    await expect(confirm).toBeDisabled();
    await expect(confirm).toBeInViewport({ ratio: 1 });
    await expect(
      page.getByRole("button", { name: "Reset zoom" }),
    ).toBeVisible();
    if (n === 1) {
      await page.getByText("Photo credits").click();
      const sources: Record<string, string> = {
        commons: "Wikimedia Commons",
        mapillary: "Mapillary",
        panoramax: "Panoramax",
      };
      const dialog = page.getByRole("dialog");
      await expect(
        dialog.getByRole("link", {
          name: sources[original.credits.provider],
          exact: true,
        }),
      ).toHaveAttribute("href", original.credits.source);
      await expect(
        dialog.getByRole("link", {
          name: original.credits.license,
          exact: true,
        }),
      ).toHaveAttribute("href", original.credits.license_url);
      await page.keyboard.press("Escape");
      await page.getByLabel("Zoom in photograph").click();
      await expect(page.getByLabel("Reset zoom")).toHaveText("1.3×");
      await page.getByText("Area hint").click();
      await expect(page.getByText("Hint active")).toBeVisible();
    }
    const map = page.locator(".round #map");
    if (isMobile) await map.tap({ position: { x: 120, y: 105 } });
    else {
      await map.focus();
      await map.press("Enter");
    }
    await expect(confirm).toBeEnabled();
    await confirm.click();
    await expect(
      page.getByText("Photo location", { exact: true }),
    ).toBeVisible();
    await expect(page.locator(".result")).toContainText("pts");
    await page.getByText(n === 5 ? "View summary" : "Next round").click();
  }
  await expect(page.getByRole("listitem")).toHaveCount(5);
  await page.getByText("Copy challenge link").click();
  await expect(page.getByText("Copied")).toBeVisible();
  const url = await page.evaluate(() => navigator.clipboard.readText());
  expect(url).toContain(original.challenge);
  await page.goto(url);
  await page.getByText("Your stats").click();
  await expect(page.getByRole("dialog")).toContainText("Full games1");
  await page.getByLabel("Close", { exact: true }).click();
  const replay = page.waitForResponse((r) => r.url().endsWith("/games/"));
  await page.getByText("Play challenge").click();
  const shared = await (await replay).json();
  expect(shared.game).not.toBe(original.game);
  expect(shared.credits).toEqual(original.credits);
});

test("Russia practice, unavailable image and retry", async ({ page }) => {
  await page.route("**/image/", (route) => route.abort(), { times: 1 });
  await page.getByRole("combobox", { name: "Mode" }).selectOption("practice");
  await expect(
    page.getByRole("button", { name: "All Russia", exact: true }),
  ).toHaveCount(0);
  await page
    .getByRole("combobox", { name: "Region" })
    .selectOption({ label: "Russia" });
  await expect(
    page.getByRole("button", { name: "Sydney", exact: true }),
  ).toHaveCount(0);
  await page.getByText("Play · Russia").click();
  await expect(page.getByText("Photo unavailable")).toBeVisible();
  await page.getByText("Retry").click();
  await expect(page.getByLabel("Zoom in photograph")).toBeVisible();
  await expect(page.getByText("Round 1", { exact: true })).toBeVisible();
});

test("filter by country and play worldwide", async ({ page }) => {
  const input = page.getByRole("searchbox");
  await input.fill("Australia");
  await expect(
    page.getByRole("button", { name: "Sydney", exact: true }),
  ).toBeVisible();
  await input.clear();
  const response = page.waitForResponse((r) => r.url().endsWith("/games/"));
  await page.getByText("Play · World").click();
  const game = await (await response).json();
  expect(game.area).toBe(-1);
  await expect(page.locator(".city-country")).toHaveText(
    new Intl.DisplayNames("en", { type: "region" }).of(game.city.country) ??
      game.city.country,
  );
  await expect(page.getByLabel("Zoom in photograph")).toBeVisible();
});

test("select a continent and start a regional game", async ({ page }) => {
  const selector = page.getByRole("combobox", { name: "Region" });
  await selector.selectOption("-7");
  await expect(
    page.getByRole("button", { name: "Sydney", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Voronezh", exact: true }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Sydney", exact: true }).click();
  await selector.selectOption("-3");
  const response = page.waitForResponse((r) => r.url().endsWith("/games/"));
  await page.getByText("Play · Asia").click();
  const game = await (await response).json();
  expect(game.area).toBe(-3);
  expect(game.city.region).toBe(-3);
});

import { expect, type Page, test } from "@playwright/test";
import { dictionary, type Language, languages } from "../src/i18n";

async function checkLayout(page: Page) {
  await page.evaluate(() => document.fonts.ready);
  const overflow = await page.evaluate(() => {
    const errors: string[] = [];
    if (document.documentElement.scrollWidth > innerWidth) errors.push("page");
    for (const node of document.querySelectorAll<HTMLElement>(
      "button, h1, .map-bar, .header, .action-bar, .map-status-banner, .photo-hint, .modal-list, .finish li, .settings, .modal-dialog",
    )) {
      if (!node.clientWidth || node.closest(".leaflet-container")) continue;
      if (
        node.scrollWidth > node.clientWidth + 1 ||
        (node.scrollHeight > node.clientHeight + 1 && node.tagName === "BUTTON")
      )
        errors.push(node.outerHTML.slice(0, 120));
    }
    return errors;
  });
  expect(overflow).toEqual([]);
}

for (const code of Object.keys(languages) as Language[]) {
  test(`localized game in ${code}`, async ({ page }) => {
    const errors: Error[] = [];
    page.on("pageerror", (error) => errors.push(error));
    const { t, city } = dictionary(code);
    const place = {
      id: 1,
      name: "Saint Petersburg",
      country: "RU",
      region: -2,
      center: [59.94, 30.31],
      radius: 10000,
    };
    const result = {
      number: 5,
      city: place.name,
      score: 4750,
      distance: 1245,
      actual: place.center,
      guess: [59.95, 30.32],
    };
    const turn = {
      number: 5,
      game: "fixture",
      city: place,
      mode: "classic",
      level: "standard",
      score: 19000,
      image: "/pinframe.svg",
      panorama: true,
      credits: {
        provider: "panoramax",
        author: "Example",
        license: "Licence Ouverte 2.0",
        license_url: "https://www.data.gouv.fr/",
        source: "https://panoramax.ign.fr/",
      },
    };
    await page.route("https://tile.openstreetmap.org/**", (r) =>
      r.fulfill({
        contentType: "image/svg+xml",
        body: '<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"/>',
      }),
    );
    await page.route("**/api/v1/**", (r) => {
      const url = r.request().url();
      const json = url.endsWith("cities/")
        ? {
            cities: [place],
            tiles: {
              url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
              link: "https://www.openstreetmap.org/copyright",
              credit: "OpenStreetMap contributors",
            },
          }
        : url.endsWith("title/")
          ? "Example · IGN Panoramax · 2025-06-02"
          : url.endsWith("hint/")
            ? { ...turn, hint: [...place.center, 500] }
            : url.endsWith("guess/")
              ? {
                  ...turn,
                  score: 23750,
                  result,
                  summary: Array.from({ length: 5 }, (_, i) => ({
                    ...result,
                    number: i + 1,
                  })),
                }
              : turn;
      return r.fulfill({ json });
    });
    await page.goto("/");
    await page.locator(".language-picker select").selectOption(code);
    await expect(page.locator("html")).toHaveAttribute("lang", code);
    await page.reload();
    await expect(page.getByRole("heading", { name: t.heading })).toBeVisible();
    await page.getByText(t.stats, { exact: true }).click();
    await expect(page.getByText(t.best)).toBeVisible();
    await checkLayout(page);
    await page.keyboard.press("Escape");
    const regions = page.getByRole("combobox", { name: t.region });
    await regions.selectOption({ label: t.Russia });
    await expect(page.locator(".picker .confirm-btn")).toContainText(t.Russia);
    await checkLayout(page);
    await regions.selectOption("-2");
    await expect(page.locator(".picker .confirm-btn")).toContainText(
      dictionary(code).areaName(-2),
    );
    await checkLayout(page);
    await page.getByRole("searchbox").fill(place.name);
    await expect(
      page.getByRole("button", { name: city(place.name), exact: true }),
    ).toBeVisible();
    await page.getByRole("searchbox").fill(city(place.name));
    await page
      .getByRole("button", { name: city(place.name), exact: true })
      .click();
    await checkLayout(page);
    await page.locator(".picker .confirm-btn").click();
    await expect(page.getByText(t.place)).toBeVisible();
    await page.getByText(t.credits, { exact: true }).click();
    await expect(page.getByRole("dialog")).toContainText(t.panorama);
    await checkLayout(page);
    await page.keyboard.press("Escape");
    const map = page.locator("#map");
    await map.press("Enter");
    await page.locator(".hint-btn").click();
    await expect(page.locator(".hint-btn")).toContainText(t.hintOn);
    await checkLayout(page);
    const picker = page.locator(".language-picker select");
    await picker.selectOption(code === "en" ? "ru" : "en");
    await picker.selectOption(code);
    await expect(page.locator(".guess-pin")).toHaveCount(1);
    await page.getByText(t.confirm, { exact: true }).click();
    await expect(page.locator(".result")).toContainText(
      dictionary(code).distance(1245),
    );
    await checkLayout(page);
    await page.getByText(t.summary, { exact: true }).click();
    await expect(page.getByText(t.complete)).toBeVisible();
    await checkLayout(page);
    expect(errors).toEqual([]);
  });
}

const {test, expect} = require("@playwright/test");
const {demo} = require("./demo");

test("a draft survives navigation and browser history", async ({page, baseURL}) => {
  let documents = 0;
  page.on("request", r => { if (r.isNavigationRequest()) documents++; });
  await demo(page, baseURL);
  const draft = page.locator(".composer-textarea");
  await draft.fill("https://example.org/sample.mp4");
  await page.locator('.header a[href="/settings-page"]').click();
  await expect(page.locator("#dm-settings")).toBeVisible();
  await page.locator('.header a[href="/plex-page"]').click();
  await expect(page.locator("#dm-plex")).toContainText("Documentaries");
  await page.goBack();
  await expect(page.locator("#dm-settings")).toBeVisible();
  await page.goBack();
  await expect(draft).toHaveValue("https://example.org/sample.mp4");
  expect(documents).toBe(1);
});

test("folder filtering keeps the queue intact", async ({page,baseURL}) => {
  await demo(page,baseURL);
  await page.locator(".dest-browse-btn").first().click();
  await expect(page.locator("#fb-list")).toContainText("Documentaries");
  await page.locator("#fb-search").fill("photo");
  await expect(page.locator("#fb-list")).toContainText("Photography");
  await expect(page.locator("#fb-list")).not.toContainText("Documentaries");
  await expect(page.locator("#dl-tbody tr")).toHaveCount(3);
});

test("mobile queue fits all palettes and follows system mode", async ({page,baseURL}) => {
  await page.setViewportSize({width:390,height:844});
  await demo(page,baseURL);
  for (const palette of ["ambre","ocean","foret"]) {
    await page.evaluate(p=>{ DMAppearance.setPalette(p); DMAppearance.setMode("system"); },palette);
    for (const colorScheme of ["light","dark"]) {
      await page.emulateMedia({colorScheme});
      await expect(page.locator("html")).toHaveAttribute("data-theme",colorScheme);
      expect(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth)).toBeLessThanOrEqual(1);
    }
  }
});

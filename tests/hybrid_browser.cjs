const { chromium } = require("../.venv/tools/node_modules/playwright-core");
const assert = require("node:assert/strict");
(async () => {
  const browser = await chromium.launch({
    channel: "msedge",
    headless: true,
    args: [
      "--use-fake-device-for-media-stream",
      "--use-fake-ui-for-media-stream",
    ],
  });
  try {
    const ctx = await browser.newContext({
      geolocation: { latitude: 17, longitude: 79, accuracy: 3 },
      permissions: ["geolocation", "camera"],
      serviceWorkers: "block",
    });
    const root = "https://classroom.test";
    await ctx.route(root + "/**", async (route) => {
      const r = route.request();
      const response = await route.fetch({
        url: r.url().replace(root, "http://127.0.0.1:" + process.argv[2]),
      });
      await route.fulfill({ response });
    });
    const page = await ctx.newPage();
    ctx.setDefaultTimeout(9500);
    ctx.on("page", (p) => p.on("pageerror", (e) => console.error(e)));
    page.on("pageerror", (e) => console.error(e));
    const button = (p, name) =>
      p.getByRole("button", { name, exact: true }).click();
    try {
      await page.goto(root);
      await page.fill("[name=email]", "demo@example.test");
      await page.fill("[name=password]", "temporary-demo-123");
      await button(page, "Sign in");
      await button(page, "Take attendance");
      await button(page, "Proximity attendance");
      assert.equal(
        await page.getByLabel("New phone approval").inputValue(),
        "smart",
      );
      await button(page, "Start attendance");
      await page.getByAltText("Join this attendance session").waitFor();
      const url = await page
        .getByLabel("Temporary classroom link")
        .inputValue();
      const student = await ctx.newPage();
      await student.setViewportSize({ width: 390, height: 844 });
      await student.goto(url);
      await student.getByLabel("Roll number / College ID").fill("0123456789");
      await student.getByRole("checkbox").check();
      await button(student, "Start camera");
      await button(student, "Take selfie and check in");
      await student.getByText(/attendance recorded/).waitFor();
      await page.getByText(/1 new check-ins/).waitFor();
      await button(page, "Stop and review");
      await page.getByRole("button", { name: "Start attendance" }).waitFor();
      await student.reload();
      await student.getByText(/closed or expired/).waitFor();
      console.log(
        "PASS QR, phone link, signed selfie check-in, live dashboard, immediate expiry",
      );
    } catch (e) {
      for (const p of ctx.pages())
        console.log((await p.locator("body").innerText()).slice(-600));
      throw e;
    }
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});

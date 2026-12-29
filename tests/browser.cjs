const { chromium } = require("../.venv/tools/node_modules/playwright-core");
(async () => {
  const browser = await chromium.launch({ channel: "msedge", headless: true });
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(6500);
    const errors = [];
    page.on("pageerror", (e) => {
      console.log(e.message);
      errors.push(e);
    });
    await page.goto("http://127.0.0.1:" + process.argv[2]);
    await page.fill("[name=email]", "demo@example.test");
    await page.fill("[name=password]", "temporary-demo-123");
    const click = (name) =>
      page.getByRole("button", { name, exact: true }).click();
    await click("Sign in");
    await page.getByText("1 below 75%").waitFor();
    await click("Light / dark");
    page.on("dialog", (dialog) => dialog.accept());
    await click("Registration links");
    await click("Generate link");
    const url = await page.inputValue('[aria-label="Registration URL"]');
    const student = await browser.newPage({
      viewport: { width: 390, height: 844 },
    });
    student.setDefaultTimeout(6000);
    student.on("pageerror", (e) => errors.push(e));
    await student.goto(url);
    await student.evaluate(() => {
      const c = document.createElement("canvas");
      c.width = 400;
      c.height = 400;
      const ctx = c.getContext("2d");
      setInterval(() => {
        ctx.fillStyle = "gray";
        ctx.fillRect(0, 0, 400, 400);
      }, 80);
      navigator.mediaDevices.getUserMedia = async () => c.captureStream(10);
    });
    await student.getByPlaceholder("10 letters or digits").fill("0123456789");
    await student.getByRole("checkbox").check();
    const press = (name) =>
      student.getByRole("button", { name, exact: true }).click();
    await student.route("**/expressions-*.js", async route => {
      const response=await route.fetch();
      const body=(await response.text()).replace(/export\{(\w+) as loadExpressions\}/, `
        export async function loadExpressions(){
          const model=await $1();
          let i=0;
          return {close:()=>model.close(),detect:c=>{
            model.detect(c);
            const blink=window.testBlink && [1,3].includes(i++);
            const categories=["eyeBlinkLeft","eyeBlinkRight","mouthSmileLeft","mouthSmileRight"].map((categoryName,k)=>({categoryName,score:k<2?Number(!!blink):Number(!!window.testSmile)}));
            return {faceBlendshapes:[{categories}]};
          }};
        }`);
      await route.fulfill({response,body});
    });
    await press("Start camera");
    await student.getByText("Blink twice",{exact:true}).waitFor();
    await student.waitForTimeout(6500);
    if(await student.locator(".poseHelp").count()) throw Error("Early help");
    await student.locator(".poseHelp").getByText(/Open both eyes/).waitFor();
    await student.evaluate(()=>window.testBlink=true);
    await student.getByText("View 5 of 5").waitFor({timeout:20000});
    await student.locator(".poseHelp").waitFor({state:"detached"});
    await student.evaluate(()=>window.testSmile=true);
    await press("Submit for approval");
    await student.getByText("Submitted for lecturer approval").waitFor();
    await student.close();
    await click("Refresh submissions");
    await click("Approve");
    await page.getByText(/1 enrolled/).waitFor();
    console.log(
      "PASS no-login student capture, submit and lecturer approval with simulated poses",
    );
    await click("Overview");
    await click("Take attendance");
    await click("Proximity attendance");
    await page.getByText("Trusted phones").waitFor();
    await click("Close");
    await page.evaluate(async () => {
      const c = document.createElement("canvas");
      c.width = 400;
      c.height = 300;
      const ctx = c.getContext("2d");
      let i = 0;
      setInterval(() => {
        ctx.fillStyle = i++ % 2 ? "gray" : "black";
        ctx.fillRect(0, 0, 400, 300);
      }, 80);
      navigator.mediaDevices.getUserMedia = async () =>
        (window.fakeStream = c.captureStream(10));
    });
    await click("Live scan");
    await page
      .getByText(/0 faces/)
      .first()
      .waitFor({ timeout: 18000 });
    await click("Landscape");
    await click("Normal view");
    await click("Switch camera");
    await page
      .getByText(/0 faces/)
      .first()
      .waitFor();
    await click("Stop scanning");
    if (await page.evaluate(() => window.fakeStream.active))
      throw Error("Stream still active");
    await page
      .locator(".capture input[type=file]")
      .setInputFiles(process.argv[3]);
    await page
      .getByText(/0 faces/)
      .first()
      .waitFor({ timeout: 15000 });
    await page.getByText(/Video finished/).waitFor();
    console.log("PASS synthetic camera and WebM");
    await page.context().setOffline(true);
    await page.selectOption('select[aria-label="001"]', "Present");
    await page.getByText(/Manual draft waiting/).waitFor();
    await page.context().setOffline(false);
    await page.getByText("Offline changes saved").waitFor();
    await click("Reset 001");
    await page.getByText("Draft updated").waitFor();
    if ((await page.inputValue('select[aria-label="001"]')) !== "Unverified")
      throw Error("Reset failed");
    console.log("PASS offline draft sync and individual reset");
    await click("Missing only (1)");
    await click("Show everyone");
    await page.evaluate(async () => {
      await navigator.serviceWorker.ready;
    });
    await click("Reports");
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      click("Export filtered CSV"),
    ]);
    if (
      !require("fs")
        .readFileSync(await download.path(), "utf8")
        .includes("Absent")
    )
      throw Error("Missing row");
    const field = (k, v) => page.fill('[name="' + k + '"]', v);
    const saved = () => page.getByText("Saved successfully").waitFor();
    await click("Academics");
    await field("departments", "Science, Engineering");
    await field("sections", "Demo, BIO");
    await click("Save academic settings");
    await saved();
    await click("Lecturers");
    await field("name", "Demo lecturer");
    await field("email", "lecturer@example.test");
    await field("password", "test-only-secret");
    await field("employee", "L123");
    await click("Create account");
    await saved();
    await click("Schedule");
    await page.selectOption("[name=teacher]", { label: "Demo lecturer" });
    for (const [key, value] of Object.entries({
      group: "BIO",
      subject: "Genetics",
      start: "10:00",
      end: "11:00",
      room: "B11",
      opens: "10:10",
      closes: "10:30",
      grace: "5",
    }))
      await field(key, value);
    await click("Save schedule");
    await saved();
    await page.getByText("Genetics", { exact: true }).waitFor();
    await click("Academics");
    if (
      (await page.inputValue("[name=departments]")) !== "Science, Engineering"
    )
      throw Error("Campus not saved");
    console.log(
      "PASS campus configuration, lecturer creation and scheduling through Edge",
    );
    await page.setViewportSize({ width: 390, height: 844 });
    for (const name of [
      "Overview",
      "Schedule",
      "Academics",
      "Registration links",
      "Notifications",
      "Lecturers",
      "Students",
      "History",
      "Requests",
      "Reports",
      "Account",
    ]) {
      await click(name);
      await page.waitForTimeout(125);
      const width = await page.evaluate(
        () => document.documentElement.scrollWidth,
      );
      console.log(name, width);
      if (width > 390) errors.push(name + " overflow");
    }
    await click("View latest 100 audit events");
    if (errors.length) throw Error(errors.join(", "));
    console.log("PASS Edge login, alerts, CSV, mobile navigation");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});

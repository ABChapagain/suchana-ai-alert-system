const { chromium } = require("../.tools/webtest/node_modules/playwright");
(async () => {
  const b = await chromium.launch({ channel: "chrome" });
  try {
    const p = await b.newPage({ viewport: { width: 390, height: 844 } });
    p.setDefaultTimeout(6000);
    p.on("pageerror", console.error);
    const click = (t) =>
      p.getByRole("button", { name: t, exact: true }).click();
    await p.goto("http://127.0.0.1:18191");
    await p.getByLabel("Email").fill("admin@example.com");
    await p.getByLabel("Password").fill("test-password-123");
    await click("Sign in");
    await p.getByText("● Live alerts").waitFor();
    console.log("connected");
    await new Promise((r) => process.stdin.once("data", r));
    await p.getByText(/Warning!/).waitFor();
    await click("Alerts");
    await p.waitForFunction(
      () => document.querySelector("img")?.naturalWidth > 0,
    );
    await click("View details");
    await click("Close");
    await click("Acknowledge");
    await p.getByText(/acknowledged/).waitFor();
    await click("History");
    await p.getByText("Alert generated").waitFor();
    await click("Settings");
    await p.getByLabel(/Cooldown/).fill("42");
    await click("Save settings");
    await p.getByText(/Settings saved/).waitFor();
    await p.reload();
    await click("Settings");

    if ((await p.getByLabel(/Cooldown/).inputValue()) !== "42")
      throw Error("save");
    await click("Sign out");
    await p.getByLabel("Email").waitFor();
  } finally {
    await b.close();
  }
})();

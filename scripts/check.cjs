const { chromium } = require("../.tools/webtest/node_modules/playwright");
(async () => {
  const b = await chromium.launch(process.env.CI ? {} : { channel: "chrome" });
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
    await click("Enable sound");
    await p.getByRole("button", { name: "Mute alerts" }).waitFor();
    await p.waitForFunction(() => {
      const audio = document.querySelector("#alert-audio");
      return (
        audio.currentSrc.endsWith("/alert.mp3") &&
        ((!audio.paused && audio.currentTime > 0) || audio.ended)
      );
    });
    await p.reload();
    await p.getByRole("button", { name: "Mute alerts" }).waitFor();
    await p.getByText("● Live alerts").waitFor();
    await p.getByLabel("Pause reason").fill("Playwright check");
    await click("Pause camera");
    await p.getByRole("button", { name: "Resume camera" }).waitFor();
    if (await p.getByRole("button", { name: "Watch live" }).isEnabled())
      throw Error("Preview still enabled");
    await click("Resume camera");
    await click("Watch live");
    console.log("connected");
    await new Promise((r) => process.stdin.once("data", r));
    await p.getByText(/Warning!/).waitFor();
    const popup = p.getByRole("alertdialog");
    await popup.getByText("Warning! 2 elephants detected").waitFor();
    await popup.getByText(/\d{2}:\d{2}:\d{2}/).waitFor();
    await popup.getByText("10 × 15 px").waitFor();
    await p.waitForFunction(
      () => document.querySelector("#feed").naturalWidth > 0,
    );
    await p.waitForFunction(() => {
      const audio = document.querySelector("#alert-audio");
      return !audio.paused && audio.currentTime > 0;
    });
    await click("Dismiss");
    await click("Stop preview");
    await click("Mute alerts");
    await click("Alerts");
    await p.waitForFunction(
      () => document.querySelector("#view img")?.naturalWidth > 0,
    );
    await click("View details");
    await p.getByRole("dialog").getByText("12 × 20 px").waitFor();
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
    await p.getByRole("button", { name: "Enable sound" }).waitFor();
    await click("Settings");

    if ((await p.getByLabel(/Cooldown/).inputValue()) !== "42")
      throw Error("save");
    await click("Sign out");
    await p.getByLabel("Email").waitFor();
  } finally {
    await b.close();
  }
})();

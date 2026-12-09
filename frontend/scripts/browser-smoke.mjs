// Exercise the built dashboard against a disposable backend and a real browser.
import { spawn } from "node:child_process";
import { mkdtemp, realpath, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { once } from "node:events";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import assert from "node:assert/strict";
import { chromium } from "playwright-core";
import { preview } from "vite";

const root = fileURLToPath(new URL("../../", import.meta.url));
const tempRoot = await realpath(os.tmpdir());
const data = await mkdtemp(path.join(tempRoot, "flakeguard-dashboard-"));
const python = path.join(
  root,
  ".venv",
  process.platform === "win32" ? "Scripts/python.exe" : "bin/python",
);
const launcher = [
  "import os, socket, sys, threading, uvicorn",
  "s=socket.socket()",
  's.bind(("127.0.0.1",0))',
  "print(s.getsockname()[1],flush=True)",
  'os.environ["FLAKEGUARD_FRONTEND_ORIGINS"]=sys.stdin.buffer.readline().decode().strip()',
  'server=uvicorn.Server(uvicorn.Config("backend.app.main:app",log_level="error"))',
  'threading.Thread(target=lambda: (sys.stdin.buffer.read(1), setattr(server,"should_exit",True)),daemon=True).start()',
  "server.run(sockets=[s])",
].join("\n");
const backend = spawn(python, ["-c", launcher], {
  cwd: root,
  env: { ...process.env, FLAKEGUARD_DATA_DIR: data, FLAKEGUARD_OPENAI_API_KEY: "", FLAKEGUARD_GEMINI_API_KEY: "" },
  windowsHide: true,
  stdio: ["pipe", "pipe", "inherit"],
});
let browser, server;
try {
  const lines = createInterface({ input: backend.stdout });
  const [port] = await Promise.race([
    once(lines, "line"),
    once(backend, "exit").then(() => {
      throw Error("Backend exited before startup");
    }),
  ]);
  const target = "http://127.0.0.1:" + Number(port);
  server = await preview({
    configFile: false,
    preview: { port: 0, host: "127.0.0.1", proxy: { "/api": target } },
  });
  const url = "http://127.0.0.1:" + server.httpServer.address().port;
  backend.stdin.write(url + "\n");
  for (let i = 0; i < 80; i++) {
    if (
      await fetch(target + "/api/health")
        .then((r) => r.ok)
        .catch(() => false)
    )
      break;
    if (i === 79) throw Error("Backend did not become ready");
    await new Promise((resolve) => setTimeout(resolve, 150));
  }
  browser = await chromium.launch(
    process.env.FLAKEGUARD_BROWSER
      ? { executablePath: process.env.FLAKEGUARD_BROWSER }
      : { channel: "msedge" },
  );
  const page = await browser.newPage({
    viewport: { width: 1440, height: 960 },
    reducedMotion: "reduce",
  });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(url);
  await page.getByText("No execution activity").waitFor();
  const search = page.getByRole("button", { name: "Search workspace" });
  await search.focus();
  await page.keyboard.press("Enter");
  const searchDialog = page.getByRole("dialog", { name: "Search workspace" });
  await searchDialog.waitFor();
  await page.keyboard.press("Tab");
  assert.ok(await searchDialog.evaluate(el => el.contains(document.activeElement)));
  await page.keyboard.press("Escape");
  await searchDialog.waitFor({ state: "hidden" });
  assert.ok(await search.evaluate(el => el === document.activeElement), "Return focus to search");
  if (process.env.FLAKEGUARD_SMOKE_SCREENSHOT)
    await page.screenshot({ path: process.env.FLAKEGUARD_SMOKE_SCREENSHOT });
  await page
    .getByRole("button", { name: "Create project", exact: true })
    .click();
  await page.getByLabel("Project name").fill("Browser verification");
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Create project" })
    .click();
  await page.getByRole("heading", { name: "Browser verification" }).waitFor();
  await page
    .getByRole("button", { name: "Import report", exact: true })
    .first()
    .click();
  const files = Array.from({ length: 10 }, (_, i) => ({
    name: "run-" + i + ".xml",
    mimeType: "application/xml",
    buffer: Buffer.from(
      '<testsuite timestamp="' +
        i +
        '"><testcase name="check" time="' + (i < 5 ? 1 : 2) + '">' +
        (i >= 2 ? '<failure message="observed failure"/>' : "") +
        "</testcase></testsuite>",
    ),
  }));
  for (const start of [0, 5]) {
    // Receipt timestamps have one-second resolution. Observe two distinct windows.
    if (start === 5) await new Promise(resolve => setTimeout(resolve, 1100));
    await page.locator("input[type=file]").setInputFiles(files.slice(start, start + 5));
    await page.getByRole("button", { name: "Import reports", exact: true }).click();
    await page.getByRole("dialog").getByText(`run-${start + 4}.xml · imported`).waitFor();
  }
  await page.getByRole("button", { name: "Close dialog" }).click();
  await page
    .locator("aside")
    .getByRole("link", { name: "Flaky Tests" })
    .click();
  await page.getByRole("button", { name: "check", exact: true }).click();
  const investigation = page.getByRole("region", { name: "Failure investigation" });
  await investigation.getByText(/Configure the AI provider and its API key/).waitFor();
  assert.ok(await investigation.getByRole("button", { name: "Investigate with AI" }).isDisabled());
  await page.getByText("observed failure", { exact: true }).first().waitFor();
  await page.getByText("80.0% · 8 failed of 10 scored").waitFor();
  await page.getByText("20.0% · 2 pass / 8 fail").waitFor();
  await page.getByText("49.0% to 94.3%").waitFor();
  await page.getByText(/Recent 5\/5 failed \(100.0%\). Earlier 3\/5 failed \(60.0%\)/).waitFor();
  await page.getByRole("figure", { name: "Median duration by observation window" }).locator("svg").waitFor();
  await page.getByText(/Median duration change 1 s/).waitFor();
  await page.getByText(/Current failure streak 8, longest 8/).waitFor();
  await page.getByText("Outcome timeline · 10 observations").click();
  await page.getByText(/Run #1 · PASS/).waitFor();
  await page.getByRole("button", { name: "Quarantine test" }).click();
  const add = page.getByRole("dialog", { name: "Quarantine", exact: true });
  await add.getByLabel("Reason").fill("Review mixed observations");
  await add.getByRole("checkbox").check();
  await add.getByRole("button", { name: "Confirm quarantine" }).click();
  await add.waitFor({ state: "hidden" });
  await page.locator("aside").getByRole("link", { name: "Quarantine" }).click();
  await page.getByRole("button", { name: /Review mixed observations/ }).click();
  await page.getByText("INSUFFICIENT EVIDENCE", { exact: true }).waitFor();
  await page.getByRole("button", { name: "Restore test" }).click();
  const restore = page.getByRole("dialog", {
    name: "Restoration",
    exact: true,
  });
  await restore.getByLabel("Reason").fill("Evidence reviewed");
  await restore.getByRole("checkbox").check();
  await restore.getByRole("button", { name: "Confirm restoration" }).click();
  await page.getByText("No quarantine entries").waitFor();
  for (const name of [
    "Repositories",
    "Test Runs",
    "Analytics",
    "Integrations",
    "Settings",
    "Overview",
  ]) {
    await page
      .locator("aside")
      .getByRole("link", { name, exact: true })
      .click();
    await page
      .getByRole("heading", {
        level: 1,
        name: name === "Overview" ? "Workspace overview" : name,
      })
      .waitFor();
    if (name === "Analytics" || name === "Overview")
      await page.getByText("80.0% · 8 failed of 10 scored").waitFor();
  }
  await page.getByRole("button", { name: "Toggle theme" }).click();
  assert.equal(await page.locator("html").getAttribute("data-theme"), "light");
  await page.getByRole("button", { name: "Toggle theme" }).click();
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await page.waitForTimeout(250);
    assert.ok(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth + 1,
      ),
      "Overflow at " + width,
    );
  }
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page
    .locator("aside")
    .getByRole("link", { name: "Projects", exact: true })
    .click();
  await page.getByRole("heading", { level: 1, name: "Projects" }).waitFor();
  assert.deepEqual(errors, []);
  console.log(
    "PASS: live empty state, project creation, 10 XML imports, test evidence, quarantine and restore, navigation, theme and 3 viewport widths.",
  );
} finally {
  await browser?.close();
  if (server) await new Promise((resolve) => server.httpServer.close(resolve));
  if (backend.exitCode === null && backend.signalCode === null) {
    const done = once(backend, "exit");
    backend.stdin.end();
    await done;
  }
  const resolved = await realpath(data);
  if (
    path.dirname(resolved) === tempRoot &&
    path.basename(resolved).startsWith("flakeguard-dashboard-")
  )
    await rm(resolved, { recursive: true, maxRetries: 5, retryDelay: 250 });
}

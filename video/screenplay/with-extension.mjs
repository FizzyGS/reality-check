// Lets Screenplay film our browser extension: its own browser cannot load extensions, so this opens Edge with ours in it.
// Run: node --import ./video/screenplay/with-extension.mjs <agent-screenplay>/dist/cli.js record <scenario.json>
import { createRequire } from "node:module";
import { createHash } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { pathToFileURL, fileURLToPath } from "node:url";

const { chromium } = await import(pathToFileURL(createRequire(process.argv[1]).resolve("playwright-core")).href.replace(/index\.js$/, "index.mjs"));
const ext = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../extension");
const id = [...createHash("sha256").update(Buffer.from(ext, "utf16le")).digest("hex").slice(0, 32)].map((c) => String.fromCharCode(97 + parseInt(c, 16))).join("");
const launch = chromium.launch.bind(chromium);

chromium.launch = async (opts) => {
  const plain = await launch({ ...opts, executablePath: undefined, channel: "msedge" });
  return {
    newContext: async (o = {}) => {
      if (!o.viewport) return plain.newContext(o);
      const { storageState, ...rest } = o;
      const c = await chromium.launchPersistentContext(fs.mkdtempSync(path.join(os.tmpdir(), "rc-film-")), {
        ...rest, channel: "msedge", headless: true, ignoreDefaultArgs: ["--disable-extensions"],
        args: [...opts.args, `--load-extension=${ext}`, `--disable-extensions-except=${ext}`, `--allowlisted-extension-id=${id}`, "--autoplay-policy=no-user-gesture-required", "--mute-audio"],
      });
      const worker = c.serviceWorkers()[0] ?? (await c.waitForEvent("serviceworker", { timeout: 15000 }));
      await worker.evaluate(() => chrome.storage.local.set({ all: true })); // the "Tag everything" switch
      return c;
    },
    close: () => plain.close(),
  };
};

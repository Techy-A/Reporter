// Puts both demo builds in one folder: dist-demo/{index.html, admin/, portal/}.
// The result is static files only, so it can go on any static host.
import { cpSync, mkdirSync, rmSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const out = join(root, "dist-demo");
rmSync(out, { recursive: true, force: true });
mkdirSync(out, { recursive: true });
cpSync(join(root, "admin", "dist-demo"), join(out, "admin"), { recursive: true });
cpSync(join(root, "portal", "dist-demo"), join(out, "portal"), { recursive: true });
cpSync(join(root, "demo", "index.html"), join(out, "index.html"));
console.log("Demo written to", out);

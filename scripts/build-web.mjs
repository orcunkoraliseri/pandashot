import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const srcDir = path.join(root, "src");
const distDir = path.join(root, "dist");
const distSrcDir = path.join(distDir, "src");

fs.rmSync(distDir, { recursive: true, force: true });
fs.mkdirSync(distDir, { recursive: true });
fs.cpSync(srcDir, distSrcDir, { recursive: true });
fs.renameSync(path.join(distSrcDir, "settings.html"), path.join(distDir, "index.html"));

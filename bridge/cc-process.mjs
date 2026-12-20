// Starting, stopping and measuring the Character Creator process on Windows.

import { execFile, spawn } from "node:child_process";
import { promisify } from "node:util";

const run = promisify(execFile);
const IMAGE = "CharacterCreator.exe";
const REGISTRY = "HKLM\\SOFTWARE\\Reallusion\\Character Creator";

// tasklist CSV: "CharacterCreator.exe","2652","Console","1","4,665,688 K"
export function parseTasklist(text) {
  return text.split(/\r?\n/).map((line) => line.match(/"([^"]*)"/g)?.map((cell) => cell.slice(1, -1)))
    .filter((cells) => cells?.length >= 5 && cells[0].toLowerCase() === IMAGE.toLowerCase())
    .map((cells) => ({ pid: Number(cells[1]), memoryMB: Math.round(Number(cells[4].replace(/\D/g, "")) / 1024) }));
}

// The newest version's program wins.
export function parseRegistry(text) {
  let version = 0, best = null;
  for (const line of text.split(/\r?\n/)) {
    const key = line.match(/^HKEY.*\\([\d.]+)\s*$/);
    if (key) version = parseFloat(key[1]);
    const value = line.match(/^\s+Main Program\s+REG_SZ\s+(.+?)\s*$/);
    if (value && (!best || version > best.version)) best = { version, path: value[1] };
  }
  return best?.path ?? null;
}

export async function list() {
  const { stdout } = await run("tasklist", ["/FI", `IMAGENAME eq ${IMAGE}`, "/FO", "CSV", "/NH"], { windowsHide: true });
  return parseTasklist(stdout);
}

export async function program() {
  if (process.env.CC_EXE) return process.env.CC_EXE;
  try {
    return parseRegistry((await run("reg", ["query", REGISTRY, "/s", "/v", "Main Program"], { windowsHide: true })).stdout);
  } catch {
    return null;
  }
}

// The image name filter guards against a process id that has been reused.
const taskkill = (pid, ...flags) =>
  run("taskkill", ["/FI", `PID eq ${pid}`, "/FI", `IMAGENAME eq ${IMAGE}`, ...flags], { windowsHide: true }).catch(() => {});
export const requestClose = (pid) => taskkill(pid);
export const forceClose = (pid) => taskkill(pid, "/F");

// Explorer starts it as if the user had, so it outlives this bridge and its client.
export function start(path) {
  return new Promise((resolve, reject) => {
    const child = spawn("explorer.exe", [path], { detached: true, stdio: "ignore" });
    child.once("error", reject);
    child.once("spawn", () => { child.unref(); resolve(); });
  });
}

#!/usr/bin/env node
// stdio <-> HTTP bridge for the Jay's CC MCP plugin.
//
// Claude desktop (and other stdio-only MCP clients) launch this once at
// startup. Unlike a plain HTTP proxy, it stays up when Character Creator is not running:
// the handshake is answered locally, the tool list falls back to a bundled
// snapshot, and tool calls return a clear "start the server" message until
// Character Creator is listening. When the plugin comes up, a tools/list_changed
// notification is sent so the client can refresh.
//
// Adapted from Jay's iClone MCP (github.com/versluis/iClone8-MCP), Apache-2.0.
//
// No dependencies: Node 18+ (global fetch).
//
// Usage: node cc-bridge.mjs [url]
//   url defaults to $CC_MCP_URL or http://127.0.0.1:8767/mcp

import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { createInterface } from "node:readline";
import * as processes from "./cc-process.mjs";
import { LOCAL_TOOLS, createLocalTools } from "./restart.mjs";

const URL_MCP = process.argv[2] || process.env.CC_MCP_URL || "http://127.0.0.1:8767/mcp";
const URL_HEALTH = URL_MCP.replace(/\/mcp\/?$/, "/health");
const HERE = dirname(fileURLToPath(import.meta.url));
const CALL_TIMEOUT_MS = 125_000; // plugin's main-thread dispatch times out at 120 s
const POLL_MS = 5_000;
const SERVER_NAME = "jays-cc-mcp";
const APP_NAME = "Character Creator";

const log = (...args) => console.error(`[${SERVER_NAME}]`, ...args);

let snapshot = { tools: [] };
try {
  snapshot = JSON.parse(readFileSync(join(HERE, "tools-snapshot.json"), "utf8"));
} catch (error) {
  log("no tools-snapshot.json, tool list will be empty while offline:", error.message);
}

const withLocalTools = ({ tools }) => ({ tools: [...tools, ...LOCAL_TOOLS] });

const offlineText =
  `The ${APP_NAME} MCP server is not reachable at ${URL_MCP}. ` +
  `If ${APP_NAME} is closed, start it with restart_cc. If it is open, use its menu (Plugins > Jay's CC MCP > Open MCP server) and press Start.`;

function send(message) {
  process.stdout.write(JSON.stringify(message) + "\n");
}

async function forward(message, timeoutMs = CALL_TIMEOUT_MS) {
  const response = await fetch(URL_MCP, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json, text/event-stream" },
    body: JSON.stringify(message),
    signal: AbortSignal.timeout(timeoutMs),
  });
  if (response.status === 202) return null;
  const text = await response.text();
  if (!response.ok) throw new Error(`HTTP ${response.status}: ${text.slice(0, 200)}`);
  return JSON.parse(text);
}

function isUnreachable(error) {
  const code = error?.cause?.code || error?.code;
  // A timeout means Character Creator is busy (e.g. a long import), not that it is gone.
  return ["ECONNREFUSED", "ECONNRESET", "EHOSTUNREACH", "ENOTFOUND"].includes(code);
}

let online = false;
let initialized = false;

async function isUp() {
  try {
    const response = await fetch(URL_HEALTH, { signal: AbortSignal.timeout(2_000) });
    // Another program on this port must not pass for Character Creator.
    return response.ok && (await response.json()).server === SERVER_NAME;
  } catch {
    return false;
  }
}

async function callTool(name, args, timeoutMs) {
  const reply = await forward({ jsonrpc: "2.0", id: 0, method: "tools/call", params: { name, arguments: args } }, timeoutMs);
  const text = reply.result?.content?.at(-1)?.text;
  if (reply.error || reply.result.isError) throw new Error(reply.error?.message ?? text);
  return JSON.parse(text);
}

const localTools = createLocalTools({ processes, callTool, isUp });

async function runLocalTool({ name, arguments: args }) {
  try {
    return { content: [{ type: "text", text: JSON.stringify(await localTools[name](args ?? {})) }] };
  } catch (error) {
    return { content: [{ type: "text", text: error.message }], isError: true };
  }
}

async function checkHealth() {
  const up = await isUp();
  if (up !== online) {
    online = up;
    log(up ? `connected to ${URL_MCP}` : `lost connection to ${URL_MCP}`);
    if (initialized) send({ jsonrpc: "2.0", method: "notifications/tools/list_changed" });
  }
}

async function handle(message) {
  const { id, method } = message;
  const isRequest = id !== undefined && id !== null;

  if (method === "initialize") {
    send({
      jsonrpc: "2.0",
      id,
      result: {
        protocolVersion: message.params?.protocolVersion || "2024-11-05",
        capabilities: { tools: { listChanged: true } },
        serverInfo: { name: SERVER_NAME, title: "Jay's CC MCP", version: "0.3.0" },
        instructions: `Controls ${APP_NAME} through its Python API. If a tool reports the server is unreachable, check cc_status.`,
      },
    });
    return;
  }
  if (method === "notifications/initialized") {
    initialized = true;
    return;
  }
  if (!isRequest) return; // other notifications are not needed by the plugin
  if (method === "ping") {
    send({ jsonrpc: "2.0", id, result: {} });
    return;
  }
  if (method === "tools/call" && Object.hasOwn(localTools, message.params?.name)) {
    send({ jsonrpc: "2.0", id, result: await runLocalTool(message.params) });
    return;
  }

  try {
    const reply = await forward(message);
    if (method === "tools/list" && reply?.result?.tools) {
      snapshot = reply.result;
      reply.result = withLocalTools(snapshot);
    }
    if (!online) checkHealth();
    send(reply ?? { jsonrpc: "2.0", id, result: {} });
  } catch (error) {
    const unreachable = isUnreachable(error);
    if (unreachable) online = false;
    if (method === "tools/list") {
      send({ jsonrpc: "2.0", id, result: withLocalTools(snapshot) });
    } else if (method === "tools/call") {
      const text = unreachable ? offlineText : `Bridge error talking to ${APP_NAME}: ${error.message}`;
      send({ jsonrpc: "2.0", id, result: { content: [{ type: "text", text }], isError: true } });
    } else {
      send({ jsonrpc: "2.0", id, error: { code: -32603, message: unreachable ? offlineText : error.message } });
    }
  }
}

const input = createInterface({ input: process.stdin });
input.on("line", (line) => {
  if (!line.trim()) return;
  let message;
  try {
    message = JSON.parse(line);
  } catch {
    send({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "Parse error" } });
    return;
  }
  handle(message).catch((error) => log("unexpected:", error));
});
input.on("close", () => process.exit(0));

checkHealth();
setInterval(checkHealth, POLL_MS).unref();
log(`bridging stdio to ${URL_MCP}`);

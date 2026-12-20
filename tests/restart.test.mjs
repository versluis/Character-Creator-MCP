// Restart logic against a pretend Character Creator. Run: node --test tests/restart.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { parseRegistry, parseTasklist } from "../bridge/cc-process.mjs";
import { createLocalTools } from "../bridge/restart.mjs";

function fake({ running = true, up = true, ignoresClose = false, asksToSave = false, dialogs = [], dialogsAfter = [], saveFails = false, neverUp = false } = {}) {
  const log = [];
  let pid = running ? 1 : 0, live = running && up, restarted = false;
  const processes = {
    list: async () => (pid ? [{ pid, memoryMB: restarted ? 2000 : 9000 }] : []),
    program: async () => "cc.exe",
    requestClose: async () => { log.push("close"); if (!ignoresClose && !asksToSave) pid = 0, live = false; },
    forceClose: async () => { log.push("force"); pid = 0; live = false; },
    start: async () => { log.push("start"); pid = 2; restarted = true; live = !neverUp; },
  };
  const callTool = async (name, args) => {
    if (name === "list_dialogs") return { dialogs: restarted ? dialogsAfter : dialogs };
    if (name === "decline_save_prompt" && !asksToSave) return { answered: null };
    log.push(name);
    if (name === "decline_save_prompt") pid = 0, live = false;
    if (name === "save_project" && saveFails) throw new Error("disk full");
    return { path: args.path };
  };
  const tools = createLocalTools({ processes, callTool, isUp: async () => live, limits: { close: 20, start: 20, settle: 0, poll: 1 } });
  return { tools, log, processes };
}
const SAVE = { scene: "save", save_path: "a.ccProject" };

test("saves, closes, starts and reopens, in that order", async () => {
  const { tools, log } = fake();
  const report = await tools.restart_cc(SAVE);
  assert.deepEqual(log, ["save_project", "close", "start", "open_project"]);
  assert.deepEqual([report.closed, report.memory_before_mb, report.memory_after_mb], ["normally", 9000, 2000]);
});
test("needs a decision about the scene", async () => {
  const { tools, log } = fake();
  await assert.rejects(tools.restart_cc({}), /save or discard/);
  await assert.rejects(tools.restart_cc({ scene: "save" }), /save_path/);
  assert.deepEqual(log, []);
});
test("never closes when the scene could not be saved", async () => {
  for (const [options, reason] of [[{ saveFails: true }, /disk full/], [{ up: false }, /not answering/], [{ dialogs: [{ title: "Importing" }] }, /Importing/]]) {
    const { tools, log } = fake(options);
    await assert.rejects(tools.restart_cc(SAVE), reason);
    assert.ok(!log.includes("close") && !log.includes("force"));
  }
});
test("discard forces a program that will not close", async () => {
  const { tools, log } = fake({ ignoresClose: true, up: false });
  assert.equal((await tools.restart_cc({ scene: "discard" })).closed, "forced");
  assert.deepEqual(log, ["close", "force", "start"]);
});
test("answers the save question instead of forcing", async () => {
  const { tools, log } = fake({ asksToSave: true });
  assert.equal((await tools.restart_cc({ scene: "discard" })).closed, "normally");
  assert.deepEqual(log, ["close", "decline_save_prompt", "start"]);
});
test("starts a closed program without asking about a scene", async () => {
  const { tools, log } = fake({ running: false });
  await tools.restart_cc({});
  assert.deepEqual(log, ["start"]);
});
test("reports a pop-up instead of reopening behind it", async () => {
  const { tools, log } = fake({ dialogsAfter: [{ title: "Sale" }] });
  const report = await tools.restart_cc(SAVE);
  assert.equal(report.dialogs[0].title, "Sale");
  assert.ok(!log.includes("open_project"));
});
test("says where the scene is when the server stays down", async () => {
  await assert.rejects(fake({ neverUp: true }).tools.restart_cc(SAVE), /a\.ccProject/);
});
test("refuses two restarts at once, and several programs", async () => {
  const { tools, processes } = fake();
  const first = tools.restart_cc(SAVE);
  await assert.rejects(tools.restart_cc(SAVE), /already in progress/);
  await first;
  processes.list = async () => [{ pid: 1 }, { pid: 2 }];
  await assert.rejects(tools.restart_cc(SAVE), /Several/);
});
test("reads Windows output", () => {
  assert.deepEqual(parseTasklist('\r\n"CharacterCreator.exe","2652","Console","1","4,665,688 K"\r\n'), [{ pid: 2652, memoryMB: 4556 }]);
  assert.deepEqual(parseTasklist("INFO: No tasks are running which match the specified criteria."), []);
  const key = (version, path) => `HKEY_LOCAL_MACHINE\\SOFTWARE\\Reallusion\\Character Creator\\${version}\r\n    Main Program    REG_SZ    ${path}\r\n\r\n`;
  assert.equal(parseRegistry(key("5.0", "D:\\My CC5\\cc.exe") + key("4.0", "C:\\cc.exe")), "D:\\My CC5\\cc.exe");
  assert.equal(parseRegistry(""), null);
});

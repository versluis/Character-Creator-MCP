// The cc_status and restart_cc tools. They live in the bridge because the
// plugin stops when Character Creator does.

const SCHEMA = (properties) => ({ type: "object", properties, additionalProperties: false });

export const LOCAL_TOOLS = [
  {
    name: "cc_status",
    description: "Whether Character Creator is running and answering, how much memory it uses, and any open dialogs. Works while it is closed. Check memory between heavy jobs such as Transformer imports.",
    inputSchema: SCHEMA({}),
    annotations: { readOnlyHint: true },
  },
  {
    name: "restart_cc",
    description: "Restart Character Creator, for example to free memory, or start it if it is closed. Takes about a minute. Ask the user what to do with the open scene first: save it or discard it.",
    inputSchema: SCHEMA({
      scene: { type: "string", enum: ["save", "discard"], description: "Required while Character Creator is running. discard loses all unsaved work." },
      save_path: { type: "string", description: "With save: full path of the .ccProject file." },
      overwrite: { type: "boolean", description: "With save: replace an existing file (default false)." },
      reopen: { type: "boolean", description: "With save: open the project again afterwards (default true)." },
    }),
    annotations: { readOnlyHint: false, destructiveHint: true },
  },
];

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// processes: the cc-process.mjs functions. callTool(name, args, timeoutMs): the
// plugin's result object, or an Error when it fails. isUp(): is the plugin answering?
export function createLocalTools({ processes, callTool, isUp, limits = {} }) {
  const { close = 20_000, start = 120_000, settle = 5_000, poll = 1_000 } = limits;
  let restarting = false;

  async function waitFor(condition, timeout) {
    const deadline = Date.now() + timeout;
    while (!(await condition())) {
      if (Date.now() > deadline) return false;
      await sleep(poll);
    }
    return true;
  }

  async function status() {
    const [running, up] = await Promise.all([processes.list(), isUp()]);
    const result = { running: running.length > 0, server_up: up, restarting, processes: running.map(({ pid, memoryMB }) => ({ pid, memory_mb: memoryMB })) };
    if (up) {
      try {
        result.dialogs = (await callTool("list_dialogs", {})).dialogs;
      } catch (error) {
        result.dialogs_error = error.message;
      }
    }
    return result;
  }

  async function saveScene(args) {
    if (!args.save_path) throw new Error("save_path is required to save the scene. Nothing was closed.");
    if (!(await isUp())) throw new Error("Character Creator is not answering, so the scene cannot be saved. Nothing was closed. Ask the user whether to save by hand or discard the scene.");
    try {
      const { dialogs } = await callTool("list_dialogs", {});
      if (dialogs.length) throw new Error(`a dialog is open: ${JSON.stringify(dialogs)}`);
      return (await callTool("save_project", { path: args.save_path, overwrite: args.overwrite === true })).path;
    } catch (error) {
      throw new Error(`The scene was not saved and nothing was closed: ${error.message}`);
    }
  }

  async function closeApp(pid) {
    const gone = async () => !(await processes.list()).some((item) => item.pid === pid);
    await processes.requestClose(pid);
    // Character Creator may ask about unsaved changes, which are settled by now.
    // Answering beats forcing: after a forced close, it offers to recover the
    // discarded scene at the next start.
    const goneOrAnswer = async () => {
      if (await gone()) return true;
      await callTool("decline_save_prompt", {}, 3_000).catch(() => {});
      return false;
    };
    if (await waitFor(goneOrAnswer, close)) return "normally";
    await processes.forceClose(pid);
    if (await waitFor(gone, close)) return "forced";
    throw new Error("Character Creator could not be closed.");
  }

  async function restart(args) {
    const running = await processes.list();
    if (running.length > 1) throw new Error("Several Character Creator windows are running. Ask the user to close all but one.");
    const [old] = running;
    if (old && !["save", "discard"].includes(args.scene)) {
      throw new Error("Character Creator is running. Ask the user whether to save or discard the open scene, then set scene.");
    }
    const path = await processes.program();
    if (!path) throw new Error("Character Creator's program file was not found. Set the CC_EXE environment variable to its full path.");

    const report = { status: "ok" };
    let project = null;
    if (old) {
      report.memory_before_mb = old.memoryMB;
      if (args.scene === "save") report.saved = project = await saveScene(args);
      report.closed = await closeApp(old.pid);
    }
    const started = Date.now();
    await processes.start(path);
    if (!(await waitFor(isUp, start))) {
      throw new Error(`Character Creator was started, but its MCP server has not answered yet. ${project ? `The scene is saved at ${project}. ` : ""}Use cc_status to check again.`);
    }
    report.start_seconds = Math.round((Date.now() - started) / 1000);

    // The server can answer before start-up pop-ups appear.
    await sleep(settle);
    try {
      const { dialogs } = await callTool("list_dialogs", {});
      if (dialogs.length) {
        report.dialogs = dialogs;
        report.note = "Ask the user to close the open dialog before going on.";
      }
      if (project && args.reopen !== false) {
        if (dialogs.length) report.note += " The project was not reopened; use open_project afterwards.";
        else report.reopened = (await callTool("open_project", { path: project, discard_current_scene: true })).path;
      }
    } catch (error) {
      report.status = "restarted with a problem";
      report.problem = error.message;
    }
    report.memory_after_mb = (await processes.list())[0]?.memoryMB;
    return report;
  }

  return {
    cc_status: status,
    async restart_cc(args) {
      if (restarting) throw new Error("A restart is already in progress. Use cc_status to follow it.");
      restarting = true;
      try {
        return await restart(args);
      } finally {
        restarting = false;
      }
    },
  };
}

"""Answers Transformer's dialogs in whatever order they come. No Qt in here."""
import time

IDLE_SECONDS = 5  # nothing open for this long means Transformer has finished
GIVE_UP_SECONDS = 60  # ... unless there is no new character yet


def run_import(ui, options, job, pause=0.5, clock=time.time, limit=3600):
    """Drive one import through ui and return what happened.

    ui.look() lists the open dialogs, each with a kind: progress, file,
    character, textures, items, high_poly_warning or other. Every kind but
    progress and other is answered once, the warning only if the caller chose
    to accept it. Anything else is left for the user, and the job waits.
    Baking can block Character Creator for minutes; then look() times out.
    """
    answers = {
        "file": lambda: ui.choose_file(options["path"]),
        "character": lambda: ui.choose_character(options["character_type"]),
        "textures": lambda: ui.choose_textures(options["textures"]),
        "items": lambda: ui.choose_items(options["max_texture_size"], options["skip"], options.get("body")),
    }
    if (options.get("body") or {}).get("accept_high_poly_warning"):
        answers["high_poly_warning"] = ui.accept_warning
    report, answered_at = {}, {}
    ui.open_transformer(options["target"])
    deadline, idle_since = clock() + limit, clock()
    while clock() < deadline:
        time.sleep(pause)
        try:
            dialogs = ui.look()
        except TimeoutError:
            job.progress, idle_since = "Character Creator is busy", clock()
            continue
        progress = [dialog for dialog in dialogs if dialog["kind"] == "progress"]
        others = [dialog for dialog in dialogs if dialog["kind"] != "progress"]
        job.progress = " ".join(dialog["text"] for dialog in progress)
        if dialogs:
            idle_since = clock()
        if not others:
            if job.state == "needs_user":
                job.resume()
            idle = 0 if dialogs else clock() - idle_since
            if idle >= IDLE_SECONDS:
                if "items" not in answered_at:
                    raise RuntimeError("Transformer closed before the import settings came up")
                if ui.has_new_character():
                    return report
                if idle >= GIVE_UP_SECONDS:
                    raise RuntimeError("Transformer finished, but no new character appeared")
            continue
        dialog = others[-1]
        kind = dialog["kind"]
        if kind in answers and kind not in answered_at:
            if job.state == "needs_user":
                job.resume()
            try:
                report[kind] = answers[kind]()
            except Exception:
                ui.cancel(kind)
                raise
            answered_at[kind] = clock()
        elif kind not in answers or clock() - answered_at[kind] > 10:
            # Unknown, or still open although it was answered.
            job.need_user({key: dialog[key] for key in ("title", "text", "buttons")})
    raise TimeoutError("Transformer did not finish within %d minutes" % (limit // 60))

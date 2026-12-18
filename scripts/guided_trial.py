"""Walk through a manual trial of the live window, step by step, with no board.

Two windows open. One is the real live window, against a simulated board, so
nothing can reach another computer. The other is this guide. It stays on top,
names one thing to try at a time, and shows as it happens:

- what would be sent to the other computer,
- what the live window says in its status bar and its note,
- what the desktop reported for each key and click (the "raw" lines).

Mark each step Pass, Fail or Skip. Everything is saved under private/trials/,
which git ignores:
python scripts/guided_trial.py
"""

import argparse
import json
import queue
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

RAW, WINDOW = "Raw    ", "Window "
RAW_EVENTS = ("<KeyPress>", "<KeyRelease>", "<FocusIn>", "<FocusOut>")
RAW_MOUSE = ("<ButtonPress>", "<ButtonRelease>", "<MouseWheel>", "<TouchpadScroll>")


# ---------------------------------------------------------------------------
# The live window, run as a second program so that it has its own focus.
# ---------------------------------------------------------------------------


def run_window() -> int:
    """Open the live window, printing what it is told and what it shows."""
    import tkinter as tk

    sys.path[:0] = [str(ROOT / "scripts")]
    import try_window

    class WholeLines:
        """The window and the sender print from two threads. Keep lines apart."""

        def __init__(self, stream) -> None:
            self.stream, self.lock, self.parts = stream, threading.Lock(), {}

        def write(self, text: str) -> int:
            me = threading.get_ident()
            whole, _, rest = (self.parts.pop(me, "") + text).rpartition("\n")
            if rest:
                self.parts[me] = rest
            if whole:
                with self.lock:
                    self.stream.write(whole + "\n")
                    self.stream.flush()
            return len(text)

        def flush(self) -> None:
            pass

    sys.stdout = WholeLines(sys.stdout)

    def say(prefix: str, text: str) -> None:
        print(prefix + text.replace("\n", " "), flush=True)

    def describe(name: str, event) -> str:
        kind = name.strip("<>")
        if name in RAW_EVENTS[:2]:
            return (
                f"{kind} {event.keysym} symbol={event.keysym_num:#06x} "
                f"keycode={event.keycode} state={event.state:#06x}"
            )
        if name in RAW_MOUSE[:2]:
            return f"{kind} button={event.num} state={event.state:#06x}"
        if name in RAW_MOUSE[2:]:
            return f"{kind} delta={event.delta} state={event.state:#06x}"
        return kind

    plain_bind = tk.Misc.bind

    def bind(self, sequence=None, func=None, add=None):
        if func is None or sequence not in RAW_EVENTS + RAW_MOUSE:
            return plain_bind(self, sequence, func, add)

        def told(event):
            say(RAW, describe(sequence, event))
            return func(event)

        return plain_bind(self, sequence, told, add)

    tk.Misc.bind = bind

    shown: dict[object, str] = {}

    def configure(self, cnf=None, **options):
        text = options.get("text")
        if text is not None and shown.get(self) != text:
            shown[self] = text
            say(WINDOW, text)
        return tk.Misc.configure(self, cnf, **options)

    tk.Label.configure = tk.Label.config = configure
    return try_window.main()


# ---------------------------------------------------------------------------
# The steps.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Step:
    key: str
    title: str
    do: str
    expect: str


CLICK_FIRST = "Click the dark area of the live window first, so its bar turns green."

STEPS = [
    Step(
        "focus",
        "Pause and carry on",
        "Click the dark area of the live window. Then click on this guide. Then "
        "click the dark area again.",
        "The bar at the top of the live window is green and says LIVE while it has "
        "the focus, and grey and says PAUSED while this guide has it. The click "
        "that brings it back is not sent as a click.",
    ),
    Step(
        "letters",
        "Letters and digits",
        f"{CLICK_FIRST} Type:  hello world 12345  and then  HELLO  with Shift held.",
        "One 'Keys' line for each character, each followed by '(let go)'. Capitals "
        "show as 'shift + h'. Nothing is missing, doubled or out of order.",
    ),
    Step(
        "symbols",
        "Symbols",
        "Type every symbol key, plain and with Shift:   ` - = [ ] \\ ; ' , . /   "
        'and   ~ ! @ # $ % ^ & * ( ) _ + { } | : " < > ?',
        "Each one shows as its own key, with 'shift +' for the second row. The "
        "note at the bottom of the live window never says a key is not supported.",
    ),
    Step(
        "held",
        "A key held down",
        "Hold J for about three seconds, then let go. Do the same with Backspace.",
        "A steady run of 'j' lines, each let go, which stops as soon as you let go "
        "of the key. The same for 'backspace'. Nothing carries on afterwards.",
    ),
    Step(
        "named",
        "Keys with names",
        "Press each once: Enter, Tab, Backspace, Esc, Space, Delete, Insert, Home, "
        "End, Page Up, Page Down, and the four arrows. Then F1 to F12, leaving out "
        "any your laptop uses for brightness or sound.",
        "Each shows by its name: enter, tab, backspace, esc, space, delete, insert, "
        "home, end, pageup, pagedown, left, right, up, down, f1 to f12. Note any "
        "the desktop kept for itself.",
    ),
    Step(
        "combos",
        "Ctrl, Shift and Alt with a key",
        "Press: Ctrl+C, Ctrl+V, Ctrl+Shift+T, Alt+F, Ctrl+Alt+T, Shift+Tab, "
        "Ctrl+Home. Then press Ctrl, Shift and Alt each alone.",
        "Each combo shows with all its parts, such as 'ctrl + shift + t'. A "
        "modifier pressed alone sends nothing. Ctrl+Alt+T may open a terminal "
        "here instead: the desktop keeps some combos. Note which.",
    ),
    Step(
        "locks",
        "Caps Lock and Num Lock",
        "Press Caps Lock twice, so it ends as it started. Type  a  in between. "
        "If the keyboard has Num Lock, press it twice too.",
        "Each press shows 'capslock' once, and holding it does not repeat. The "
        "letter still shows as plain 'a': the other computer applies its own "
        "Caps Lock.",
    ),
    Step(
        "keypad",
        "The number pad",
        "Skip this if the keyboard has none. With Num Lock on, press 0 to 9, the "
        "point, and / * - + Enter. Turn Num Lock off and press 8 and 2.",
        "Digits and signs show with Num Lock on. With it off, 8 and 2 show as up "
        "and down, or as digits. Note which.",
    ),
    Step(
        "clicks",
        "Clicks",
        "On the dark area: click left, click right, click middle (press the wheel). "
        "Then double-click left.",
        "'holding left', 'holding right' and 'holding middle' while the button is "
        "down, and a plain 'Mouse' line when it comes up. Two of each for the "
        "double click. No menu opens on this computer.",
    ),
    Step(
        "drag",
        "Dragging",
        f"{CLICK_FIRST} Then press the left button on the dark area, drag slowly "
        "across it, and let go inside it.",
        "'holding left' on every line while you drag, with the percentages "
        "following the pointer, and no 'holding' from the moment you let go.",
    ),
    Step(
        "drag-out",
        "A drag that ends outside the window",
        f"{CLICK_FIRST} That click is not sent, and a drag begun with it would "
        "not be either. Then press the left button on the dark area, drag right "
        "off the window, and let go out there. Bring the pointer back over the "
        "dark area.",
        "'holding left' while the button is down, stopping at the edge (0% or "
        "100%). After you let go, the 'Holding on the target' box above reads "
        "'nothing', at the latest when the pointer is back over the dark area.",
    ),
    Step(
        "wheel",
        "Scrolling",
        "Over the dark area, scroll up slowly, then down slowly, then fast both "
        "ways. Use the touchpad with two fingers too, if you have one.",
        "'wheel +1' a step going up and 'wheel -1' going down. Fast scrolling may "
        "give larger numbers. The direction matches what you did.",
    ),
    Step(
        "sideways",
        "Scrolling sideways",
        "Skip this if nothing you have can do it. Scroll sideways with two fingers "
        "on the touchpad, or tilt the wheel.",
        "Nothing is sent: no 'wheel' lines and no 'shift'. The board has no "
        "sideways wheel. The raw lines show what arrived.",
    ),
    Step(
        "mouse-modifiers",
        "Shift, Ctrl and Alt with the mouse",
        "Hold Shift and scroll a few steps. Hold Ctrl and click. Hold Shift and "
        "click. Hold Ctrl and drag a little.",
        "The modifier shows as a 'Keys' line before the mouse action and is let "
        "go after it. For the Ctrl drag it stays down until you let go of the "
        "button. Nothing stays held at the end.",
    ),
    Step(
        "win-combo",
        "The Windows key with another key",
        "Hold the Windows key and press R. Then the same with E. Let go of each "
        "before the next.",
        "'Keys   win + r' and 'Keys   win + e', once each. The note in the live "
        "window does not say a key is not supported. The desktop keeps some, such "
        "as Windows + D or L, for itself.",
    ),
    Step(
        "overview",
        "The Windows key alone, and the overview",
        "Type  a . Tap the Windows key alone and look at the screen: does it zoom "
        "out to show all windows? Tap it again to come back. Type  b  once.",
        "'a', then nothing sent for the Windows key, then 'b' on its first press. "
        "The note does not say a key is not supported. Write in the notes whether "
        "the screen zoomed out, and what the bar said meanwhile.",
    ),
    Step(
        "switch",
        "Switching away and back",
        "Press Alt+Tab to another window, then Alt+Tab back. Type  c  once. Then "
        "start to hold Shift, Alt+Tab away and back, let go, and type  d .",
        "PAUSED while you are away and LIVE when you return. 'c' on its first "
        "press. 'd' shows as plain 'd', not 'shift + d', and no 'tab' was sent.",
    ),
    Step(
        "buttons",
        "The buttons in the live window",
        "Click each button at the bottom of the live window: Windows key, Alt+Tab, "
        "Print Screen, Task Manager, Ctrl+Alt+Delete.",
        "In turn: 'win', 'alt + tab', 'printscreen', 'ctrl + shift + esc', "
        "'ctrl + alt + delete'. Nothing happens on this computer, and the bar "
        "stays green.",
    ),
    Step(
        "win-next",
        "Win + next key",
        "Click 'Win + next key', then press R. Click it again, then click it once "
        "more to cancel, then press R.",
        "The button stays pressed in and the note asks for a key. The first R "
        "shows as 'win + r'. After cancelling, R shows as plain 'r'.",
    ),
    Step(
        "clipboard",
        "Type clipboard",
        "Copy a short line of plain text anywhere (Ctrl+C). Come back, click the "
        "dark area, then click 'Type clipboard'. Then copy something long and "
        "click it, and click 'Stop typing' part way.",
        "The text is typed out as 'Keys' lines in order while the bar says "
        "TYPING with a count. It stops when asked, and the note says how much was "
        "not typed.",
    ),
    Step(
        "resize",
        "Resizing",
        "Make the live window much smaller, then maximise it. Move the pointer to "
        "each corner of the dark area.",
        "No button is cut off. The corners read close to 0% and 100% across and "
        "down at any size.",
    ),
    Step(
        "close",
        "Closing with Alt+F4",
        "With the live window in front, type  z  and then press Alt+F4.",
        "'z' is sent, and nothing for Alt+F4. The live window closes, and the log "
        "below says so.",
    ),
]

RESULTS = {"pass": "Pass", "fail": "Fail", "skip": "Skip"}
COLOURS = {"pass": "#1b7f3b", "fail": "#b42318", "skip": "#6b6b6b", None: "#202020"}


# ---------------------------------------------------------------------------
# The guide.
# ---------------------------------------------------------------------------


class Guide:
    def __init__(self, tk, folder: Path, start: int) -> None:
        self.tk = tk
        self.folder = folder
        self.index = start
        self.results: dict[str, dict[str, str]] = {}
        self.lines: queue.Queue[tuple[int, str | None]] = queue.Queue()
        self.child: subprocess.Popen | None = None
        self.generation = 0
        self.last_was_move = False
        self.log = (folder / "events.log").open("a", encoding="utf-8")
        self.started = time.monotonic()

        root = self.root = tk.Tk()
        root.title("CH9329 guided trial")
        width, height = 780, 900
        across = max(0, root.winfo_screenwidth() - width - 60)
        root.geometry(f"{width}x{height}+{across}+60")
        root.minsize(560, 600)
        root.attributes("-topmost", True)
        root.protocol("WM_DELETE_WINDOW", self.close)

        banner = tk.Label(
            root,
            text="Simulated board: nothing is sent anywhere.",
            bg="#1f3a5f",
            fg="white",
            font=("sans-serif", 10),
            pady=4,
        )
        banner.pack(fill="x")

        self.heading = tk.Label(root, font=("sans-serif", 15, "bold"), anchor="w")
        self.heading.pack(fill="x", padx=12, pady=(10, 0))
        self.progress = tk.Label(root, font=("sans-serif", 9), anchor="w", fg="#555555")
        self.progress.pack(fill="x", padx=12)

        self.do = self._paragraph("Do this")
        self.expect = self._paragraph("You should see")

        now = tk.LabelFrame(root, text="Right now", font=("sans-serif", 9))
        now.pack(fill="x", padx=12, pady=(8, 0))
        self.sent = self._fact(now, "Last sent")
        self.holding = self._fact(now, "Holding on the target")
        self.bar = self._fact(now, "Live window's bar")
        self.note = self._fact(now, "Live window's note")
        self.counts = self._fact(now, "In this step")

        buttons = tk.Frame(root)
        buttons.pack(side="bottom", fill="x", padx=12, pady=10)
        for result, text in RESULTS.items():
            tk.Button(
                buttons,
                text=text,
                width=8,
                font=("sans-serif", 11, "bold"),
                fg="white",
                bg=COLOURS[result],
                activebackground=COLOURS[result],
                activeforeground="white",
                command=lambda result=result: self.mark(result),
            ).pack(side="left", padx=(0, 8))
        tk.Button(buttons, text="Back", command=lambda: self.go(self.index - 1)).pack(
            side="left"
        )
        tk.Button(buttons, text="Clear log", command=self.clear).pack(side="left", padx=8)
        self.reopen = tk.Button(buttons, text="Open live window", command=self.open_window)
        self.reopen.pack(side="right")

        notes = tk.Frame(root)
        notes.pack(side="bottom", fill="x", padx=12)
        tk.Label(notes, text="Notes for this step:", font=("sans-serif", 9)).pack(
            anchor="w"
        )
        self.notes = tk.Entry(notes, font=("sans-serif", 10))
        self.notes.pack(fill="x")

        options = tk.Frame(root)
        options.pack(side="bottom", fill="x", padx=12, pady=(6, 0))
        self.show_raw = tk.BooleanVar(value=True)
        tk.Checkbutton(
            options,
            text="Show what the desktop reported (raw)",
            variable=self.show_raw,
            font=("sans-serif", 9),
        ).pack(side="left")
        self.show_moves = tk.BooleanVar(value=False)
        tk.Checkbutton(
            options,
            text="Keep every pointer movement",
            variable=self.show_moves,
            font=("sans-serif", 9),
        ).pack(side="left", padx=12)

        frame = tk.Frame(root)
        frame.pack(fill="both", expand=True, padx=12, pady=(8, 0))
        bar = tk.Scrollbar(frame)
        bar.pack(side="right", fill="y")
        self.text = tk.Text(
            frame,
            font=("monospace", 10),
            height=10,
            state="disabled",
            wrap="none",
            yscrollcommand=bar.set,
        )
        self.text.pack(fill="both", expand=True)
        bar.config(command=self.text.yview)
        self.text.tag_config("raw", foreground="#8a8a8a")
        self.text.tag_config("window", foreground="#1f5fa8")
        self.text.tag_config("keys", foreground="#000000", font=("monospace", 10, "bold"))
        self.text.tag_config("mouse", foreground="#5b3a00")
        self.text.tag_config("guide", foreground="#b42318")

        self.show_step()
        self.open_window()
        root.after(30, self.pump)

    # -- building blocks ---------------------------------------------------

    def _paragraph(self, title: str):
        tk = self.tk
        tk.Label(self.root, text=title, font=("sans-serif", 9, "bold"), anchor="w").pack(
            fill="x", padx=12, pady=(8, 0)
        )
        label = tk.Label(
            self.root, font=("sans-serif", 11), anchor="w", justify="left", wraplength=740
        )
        label.pack(fill="x", padx=12)
        label.bind("<Configure>", lambda e: label.config(wraplength=e.width - 4))
        return label

    def _fact(self, parent, title: str):
        tk = self.tk
        row = tk.Frame(parent)
        row.pack(fill="x", padx=6, pady=1)
        tk.Label(row, text=title + ":", width=20, anchor="w", font=("sans-serif", 9)).pack(
            side="left"
        )
        value = tk.Label(row, text="", anchor="w", font=("monospace", 10, "bold"))
        value.pack(side="left", fill="x", expand=True)
        return value

    # -- the live window ---------------------------------------------------

    def open_window(self) -> None:
        if self.child is not None and self.child.poll() is None:
            return
        self.generation += 1
        self.child = subprocess.Popen(
            [sys.executable, "-u", str(Path(__file__).resolve()), "--window"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            cwd=ROOT,
        )
        threading.Thread(
            target=self.read, args=(self.child, self.generation), daemon=True
        ).start()
        self.reopen.config(state="disabled")
        self.add("The live window is open.", "guide")

    def read(self, child: subprocess.Popen, generation: int) -> None:
        for line in child.stdout:
            self.lines.put((generation, line.rstrip("\n")))
        self.lines.put((generation, None))

    def pump(self) -> None:
        try:
            while True:
                generation, line = self.lines.get_nowait()
                if line is None:
                    if generation == self.generation:
                        self.add("The live window closed.", "guide")
                        self.reopen.config(state="normal")
                        self.holding.config(text="nothing", fg="#1b7f3b")
                else:
                    self.take(line)
        except queue.Empty:
            pass
        self.root.after(30, self.pump)

    # -- what arrives ------------------------------------------------------

    def take(self, line: str) -> None:
        step = STEPS[self.index].key if self.index < len(STEPS) else "done"
        self.log.write(f"{time.monotonic() - self.started:9.3f} {step:16} {line}\n")
        self.log.flush()
        if line.startswith(RAW):
            self.count["raw"] += 1
            if self.show_raw.get():
                self.add(line, "raw")
        elif line.startswith(WINDOW):
            text = line[len(WINDOW) :]
            first = text.split(":")[0]
            if first in ("LIVE", "PAUSED", "WAITING", "FINISHING", "TYPING"):
                colour = {"LIVE": "#1b7f3b", "PAUSED": "#555555"}.get(first, "#9a6700")
                self.bar.config(text=text, fg=colour)
            elif not text.startswith("This area"):
                bad = "not supported" in text or "Nothing was typed" in text
                self.note.config(text=text, fg="#b42318" if bad else "#202020")
                if "not supported" in text:
                    self.count["unsupported"] += 1
            self.add(line, "window")
        elif line.startswith("Keys"):
            self.count["keys"] += line != "Keys   (let go)"
            self.sent.config(text=line)
            self.add(line, "keys")
        elif line.startswith("Mouse"):
            held = line.split("holding ")[1].split(",")[0] if "holding" in line else ""
            self.holding.config(
                text=held or "nothing", fg="#b42318" if held else "#1b7f3b"
            )
            self.sent.config(text=line)
            move = "holding" not in line and "wheel" not in line
            self.count["wheel"] += "wheel" in line
            self.count["moves"] += move
            self.add(line, "mouse", replace=move and self.last_was_move)
            self.last_was_move = move
            self.tally()
            return
        else:
            self.add(line, "guide")
        self.last_was_move = False
        self.tally()

    def tally(self) -> None:
        count = self.count
        text = (
            f"{count['keys']} keys, {count['wheel']} wheel steps, "
            f"{count['moves']} pointer moves"
        )
        if count["unsupported"]:
            text += f", {count['unsupported']} 'not supported'"
        self.counts.config(text=text, fg="#b42318" if count["unsupported"] else "#202020")

    def add(self, line: str, tag: str, replace: bool = False) -> None:
        text = self.text
        text.config(state="normal")
        if replace and not self.show_moves.get():
            text.delete("end-2l", "end-1l")
        text.insert("end", line + "\n", tag)
        text.config(state="disabled")
        text.see("end")

    def clear(self) -> None:
        self.text.config(state="normal")
        self.text.delete("1.0", "end")
        self.text.config(state="disabled")
        self.last_was_move = False

    # -- the steps ---------------------------------------------------------

    def show_step(self) -> None:
        self.count = {"keys": 0, "wheel": 0, "moves": 0, "raw": 0, "unsupported": 0}
        self.clear()
        self.notes.delete(0, "end")
        if self.index >= len(STEPS):
            self.show_summary()
            return
        step = STEPS[self.index]
        before = self.results.get(step.key)
        self.heading.config(text=step.title)
        marked = f"   (marked {RESULTS[before['result']]})" if before else ""
        self.progress.config(text=f"Step {self.index + 1} of {len(STEPS)}{marked}")
        self.do.config(text=step.do)
        self.expect.config(text=step.expect)
        if before:
            self.notes.insert(0, before["notes"])
        self.sent.config(text="")
        self.tally()
        self.marker(f"--- step {step.key}")

    def marker(self, text: str) -> None:
        self.log.write(f"{time.monotonic() - self.started:9.3f} {'':16} {text}\n")
        self.log.flush()

    def mark(self, result: str) -> None:
        if self.index >= len(STEPS):
            return
        step = STEPS[self.index]
        notes = self.notes.get().strip()
        self.results[step.key] = {"result": result, "notes": notes, **self.count}
        self.marker(f"--- {step.key}: {result} {notes}")
        self.save()
        self.go(self.index + 1)

    def go(self, index: int) -> None:
        self.index = max(0, min(index, len(STEPS)))
        self.show_step()

    def show_summary(self) -> None:
        tally = {name: 0 for name in RESULTS}
        lines = []
        for step in STEPS:
            done = self.results.get(step.key)
            if done:
                tally[done["result"]] += 1
            mark = RESULTS[done["result"]] if done else "Not done"
            notes = f"   {done['notes']}" if done and done["notes"] else ""
            lines.append(f"{mark:9} {step.title}{notes}")
        self.heading.config(text="Finished")
        self.progress.config(
            text=f"{tally['pass']} passed, {tally['fail']} failed, {tally['skip']} skipped"
        )
        self.do.config(text="Close this window. Use Back to change an answer first.")
        self.expect.config(text=f"Saved in {self.folder}")
        for line in lines:
            self.add(line, "keys" if line.startswith("Fail") else "mouse")

    def save(self) -> None:
        rows = [
            {"step": step.key, "title": step.title, **self.results[step.key]}
            for step in STEPS
            if step.key in self.results
        ]
        path = self.folder / "results.json"
        path.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")

    def close(self) -> None:
        if self.child is not None and self.child.poll() is None:
            self.child.terminate()
        self.marker("--- guide closed")
        self.log.close()
        self.root.destroy()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--window", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "--from",
        dest="start",
        choices=[step.key for step in STEPS],
        help="the step to begin at",
    )
    arguments = parser.parse_args()
    if arguments.window:
        return run_window()
    try:
        import tkinter as tk
    except ImportError:
        print("Error: Tk is missing. Run python scripts/doctor.py.", file=sys.stderr)
        return 1
    folder = ROOT / "private" / "trials" / time.strftime("%Y-%m-%d-%H%M%S")
    folder.mkdir(parents=True)
    start = [step.key for step in STEPS].index(arguments.start) if arguments.start else 0
    guide = Guide(tk, folder, start)
    print(f"Saving to {folder}")
    guide.root.mainloop()
    print(f"Saved in {folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

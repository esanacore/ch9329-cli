"""Live mode tests: what each key sends, and that it always stops cleanly."""

import signal
import sys
import threading
from types import SimpleNamespace

import pytest

from ch9329_cli import device, live
from ch9329_cli.device import Ch9329, NoReplyError, ReleaseError
from ch9329_cli.keymap import ALT, CTRL, SHIFT
from ch9329_cli.live import KeySender, LiveKeyboard, SameComputerError

from fake_chip import FakeChip

VK_A, VK_B, VK_BACKSPACE, VK_SHIFT = 0x41, 0x42, 0x08, 0x10
A, B, BACKSPACE = 0x04, 0x05, 0x2A


class RecordingSender:
    """Stands in for KeySender and records the strokes."""

    def __init__(self):
        self.busy = False
        self.strokes = []

    def send(self, stroke):
        self.strokes.append(stroke)


@pytest.fixture
def sender():
    return RecordingSender()


@pytest.fixture
def keyboard(sender):
    return LiveKeyboard(sender, lambda: False)


@pytest.mark.parametrize(
    ("tk_state", "modifiers"),
    [
        (0, 0),
        (0x0001, SHIFT),
        (0x0004, CTRL),
        (0x20000, ALT),
        (0x20005, SHIFT | CTRL | ALT),
        (0x0002 | 0x0008 | 0x40000, 0),  # Caps Lock, Num Lock, extended key
    ],
)
def test_modifiers_are_sent_with_the_key(sender, keyboard, tk_state, modifiers):
    assert keyboard.key_down(VK_A, tk_state)
    assert sender.strokes == [(modifiers, A)]


def test_a_modifier_alone_sends_nothing(sender, keyboard):
    assert keyboard.key_down(VK_SHIFT, 0)
    assert sender.strokes == []


def test_an_unknown_key_sends_nothing_and_is_reported(sender, keyboard):
    assert not keyboard.key_down(0xE7, 0)
    assert sender.strokes == []


def test_a_held_key_repeats_only_while_the_board_keeps_up(sender, keyboard):
    keyboard.key_down(VK_BACKSPACE, 0)
    keyboard.key_down(VK_BACKSPACE, 0)
    sender.busy = True
    keyboard.key_down(VK_BACKSPACE, 0)
    assert sender.strokes == [(0, BACKSPACE)] * 2


@pytest.mark.parametrize("lock_key", [0x14, 0x90, 0x91])
def test_a_held_lock_key_is_sent_once(sender, keyboard, lock_key):
    for _ in range(5):
        keyboard.key_down(lock_key, 0)
    assert len(sender.strokes) == 1


def test_fast_typing_is_never_dropped(sender, keyboard):
    sender.busy = True
    for key in (VK_A, VK_B):
        keyboard.key_down(key, 0)
        keyboard.key_up(key)
    keyboard.key_down(VK_A, 0)
    assert sender.strokes == [(0, A), (0, B), (0, A)]


def test_losing_focus_forgets_held_keys(sender, keyboard):
    sender.busy = True
    keyboard.key_down(VK_A, 0)
    keyboard.focus_lost()
    keyboard.key_down(VK_A, 0)
    assert sender.strokes == [(0, A)] * 2


def test_stops_before_sending_if_the_board_moves_to_this_computer(sender):
    here = [False]
    keyboard = LiveKeyboard(sender, lambda: here[0])
    keyboard.key_down(VK_A, 0)
    here[0] = True
    with pytest.raises(SameComputerError):
        keyboard.key_down(VK_B, 0)
    assert sender.strokes == [(0, A)]


def reports(fake):
    """The key code in each keyboard report, with 0 for a release."""
    return [raw[7] for raw in fake.injected]


def test_sender_presses_and_releases_in_order(monkeypatch):
    monkeypatch.setattr(device.time, "sleep", lambda seconds: None)
    fake = FakeChip()
    sender = KeySender(Ch9329(fake))
    sender.send((0, A))
    sender.send((0, B))
    sender._strokes.join()
    assert not sender.busy
    sender.close()
    assert reports(fake) == [A, 0, B, 0]


def test_closing_finishes_the_current_key_and_drops_the_rest(monkeypatch):
    pressed, let_go = threading.Event(), threading.Event()

    def hold(seconds):
        pressed.set()
        let_go.wait(5)

    monkeypatch.setattr(device.time, "sleep", hold)
    fake = FakeChip()
    sender = KeySender(Ch9329(fake))
    sender.send((0, A))
    sender.send((0, B))
    assert pressed.wait(5)
    assert sender.busy
    threading.Timer(0.05, let_go.set).start()
    sender.close()
    assert reports(fake) == [A, 0]


def test_sender_stops_at_the_first_error():
    fake = FakeChip()
    fake.script = [b""]
    sender = KeySender(Ch9329(fake))
    sender.send((0, A))
    sender.send((0, B))
    sender._thread.join(5)
    sender.close()
    assert isinstance(sender.error, NoReplyError)
    assert reports(fake) == [A, 0, 0]


def test_a_board_error_ends_live_mode(monkeypatch):
    fake = FakeChip()
    fake.script = [b""]

    def window(sender, keyboard, should_stop):
        keyboard.key_down(VK_A, 0)
        sender._thread.join(5)

    monkeypatch.setattr(live, "_show_window", window)
    with pytest.raises(NoReplyError):
        live.run_live(Ch9329(fake), lambda: False)


def test_a_window_error_still_stops_the_sender(monkeypatch):
    senders = []

    def window(sender, keyboard, should_stop):
        senders.append(sender)
        raise KeyboardInterrupt

    monkeypatch.setattr(live, "_show_window", window)
    with pytest.raises(KeyboardInterrupt):
        live.run_live(Ch9329(FakeChip()), lambda: False)
    assert not senders[0]._thread.is_alive()


@pytest.mark.parametrize("ending", [KeyboardInterrupt(), SameComputerError(), None])
def test_a_key_that_may_be_stuck_is_always_reported(monkeypatch, ending):
    monkeypatch.setattr(device.time, "sleep", lambda seconds: None)
    fake = FakeChip()
    fake.script = [None, b"", b"", b""]

    def window(sender, keyboard, should_stop):
        keyboard.key_down(VK_A, 0)
        sender._thread.join(5)
        if ending is not None:
            raise ending

    monkeypatch.setattr(live, "_show_window", window)
    with pytest.raises(ReleaseError):
        live.run_live(Ch9329(fake), lambda: False)


def test_ctrl_c_while_a_key_is_down_still_releases_it(monkeypatch):
    pressed, let_go = threading.Event(), threading.Event()

    def hold(seconds):
        pressed.set()
        let_go.wait(5)

    def window(sender, keyboard, should_stop):
        keyboard.key_down(VK_A, 0)
        assert pressed.wait(5)
        assert not should_stop()
        signal.raise_signal(signal.SIGINT)
        assert should_stop()
        let_go.set()

    monkeypatch.setattr(device.time, "sleep", hold)
    monkeypatch.setattr(live, "_show_window", window)
    before = signal.getsignal(signal.SIGINT)
    fake = FakeChip()
    with pytest.raises(KeyboardInterrupt):
        live.run_live(Ch9329(fake), lambda: False)
    assert reports(fake) == [A, 0]
    assert signal.getsignal(signal.SIGINT) is before


class FakeTk:
    """Stands in for tkinter. ``script`` plays the user once the window is up."""

    def __init__(self, script):
        self.script = script
        self.handlers = {}
        self.labels = []
        self.timers = {}
        self.running = False
        self.destroyed = False

    # The module: tkinter.Tk() and tkinter.Label()
    def Tk(self):
        return self

    def Label(self, root, **options):
        label = SimpleNamespace(options=options, pack=lambda **kwargs: None)
        label.config = options.update
        self.labels.append(label)
        return label

    # The window
    def title(self, text):
        pass

    geometry = title

    def focus_force(self):
        pass

    def wm_frame(self):
        return "0x2a"

    def protocol(self, name, handler):
        self.handlers[name] = handler

    bind = protocol

    def after(self, delay, handler):
        self.timers[len(self.timers)] = handler
        return len(self.timers) - 1

    def after_cancel(self, timer):
        del self.timers[timer]

    def mainloop(self):
        self.running = True
        self.script(self)

    def quit(self):
        self.running = False

    def destroy(self):
        self.destroyed = True

    # What the script can do and see
    def fire(self, name, **event):
        """Run a handler the way Tk does, passing errors to the error hook."""
        try:
            return self.handlers[name](SimpleNamespace(**event))
        except Exception as error:
            self.report_callback_exception(type(error), error, None)

    def tick(self):
        self.timers.pop(max(self.timers))()

    @property
    def status(self):
        return self.labels[0].options["text"].split(":")[0]


@pytest.fixture
def show(monkeypatch, sender):
    """Run the window code with a script, and return the fake window."""
    foreground = [True]
    monkeypatch.setattr(
        live.windows, "is_foreground", lambda window: window == 0x2A and foreground[0]
    )
    monkeypatch.setattr(live.windows, "disable_input_methods", lambda: None)

    def run(script, here=lambda: False, should_stop=lambda: False):
        tk = FakeTk(script)
        tk.foreground = foreground
        monkeypatch.setitem(sys.modules, "tkinter", tk)
        live._show_window(sender, LiveKeyboard(sender, here), should_stop)
        return tk

    return run


def test_window_sends_keys_and_stops_tk_from_using_them(show, sender):
    def script(tk):
        assert tk.fire("<KeyPress>", keycode=VK_A, state=0x0001) == "break"
        assert tk.fire("<KeyRelease>", keycode=VK_A, state=0) == "break"

    tk = show(script)
    assert sender.strokes == [(SHIFT, A)]
    assert tk.destroyed and tk.timers == {}


def test_alt_f4_closes_the_window_and_is_not_sent(show, sender):
    def script(tk):
        tk.fire("<KeyPress>", keycode=0x73, state=0)
        assert tk.running
        tk.fire("<KeyPress>", keycode=0x73, state=0x20000)
        assert not tk.running

    show(script)
    assert sender.strokes == [(0, 0x3D)]


def test_the_close_button_stops_the_loop(show):
    def script(tk):
        tk.handlers["WM_DELETE_WINDOW"]()
        assert not tk.running

    show(script)


def test_an_error_in_a_key_handler_closes_the_window_and_is_raised(show, sender):
    def script(tk):
        tk.fire("<KeyPress>", keycode=VK_A, state=0)
        assert not tk.running

    with pytest.raises(SameComputerError):
        show(script, here=lambda: True)
    assert sender.strokes == []


def test_the_window_checks_regularly_whether_to_stop(show):
    stop = [False]

    def script(tk):
        tk.tick()
        assert tk.running
        stop[0] = True
        tk.tick()
        assert not tk.running

    show(script, should_stop=lambda: stop[0])


def test_the_label_follows_the_real_focus(show, sender):
    def script(tk):
        assert tk.status == "LIVE"
        tk.fire("<KeyPress>", keycode=VK_A, state=0)
        tk.foreground[0] = False
        sender.busy = True
        tk.fire("<FocusOut>")
        assert tk.status == "FINISHING"
        sender.busy = False
        tk.tick()
        assert tk.status == "PAUSED"
        # Tk reports focus here even when Windows refused it.
        tk.fire("<FocusIn>")
        assert tk.status == "PAUSED"
        # The key-up went elsewhere, so this is a new press, not a repeat.
        sender.busy = True
        tk.fire("<KeyPress>", keycode=VK_A, state=0)

    show(script)
    assert sender.strokes == [(0, A)] * 2


def test_an_unsupported_key_is_mentioned_until_the_next_key(show):
    def script(tk):
        tk.fire("<KeyPress>", keycode=0xE7, state=0)
        assert tk.labels[1].options["text"] == live.UNSUPPORTED
        tk.fire("<KeyPress>", keycode=VK_A, state=0)
        assert tk.labels[1].options["text"] == live.HELP

    show(script)


def test_input_methods_are_off_before_the_window_opens(show, monkeypatch):
    order = []
    monkeypatch.setattr(
        live.windows, "disable_input_methods", lambda: order.append("ime off")
    )
    monkeypatch.setattr(FakeTk, "Tk", lambda self: order.append("window") or self)
    show(lambda tk: None)
    assert order == ["ime off", "window"]

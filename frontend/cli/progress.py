"""Threaded progress spinner for the File Organizer CLI.

The backend stages (``Scanner.scan`` / ``Classifier.classify`` /
``Executor.execute``) are single blocking calls with no streaming callback, so a
determinate progress bar is not possible mid-stage without modifying the backend.
Instead we show an animated spinner with elapsed time and a human label — honest
live feedback for an operation of unknown duration (a common pattern in cargo,
npm, …).

Design notes:
  * Writes to **stderr**, so stdout stays clean for ``--report`` output or piping.
  * Disabled on non-TTY streams and when the caller passes ``enabled=False``
    (e.g. ``--quiet``). When disabled it is a cheap no-op.
  * The spinner ticks on a daemon thread; the main thread runs the blocking
    stage call. ``stop()`` joins the thread and clears the line. Because the
    executor is driven with ``quiet=True`` (see ``organize.py``), no other code
    writes to the stream while the spinner is running, so there are no races.
"""

import sys
import threading
import time
from typing import Optional

from .colors import Colorizer, visible_len

_FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
_INTERVAL = 0.08
# generous upper bound on rendered width, used to clear the line cleanly
_CLEAR_PAD = 64


class Spinner:
    """An animated indeterminate spinner.

    Use as::

        sp = Spinner("Scanning…", enabled=show, colorizer=c).start()
        try:
            result = do_blocking_work()
        finally:
            sp.stop()
    """

    def __init__(
        self,
        label: str,
        enabled: bool = True,
        stream=None,
        colorizer: Optional[Colorizer] = None,
    ) -> None:
        self.label = label
        self.enabled = enabled
        self.stream = stream or sys.stderr
        self._color = colorizer
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._start: Optional[float] = None

    # -- lifecycle --
    def start(self) -> "Spinner":
        if not self.enabled:
            return self
        self._start = time.monotonic()
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def stop(self, final: Optional[str] = None) -> None:
        """Stop ticking, clear the line, and optionally print a *final* line."""
        if not self.enabled:
            if final is not None:
                print(final, file=self.stream)
            return
        self._stop_event.set()
        thread = self._thread
        if thread is not None:
            thread.join()
        self._thread = None
        # wipe the spinner line
        self.stream.write("\r" + " " * _CLEAR_PAD + "\r")
        self.stream.flush()
        if final is not None:
            print(final, file=self.stream)

    # -- internals --
    def _run(self) -> None:
        i = 0
        while not self._stop_event.is_set():
            self._render(i)
            i += 1
            # wait() returns early when set, so stop() is responsive
            self._stop_event.wait(_INTERVAL)

    def _render(self, i: int) -> None:
        frame = _FRAMES[i % len(_FRAMES)]
        elapsed = time.monotonic() - (self._start or time.monotonic())
        spin = self._color.cyan(frame) if self._color else frame
        line = f"\r{spin} {self.label} ({elapsed:0.1f}s)"
        # pad to overwrite a possibly longer previous frame/label
        pad = max(0, _CLEAR_PAD - visible_len(line))
        self.stream.write(line + " " * pad)
        self.stream.flush()

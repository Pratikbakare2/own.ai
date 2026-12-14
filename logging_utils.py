"""Crash-safe local logging for own.ai."""
import logging
import traceback
from pathlib import Path

class AppLogger:
    def __init__(self, data_dir):
        data_dir = Path(data_dir)
        data_dir.mkdir(parents=True, exist_ok=True)
        self.logger = logging.getLogger("own.ai")
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False
        if not self.logger.handlers:
            handler = logging.FileHandler(data_dir / "ownai.log", encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
            self.logger.addHandler(handler)
        self._old_hook = None

    def info(self, event, message=""):
        self.logger.info("%s | %s", event, str(message)[:1000])

    def exception(self, event, exc):
        self.logger.error("%s | %s\n%s", event, str(exc)[:1000], traceback.format_exc())

    def install_exception_hook(self):
        import sys
        if self._old_hook is None:
            self._old_hook = sys.excepthook
        def hook(exc_type, exc_value, exc_tb):
            self.logger.critical("UNHANDLED_EXCEPTION | %s", "".join(
                traceback.format_exception(exc_type, exc_value, exc_tb)))
            if self._old_hook:
                self._old_hook(exc_type, exc_value, exc_tb)
        sys.excepthook = hook

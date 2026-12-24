"""Reusable Qt worker for keeping model and I/O calls off the GUI thread."""
from PySide6.QtCore import QThread, Signal


class FunctionWorker(QThread):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, function, *args, **kwargs):
        super().__init__()
        self.function = function
        self.args = args
        self.kwargs = kwargs

    def run(self):
        try:
            result = self.function(*self.args, **self.kwargs)
        except Exception as error:
            self.failed.emit(str(error))
        else:
            self.succeeded.emit(result)

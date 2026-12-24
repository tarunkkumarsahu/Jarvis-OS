"""Launch the JARVIS desktop application by default.

Use --cli only when explicitly requesting the legacy terminal interface.
"""
import logging
from pathlib import Path
import sys

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(PROJECT_ROOT / ".env")


def main():
    if "--cli" in sys.argv:
        from core.jarvis import Jarvis
        Jarvis().start()
        return

    log_directory = PROJECT_ROOT / "logs"
    log_directory.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=log_directory / "jarvis-desktop.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        encoding="utf-8",
    )

    try:
        from PySide6.QtWidgets import QApplication, QMessageBox
        from interface.app import JarvisWindow

        app = QApplication(sys.argv)
        app.setApplicationName("JARVIS OS")
        app.setOrganizationName("JARVIS")
        window = JarvisWindow()
        window.show()
        return app.exec()
    except Exception as error:
        logging.exception("JARVIS desktop startup failed")
        try:
            from PySide6.QtWidgets import QApplication, QMessageBox
            app = QApplication.instance() or QApplication(sys.argv)
            QMessageBox.critical(
                None,
                "JARVIS could not start",
                f"{error}\n\nSee logs/jarvis-desktop.log for details.",
            )
        except Exception:
            print(f"JARVIS desktop startup failed: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

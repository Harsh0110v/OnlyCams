import logging
import sys

from PyQt6.QtWidgets import QApplication

from main_window import MainWindow


def configure_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler("gesture_control.log", encoding="utf-8"),
        ],
    )


def main():
    configure_logging()
    logger = logging.getLogger(__name__)
    logger.info("Starting Gesture Control application")

    app = QApplication(sys.argv)
    app.setApplicationName("Gesture Control")

    try:
        window = MainWindow()
        window.show()
    except Exception:
        logger.exception("Fatal error while starting the application")
        raise

    sys.exit(app.exec())


if __name__ == "__main__":
    main()

import sys
import logging
from PyQt6.QtWidgets import QApplication
from database import init_db
from utils.logger import setup_logging

def main():
    logging.basicConfig(level=logging.INFO,
                        format='%(asctime)s - %(levelname)s - %(message)s',
                        handlers=[
                            logging.FileHandler('logs/application.log'),
                            logging.StreamHandler()
                        ])
    init_db()
    app = QApplication(sys.argv)
    print("Application started. Main window not yet implemented.")
    sys.exit(app.exec())

if __name__ == '__main__':
    main()
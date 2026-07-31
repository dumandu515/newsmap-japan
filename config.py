import os


BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(BASE_DIR, "logs")

DATABASE_PATH = os.path.join(DATA_DIR, "newsmap.db")

APP_HOST = "0.0.0.0"
APP_PORT = int(os.environ.get("PORT",5000))
APP_DEBUG = False

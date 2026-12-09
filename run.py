from app import create_app
from config import runtime_options

app = create_app()


if __name__ == "__main__":
    app.run(**runtime_options())

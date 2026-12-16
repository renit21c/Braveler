"""Build a clean runtime archive using only the application's required files."""
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
FILES = (
    "app.py", "requirements.txt", "Procfile", ".python-version", ".streamlit/config.toml",
    "core/__init__.py", "core/catalog.py", "core/chatbot.py", "core/retrieval.py",
    "core/planner.py", "core/trip_tools.py", "core/adaptive.py",
    "components/__init__.py", "components/trips.py",
    "assets/styles.css", "assets/bandung.svg", "assets/logo.svg", "assets/fonts/LICENSE",
    *(f"assets/fonts/files/poppins-latin-{weight}-normal.woff2" for weight in (400, 500, 600, 700)),
    "data/destinations.csv", "data/transportation.csv", "data/travel_zones.csv",
)


def build(destination):
    inputs = {}
    for name in FILES:
        source = ROOT / name
        if source.resolve() != source or not source.is_file():
            raise ValueError(f"File tidak tersedia atau berupa tautan: {name}")
        data = source.read_bytes()
        if re.search(rb"AIza[0-9A-Za-z_-]{35}|-----BEGIN [A-Z ]*PRIVATE KEY-----", data):
            raise ValueError(f"Periksa data rahasia di {name}")
        inputs[name] = data
    destination.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(destination, "w", ZIP_DEFLATED) as archive:
        for name, data in inputs.items():
            archive.writestr(name, data)
    with ZipFile(destination) as archive:
        if archive.testzip() or set(archive.namelist()) != set(FILES):
            raise ValueError("Arsip tidak valid")
    print(f"{destination.name} · {len(inputs)} file")


if __name__ == "__main__":
    build(ROOT / "dist" / "Braveler-deploy.zip")

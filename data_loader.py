
import json
import zipfile
from pathlib import Path

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"


def load_json(filename):
    # First check normal JSON file
    path = DATA_DIR / filename

    if path.exists():
        with open(path, "r", encoding="utf-8") as file:
            data = json.load(file)
        return extract_list(data, filename)

    # If JSON is inside ZIP, read it directly
    for zip_path in DATA_DIR.glob("*.zip"):
        try:
            with zipfile.ZipFile(zip_path, "r") as archive:
                for name in archive.namelist():
                    if name.endswith("/" + filename) or name == filename:
                        with archive.open(name) as file:
                            data = json.load(file)
                        print("Loaded from ZIP:", name)
                        return extract_list(data, filename)
        except Exception as e:
            print("ZIP error:", e)

    print("Dataset file missing:", filename)
    return []


def extract_list(data, filename):
    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        for key in ["restaurants", "dishes", "intents", "data"]:
            if isinstance(data.get(key), list):
                return data[key]

    print("Invalid dataset format:", filename)
    return []


def load_dataset():
    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")
    intents = load_json("intents.json")

    print("Restaurants:", len(restaurants))
    print("Dishes:", len(dishes))
    print("Test intents:", len(intents))

    return restaurants, dishes, intents

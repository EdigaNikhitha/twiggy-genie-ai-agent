
import json
from pathlib import Path

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"

def load_json(filename):
    path = DATA_DIR / filename

    if not path.exists():
        print(f"Dataset file missing: {path}")
        return []

    with open(path, "r", encoding="utf-8") as file:
        data = json.load(file)

    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        for key in ["restaurants", "dishes", "intents", "data"]:
            if key in data and isinstance(data[key], list):
                return data[key]

    return []

def load_dataset():
    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")
    intents = load_json("intents.json")

    print("Restaurants:", len(restaurants))
    print("Dishes:", len(dishes))
    print("Test intents:", len(intents))

    return restaurants, dishes, intents

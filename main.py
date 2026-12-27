
def safe_dish(dish, profile):
    diet = profile.get("diet", "veg").lower()

    veg_type = dish.get("veg_type", "").lower()

    if diet == "veg" and veg_type != "veg":
        return False

    if diet == "jain" and (
        veg_type != "veg" or not dish.get("jain_friendly", False)
    ):
        return False

    profile_allergens = [
        a.lower() for a in profile.get("allergens", [])
    ]

    dish_allergens = [
        a.lower() for a in dish.get("allergens", [])
    ]

    if any(a in dish_allergens for a in profile_allergens):
        return False

    return True

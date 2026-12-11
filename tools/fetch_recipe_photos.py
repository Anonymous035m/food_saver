"""
Re-download the recipe photographs in app/static/images/recipes.

The photographs are committed to the repository, so the app never needs
this script at runtime -- it is here to record exactly where each
picture came from and to let the set be rebuilt or extended.

Every picture is from Wikimedia Commons under a licence that permits
reuse. Each was chosen by eye from a shortlist, not taken blindly from
the top of a search, because a search for "tomato soup" also returns
soup advertisements and empty bowls. The choices are listed in CHOICES
below; CREDITS.md next to the images carries the photographer and
licence of each.

    python tools/fetch_recipe_photos.py
"""

import io
import json
import os
import re
import time
import urllib.parse
import urllib.request

from PIL import Image, ImageOps

API = "https://commons.wikimedia.org/w/api.php"
UA = "FoodSaverRecipeImageFetcher/1.0 (student project; local use)"

OUT = os.path.join(os.path.dirname(__file__), "..", "app",
                   "static", "images", "recipes")

# Twice the 400x210 the card shows, so the picture stays sharp on a
# high-density screen but each file stays well under 100 KB.
WIDTH, HEIGHT = 800, 420

# recipe name -> the Commons file chosen for it.
CHOICES = {
    "Vegetable Fried Rice":        "File:Veg fried rice 2.jpg",
    "Banana Walnut Bread":         "File:Banana bread slices.jpg",
    "Tomato and Basil Soup":       "File:Tomato soup, Turkish style.jpg",
    "Mixed Vegetable Curry":       "File:A popular Bengali vegetable curry made of Potatoes and Mattars.jpg",
    "French Toast":                "File:French toast 001.jpg",
    "Paneer Bhurji":               "File:Homemade Paneer Bhurji.jpg",
    "Fruit Smoothie Bowl":         "File:Smoothie bowlin (Unsplash).jpg",
    "Garlic Butter Mushrooms":     "File:Sautéed mushrooms, served in puff pastry with a garlic & mozzarella cheese sauce.jpg",
    "Spinach and Cheese Omelette": "File:FoodOmelete.jpg",
    "Bread Upma":                  "File:Upma of Corn.jpg",
    "Apple Cinnamon Porridge":     "File:Granola oatmeal with soymilk flickr user daisybush.jpg",
    "Curd Rice":                   "File:Curd Rice.jpg",
    "Vegetable Sandwich":          "File:Vegetable Sandwich - Kolkata 2013-09-24 3218.JPG",
    "Carrot Halwa":                "File:Delicious Gajar Ka Halwa.jpg",
    "Chicken Stir Fry":            "File:Ginger chicken (3168342551).jpg",
}

_last = [0.0]


def fetch(url, gap=2.0, tries=4):
    """One request, spaced out and retried, so Commons is not hammered."""
    for attempt in range(tries):
        wait = gap - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 503) and attempt < tries - 1:
                time.sleep(5 * (attempt + 1))
                continue
            raise


def slugify(name):
    """"Tomato and Basil Soup" -> "tomato-and-basil-soup". Matches app.utils."""
    return re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")


def main():
    os.makedirs(OUT, exist_ok=True)
    for recipe, title in CHOICES.items():
        params = urllib.parse.urlencode({
            "action": "query", "titles": title, "prop": "imageinfo",
            # A 1280px rendering, not the original: Commons asks
            # automated clients for a listed thumbnail size, and the
            # originals here run to tens of megabytes.
            "iiprop": "url", "iiurlwidth": "1280",
            "format": "json", "formatversion": "2",
        })
        info = json.loads(fetch(f"{API}?{params}"))
        source = info["query"]["pages"][0]["imageinfo"][0]["thumburl"]

        image = Image.open(io.BytesIO(fetch(source)))
        image = ImageOps.exif_transpose(image).convert("RGB")
        # Centre crop to the card's shape and scale in one step; this
        # never stretches the picture.
        image = ImageOps.fit(image, (WIDTH, HEIGHT),
                             method=Image.LANCZOS, centering=(0.5, 0.5))

        path = os.path.join(OUT, f"{slugify(recipe)}.jpg")
        image.save(path, "JPEG", quality=80, optimize=True, progressive=True)
        print(f"{os.path.basename(path):<32} {os.path.getsize(path) // 1024:>4} KB")


if __name__ == "__main__":
    main()

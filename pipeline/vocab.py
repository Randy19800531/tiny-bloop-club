"""Closed vocabulary the generator may use. Anything outside it is rejected by the safety gate,
which keeps every video inside art the renderer can draw and content that is safe for ages 4-6."""

ICONS = [
    "circle", "square", "triangle", "star", "heart", "sun", "moon", "cloud", "flower",
    "apple", "fish", "car", "rocket", "house", "tree", "cat", "duck",
]

COLORS = {
    "red": (235, 64, 52), "orange": (255, 146, 36), "yellow": (255, 205, 40),
    "green": (66, 189, 86), "blue": (52, 130, 246), "purple": (150, 90, 220),
    "pink": (255, 120, 180), "brown": (150, 100, 60),
}

# default natural colour for each icon when the scene does not specify one
ICON_DEFAULTS = {
    "circle": "blue", "square": "orange", "triangle": "green", "star": "yellow",
    "heart": "red", "sun": "yellow", "moon": "yellow", "cloud": "blue", "flower": "pink",
    "apple": "red", "fish": "orange", "car": "red", "rocket": "purple", "house": "orange",
    "tree": "green", "cat": "orange", "duck": "yellow",
}

SCENE_TYPES = ["title", "show", "count", "color", "compare", "pattern", "sing", "outro"]

# Formats the writer can choose between for the body of the video (keeps the feed varied)
BODY_FORMATS = ["count", "color", "compare", "pattern", "show", "sing"]

# Words / names that must never appear in a script, title, description or tag.
# Covers brands, characters and channels (we make ORIGINAL content only) plus unsafe topics.
DENY_NAMES = [
    "bluey", "peppa", "cocomelon", "paw patrol", "baby shark", "pinkfong", "mickey", "minnie",
    "disney", "pixar", "marvel", "spiderman", "spider-man", "batman", "superman", "mario",
    "luigi", "nintendo", "pokemon", "pokémon", "pikachu", "sonic", "minecraft", "roblox",
    "fortnite", "frozen", "elsa", "anna and", "moana", "encanto", "bingo", "heeler", "sesame",
    "elmo", "cookie monster", "barney", "teletubbies", "thomas the tank", "peppa pig", "hello kitty",
    "sanrio", "lego", "barbie", "hot wheels", "gabby", "dora", "spongebob", "nickelodeon",
    "ms rachel", "miss rachel", "blippi", "mr beast", "mrbeast", "skibidi", "huggy wuggy",
    "poppy playtime", "five nights", "among us", "labubu", "bluey's", "super why", "daniel tiger",
    "wiggles", "little baby bum", "super simple", "kidz bop", "taylor swift", "bts",
    "youtube", "tiktok", "instagram", "facebook", "google", "amazon", "netflix",
]
DENY_UNSAFE = [
    "kill", "die", "dead", "death", "blood", "gun", "knife", "weapon", "scary", "scared", "monster",
    "ghost", "zombie", "witch", "demon", "devil", "hell", "stupid", "dumb", "ugly", "hate", "fight",
    "hit ", "punch", "cry", "crying", "alone", "lost", "hurt", "sick", "medicine", "doctor says",
    "pill", "alcohol", "beer", "wine", "cigarette", "smoke", "drug", "sex", "naked", "kiss",
    "money", "buy", "sale", "price", "subscribe", "like and", "click", "link", "website", ".com",
    "download", "app store", "sponsor", "promo", "follow us", "comment below", "tell your parents",
    "ask your parents", "don't tell", "secret", "stranger", "address", "phone number", "password",
    "god ", "jesus", "allah", "politic", "election", "war ", "bomb", "fire!", "burn", "poison",
]

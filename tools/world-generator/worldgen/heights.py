"""How tall an object is when nothing says.

Library objects carry their own ``heightM`` and the catalogue prompt asks for
one. This is for the templates that come without: older plans, and props
written in code.
"""
import re

# the first row with a word of the name decides
WORDS = (
    (0.02, "rug carpet mat runner"),
    (0.05, "puddle stain markings tracks"),
    (0.45, "stool bench log footstool ottoman stump basket"),
    (0.6, "bush shrub fern flowers flowerbed rubble chest sack trough campfire firepit"),
    (6.0, "tree oak pine birch willow elm fir spruce palm maple"),
    (4.0, "streetlight streetlamp lamppost"),
    (0.75, "table desk"),
    (0.6, "bed cot nightstand"),
    (0.9, "chair counter sofa couch barrel crate workbench sink stove altar"),
    (1.8, "shelf shelves bookcase bookshelf wardrobe cabinet locker cupboard "
          "rack statue signpost armoire fridge"),
)
DEFAULT = 1


def guess(template):
    """Metres, from the last word of the template's name that is known here
    (a "table lamp" is no table, a "tree stump" no tree)."""
    for word in reversed(re.findall(r"[a-z]+", template.name.lower())):
        for height, words in WORDS:
            if word in words.split() or word.rstrip("s") in words.split():
                return height
    return DEFAULT

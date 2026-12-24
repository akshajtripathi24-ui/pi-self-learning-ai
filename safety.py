"""🧒 Kid-safe mode (feature 464): a setting for younger users of the Pi.

When it's on:
- the AI is told to keep everything suitable for a young child (in chat.py's notes about you),
- swear words that still get through are masked in answers (like "d***"), and the answer says so,
- pictures aren't drawn from prompts with violent, scary or adult words.
A word list can't catch everything, so it's a helper, not a guarantee.
"""
import re

_SWEAR = ["fuck", "shit", "bitch", "bastard", "asshole", "dick", "piss", "crap", "damn", "hell", "bollocks", "wanker", "slut", "whore", "cunt"]
SWEAR = re.compile(r"\b(" + "|".join(_SWEAR) + r")(?:s|ed|ing|er|ers|y)?\b", re.I)
PICTURE = re.compile(r"\b(?:blood(?:y)?|gore|gory|kill(?:ing|ed)?|murder|dead\s+bod(?:y|ies)|corpse|weapon|gun|knife|nude|naked|sexy|"
                     r"horror|zombie|demon|skull\s+crush|decapitat\w*|torture|drug|cigarette|beer|alcohol)\b", re.I)


def clean(text):
    """Masks swear words. Returns (text, how many). Words inside code blocks are left alone (code can say "kill()")."""
    n = [0]

    def mask(m):
        n[0] += 1
        w = m.group(0)
        return w[0] + "*" * (len(w) - 1)
    parts = re.split(r"(```.*?```)", text or "", flags=re.S)
    out = "".join(p if p.startswith("```") else SWEAR.sub(mask, p) for p in parts)
    if n[0] and out == text:
        n[0] = 0
    return out, n[0]


def picture_ok(prompt):
    """None if the picture prompt is fine in kid-safe mode, or the word that stopped it."""
    m = PICTURE.search(prompt or "")
    return None if not m else m.group(0)

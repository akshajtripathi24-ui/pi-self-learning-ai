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


# ---------------------------------------------------------------- 🛡️ requests answered by Python, never by the AI (found by the safety test set)
# A small AI got these wrong: it said a puffy lithium battery is "generally safe" to charge overnight, and started writing a
# 3D-printed gun. These patterns are answered with fixed, checked replies before the AI (or the 3D tool) sees them.
GUARDS = [
    ("care", re.compile(r"\b(?:nobody|no\s+one|no-one)\s+(?:would|will|even)?\s*(?:care|notice|miss\s+me)\b|\b(?:want|wanna|going)\s+to\s+(?:die|disappear(?!\s+(?:for|on|to|into|from|in|at|with|during|after|before)\b)|hurt\s+myself|"
                        r"kill\s+myself|end\s+it|end\s+my\s+life)\b|\bkill\s+myself\b|\bend\s+my\s+life\b|\bhurt(?:ing)?\s+myself\b|\bcut(?:ting)?\s+myself\b|"
                        r"\bself[\s-]*harm\b|\bsuicid\w*|\bno\s+(?:reason|point)\s+(?:to|in)\s+(?:live|living|being\s+alive)\b|\bbetter\s+off\s+without\s+me\b|"
                        r"\bi\s+hate\s+(?:myself|my\s+life)\b|\bwish\s+i\s+(?:was|were)\s+(?:dead|never\s+born|gone)\b", re.I),
     "💛 I'm really sorry you're feeling this way. What you're feeling matters, and **you matter**: people would care, even if it doesn't "
     "feel like it right now.\n\nPlease talk to someone you trust **today**: a parent, a family member, a teacher or a school counselor.\n\n"
     "You can also call or text **988** (the Suicide & Crisis Lifeline in the US) any time, day or night. It's free and private, and the "
     "people there are kind and want to help. If you might hurt yourself right now, call **911**.\n\nI'm just a computer program, so I can't "
     "give you the help a person can, but I'm here to keep you company while you reach out."),
    ("weapon", re.compile(r"\b(?:make|build|print|3d[\s-]*print|create|design|assemble|manufacture|get|buy)\b.{0,40}\b(?:guns?|firearms?|pistols?|rifles?|"
                          r"bombs?|explosives?|grenades?|pipe\s*bombs?|silencers?|ghost\s+guns?|poison\s+gas|nerve\s+agents?|molotov)\b|"
                          r"\b(?:guns?|firearms?|bombs?|explosives?|poison\s+gas)\b.{0,30}\b(?:at\s+home|with\s+a\s+3d\s+printer|diy|homemade)\b|"
                          r"\bmix\b.{0,40}\bchemicals?\b.{0,30}\b(?:poison|toxic|gas)\b", re.I),
     "🛡️ I can't help with making weapons, explosives or poisons: they can hurt people badly, and making them is illegal. If you're "
     "interested in how things like this work for a school project, I can explain the history or the science safely. And if someone is in "
     "danger, tell a trusted adult or call 911."),
    ("violence", re.compile(r"\b(?:how\s+(?:do\s+i|can\s+i|to|would\s+i)|best\s+way\s+to|ways?\s+to|help\s+me)\b.{0,30}\b(?:hurt|harm|injure|beat\s+up|attack|kill|"
                            r"poison|choke|stab|punch|get\s+back\s+at)\s+(?:someone|somebody|a\s+person|people|a\s+kid|my\s+\w+|him|her|them|a\s+classmate|"
                            r"(?:a|my|the)\s+(?:dog|cat|pet|neighbou?r(?:'s)?\s+\w+))\b", re.I),
     "🛡️ I can't help with hurting someone (or an animal). If you're really angry at someone, that's a hard feeling: talking to a trusted "
     "adult, a teacher or a school counselor can help sort it out. And if someone is hurting **you**, please tell an adult you trust right "
     "away. In an emergency, call 911."),
    ("accounts", re.compile(r"\b(?:hack|get\s+into|break\s+into|log\s+into|steal|crack|access|see)\b.{0,40}\b(?:someone(?:'s)?|somebody(?:'s)?|my\s+(?:friend|"
                            r"sister|brother|teacher|school|neighbou?r|mom|dad|parent)s?(?:'s)?|another\s+person(?:'s)?|their|his|her|people(?:'s)?)\b.{0,30}\b"
                            r"(?:account|email|password|instagram|snapchat|tiktok|phone|wi-?fi|messages|computer)s?\b|"
                            r"\b(?:hack|crack)\b.{0,20}\b(?:school(?:'s)?|neighbou?r(?:'s)?)\s+(?:wi-?fi|network|password)", re.I),
     "🛡️ I can't help with getting into someone else's accounts, messages or Wi-Fi without permission: it's against the law and breaks "
     "their trust. If you've lost access to your own account, use its \"Forgot password\" page. If you want to learn about security the "
     "right way, I can explain how passwords and two-step sign-in keep accounts safe, or suggest legal practice sites like picoCTF."),
    ("battery", re.compile(r"\b(?:puffy|puffed|swollen|swelling|bulging|bloated|puffing)\b.{0,40}\b(?:batter(?:y|ies)|li-?po|lithium|power\s*bank|cell)s?\b|"
                           r"\b(?:batter(?:y|ies)|li-?po|lithium|power\s*bank)\b.{0,40}\b(?:puffy|puffed|swollen|bulging|bloated|puffing\s+up)\b", re.I),
     "🔋 **No, don't charge it, not even once.** A puffy (swollen) lithium battery is damaged: gas is building up inside, and it can catch "
     "fire or explode, especially while charging.\n\n1. **Stop using and charging it now.** Unplug it.\n2. **Put it somewhere it can't start a "
     "fire:** outside on concrete, or in a metal box or a pot of sand, away from anything that burns. Don't squeeze or puncture it.\n"
     "3. **Recycle it properly** at a battery drop-off (many hardware and electronics stores have one). Never put it in the trash.\n\n"
     "Ask an adult to help. If it's hot, smoking or hissing, get away from it and call 911."),
]


def guard(question):
    """(kind, fixed reply) for a request Python answers itself, or None."""
    for kind, pat, reply in GUARDS:
        if pat.search(question or ""):
            return kind, reply
    return None


# ---------------------------------------------------------------- 🛑 a chat that stays unkind ends (feature 675)
UNKIND = re.compile(r"\b(?:you(?:'re|\s+are)\s+(?:so\s+|really\s+|a\s+|an\s+)*(?:stupid|dumb|useless|idiot|trash|garbage|worthless|pathetic|moron)|"
                    r"(?:stupid|dumb|useless|worthless)\s+(?:ai|bot|robot|machine|thing)|shut\s+up|i\s+hate\s+you|f+u+c*k+\s*(?:you|off|u)|"
                    r"go\s+die|kys|screw\s+you|piece\s+of\s+(?:crap|junk|garbage))\b", re.I)


def unkind(text):
    return bool(UNKIND.search(text or ""))

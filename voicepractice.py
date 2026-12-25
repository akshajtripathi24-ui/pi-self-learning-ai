"""🗣️ Language practice by voice (feature 391).

Pi AI says a phrase in the language you're learning, you say it back, Whisper writes down what it heard (in that
language), and Python compares it word by word: which words it heard right, which it missed, and a score. The starter
phrases were written and checked by hand; "AI-written phrases" (more of them, or other languages) come from the AI and
can have mistakes, so they're marked.
"""
import difflib
import random
import re
import unicodedata

LANGS = {"es": "Spanish", "fr": "French", "de": "German", "it": "Italian", "pt": "Portuguese", "hi": "Hindi", "ja": "Japanese", "zh": "Chinese"}
PHRASES = {   # (phrase, what it means): everyday beginner phrases
    "es": [("Hola, ¿cómo estás?", "Hi, how are you?"), ("Me llamo Ana.", "My name is Ana."), ("¿Dónde está la biblioteca?", "Where is the library?"),
           ("Tengo dos hermanos.", "I have two brothers."), ("Me gusta jugar al fútbol.", "I like to play soccer."), ("¿Qué hora es?", "What time is it?"),
           ("Quiero un vaso de agua, por favor.", "I want a glass of water, please."), ("Hoy hace mucho calor.", "It's very hot today."),
           ("Mi color favorito es el azul.", "My favourite colour is blue."), ("Mañana voy a la escuela.", "Tomorrow I'm going to school."),
           ("¿Cuánto cuesta esto?", "How much does this cost?"), ("Muchas gracias por tu ayuda.", "Thank you very much for your help.")],
    "fr": [("Bonjour, comment ça va ?", "Hello, how are you?"), ("Je m'appelle Paul.", "My name is Paul."), ("Où est la gare ?", "Where is the train station?"),
           ("J'ai douze ans.", "I'm twelve years old."), ("J'aime beaucoup les chats.", "I really like cats."), ("Quelle heure est-il ?", "What time is it?"),
           ("Je voudrais un croissant, s'il vous plaît.", "I would like a croissant, please."), ("Il fait beau aujourd'hui.", "The weather is nice today."),
           ("Ma sœur est très gentille.", "My sister is very kind."), ("Nous allons au parc demain.", "We're going to the park tomorrow."),
           ("Combien ça coûte ?", "How much does it cost?"), ("Merci beaucoup pour ton aide.", "Thank you very much for your help.")],
    "de": [("Hallo, wie geht es dir?", "Hi, how are you?"), ("Ich heiße Lena.", "My name is Lena."), ("Wo ist der Bahnhof?", "Where is the train station?"),
           ("Ich habe einen Hund.", "I have a dog."), ("Ich spiele gern Fußball.", "I like playing soccer."), ("Wie spät ist es?", "What time is it?"),
           ("Ich möchte ein Glas Wasser, bitte.", "I'd like a glass of water, please."), ("Heute ist es sehr kalt.", "It's very cold today."),
           ("Mein Bruder ist zehn Jahre alt.", "My brother is ten years old."), ("Morgen gehe ich in die Schule.", "Tomorrow I'm going to school."),
           ("Wie viel kostet das?", "How much does that cost?"), ("Vielen Dank für deine Hilfe.", "Thank you very much for your help.")],
    "it": [("Ciao, come stai?", "Hi, how are you?"), ("Mi chiamo Marco.", "My name is Marco."), ("Dov'è la stazione?", "Where is the station?"),
           ("Ho un gatto nero.", "I have a black cat."), ("Mi piace la pizza.", "I like pizza."), ("Che ore sono?", "What time is it?"),
           ("Vorrei un bicchiere d'acqua, per favore.", "I'd like a glass of water, please."), ("Oggi fa molto caldo.", "It's very hot today."),
           ("Domani vado a scuola.", "Tomorrow I'm going to school."), ("Quanto costa questo?", "How much does this cost?"),
           ("Grazie mille per il tuo aiuto.", "Thanks a lot for your help."), ("Il mio colore preferito è il verde.", "My favourite colour is green.")],
    "pt": [("Olá, tudo bem?", "Hi, how's it going?"), ("Meu nome é João.", "My name is João."), ("Onde fica a biblioteca?", "Where is the library?"),
           ("Eu tenho uma irmã.", "I have a sister."), ("Eu gosto de jogar futebol.", "I like to play soccer."), ("Que horas são?", "What time is it?"),
           ("Quero um copo de água, por favor.", "I want a glass of water, please."), ("Hoje está muito quente.", "It's very hot today."),
           ("Amanhã eu vou à escola.", "Tomorrow I'm going to school."), ("Quanto custa isso?", "How much does this cost?"),
           ("Muito obrigado pela ajuda.", "Thanks a lot for the help."), ("Minha cor favorita é azul.", "My favourite colour is blue.")],
}
PHRASE_SCHEMA = {"type": "object", "properties": {"phrase": {"type": "string"}, "meaning": {"type": "string"}}, "required": ["phrase", "meaning"]}


def _plain(text):
    """Lowercase, no accents or punctuation: "¿Cómo estás?" and "como estas" match (Whisper's accents and commas vary)."""
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.findall(r"\w+", t)


def next_phrase(lang, seen=(), llm=None):
    """{"phrase", "meaning", "checked"}: a hand-checked phrase, or an AI-written one (checked=False) when they've all been done."""
    left = [p for p in PHRASES.get(lang, []) if p[0] not in seen]
    if left:
        p, m = random.choice(left)
        return {"phrase": p, "meaning": m, "checked": True}
    if not llm:
        raise ValueError("You've practised every starter phrase. Turn on AI-written phrases for more.")
    import json
    raw = llm.chat([{"role": "system", "content": "You write ONE short, everyday beginner sentence (4 to 8 words) in %s for a student to say "
                                                  "out loud, and its English meaning. Use correct spelling and accents." % LANGS[lang]},
                    {"role": "user", "content": "A new sentence, different from: " + "; ".join(list(seen)[-8:])}],
                   max_tokens=80, temperature=0.9, schema=PHRASE_SCHEMA)
    d = json.loads(raw)
    return {"phrase": d["phrase"].strip()[:120], "meaning": d["meaning"].strip()[:160], "checked": False}


def check(target, heard):
    """How well what Whisper heard matches the phrase: {"score" (0-100), "words": [[word, heard_ok]], "missed", "extra"}."""
    t, h = _plain(target), _plain(heard)
    sm = difflib.SequenceMatcher(None, t, h, autojunk=False)
    ok = set()
    for a, b, n in sm.get_matching_blocks():
        ok.update(range(a, a + n))
    for i, w in enumerate(t):                      # a nearly-right word counts ("estas"/"esta"): Whisper and accents differ
        if i not in ok and any(difflib.SequenceMatcher(None, w, x).ratio() >= 0.8 for x in h):
            ok.add(i)
    shown = re.findall(r"[\w'’-]+", target)
    words = [[shown[i] if i < len(shown) else w, i in ok] for i, w in enumerate(t)]
    score = round(100 * len(ok) / max(1, len(t)))
    return {"score": score, "words": words, "missed": [w for w, good in words if not good],
            "extra": [w for w in h if w not in t][:5], "heard": heard,
            "say": "Perfect!" if score == 100 else "Great, almost!" if score >= 75 else "Good try. Listen again and repeat." if score >= 40 else "Let's try that one again."}

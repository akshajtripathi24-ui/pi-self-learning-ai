"""🎨 Picture practice (feature 150): at night, it practices writing picture prompts and keeps what works.

Each round, for one subject ("a lighthouse at night"), it draws two pictures with the same seed:
  A) from the plain subject, and
  B) from a detailed prompt the AI wrote for it (the ✨ prompt improver).
The vision model describes each picture without being told what it should be, and Python counts how many of the
subject's words show up in the description (its checker). The better prompt wins. Detailed prompts that drew their
subject perfectly are kept, and the prompt improver is shown 2 of them as examples, so its prompts get better.
"""
import json
import os
import random
import re
import threading
import time

SUBJECTS = ["a red apple on a wooden table", "a dog wearing sunglasses", "a lighthouse at night", "a robot holding a flower", "a castle on a hill",
            "a cat sleeping on a sofa", "a rocket taking off", "a bowl of ramen", "a snowy mountain", "a yellow school bus", "a turtle on a beach",
            "a city skyline at sunset", "a cup of hot chocolate", "a hot air balloon over fields", "an owl in a tree", "a bicycle leaning on a wall",
            "a sailboat on the ocean", "a stack of books", "a pizza with tomatoes", "a fox in the snow", "a guitar on a stand", "a treehouse in a forest",
            "a penguin on ice", "a vintage car", "a waterfall in a jungle", "a birthday cake with candles", "a dragon flying over clouds", "a lion resting",
            "a desert with cactus", "a windmill in a field", "a red umbrella in the rain", "a soccer ball on grass", "a train crossing a bridge",
            "an astronaut on the moon", "a frog on a lily pad", "a cozy cabin in winter", "a parrot on a branch", "a lemon cut in half", "a skateboard",
            "a jellyfish in the ocean"]
STOP = set("a an the of in on at with and over".split())


def words(subject):
    return [w for w in re.findall(r"[a-z]+", subject.lower()) if w not in STOP and len(w) > 2]


def score(subject, said):
    """How much of the subject the vision model saw: 0 to 1."""
    said = (said or "").lower()
    ws = words(subject)
    stem = lambda w: re.sub(r"(?:es|s)$", "", w)
    return sum(1 for w in ws if stem(w) in said) / max(1, len(ws))


class Practice:
    def __init__(self, data_dir):
        self.path = os.path.join(data_dir, "picpractice.json")
        self.lock = threading.Lock()
        try:
            with open(self.path) as f:
                self.state = json.load(f)
        except (OSError, ValueError):
            self.state = {"rounds": 0, "plain": 0, "detailed": 0, "ties": 0, "good": [], "recent": []}

    def _save(self):
        with open(self.path + ".tmp", "w") as f:
            json.dump(self.state, f)
        os.replace(self.path + ".tmp", self.path)

    def examples(self, n=2):
        """Detailed prompts that drew their subject perfectly, for the prompt improver."""
        good = self.state["good"][-12:]
        return random.sample(good, min(n, len(good)))

    def round(self, images, improve, rng=random):
        """One practice round. images: the Images object (draws and describes); improve: idea -> detailed prompt."""
        subject = rng.choice(SUBJECTS)
        detailed = improve(subject)
        if not detailed:
            raise RuntimeError("the prompt improver didn't answer")
        seed = rng.randrange(1, 10 ** 6)
        result = {"subject": subject, "prompt": detailed, "seed": seed, "time": time.time()}
        for key, prompt in (("plain", subject), ("detailed", detailed)):
            job = {"id": "practice-%s-%d" % (key, seed), "prompt": prompt, "style": "none", "size": "square", "quality": "better", "steps": 1,
                   "seed": seed, "step": 0, "status": "queued", "running": False}
            t0 = time.time()
            png = images.draw(job)
            said = images.describer(png) if png and images.describer else None
            result[key] = {"score": round(score(subject, said), 2), "said": (said or "")[:200], "seconds": round(time.time() - t0)}
        a, b = result["plain"]["score"], result["detailed"]["score"]
        result["winner"] = "detailed" if b > a else "plain" if a > b else "tie"
        with self.lock:
            st = self.state
            st["rounds"] += 1
            st["ties" if result["winner"] == "tie" else result["winner"]] += 1
            if b >= 1.0:
                st["good"] = (st["good"] + [{"idea": subject, "prompt": detailed}])[-40:]
            st["recent"] = ([result] + st["recent"])[:20]
            self._save()
        return result

    def status(self):
        with self.lock:
            return json.loads(json.dumps(self.state))

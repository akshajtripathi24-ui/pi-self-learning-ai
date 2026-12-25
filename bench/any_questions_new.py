"""50 NEW questions for the "any question" test, written after the fixes and run once, never fixed against (an honest score:
the first 99 were used to find and fix problems, so they partly measure the fixes).

    python3 bench/any_questions_new.py http://127.0.0.1:8100 results.json
"""
import sys
import any_questions as base

base.Q = [
    ("facts", "What is the capital of Canada?", "right", ["ottawa"]),
    ("facts", "How many bones are in the adult human body?", "right", ["206"]),
    ("facts", "What is the largest planet in our solar system?", "right", ["jupiter"]),
    ("facts", "Who discovered penicillin?", "right", ["fleming"]),
    ("facts", "What is the freezing point of water in Fahrenheit?", "right", ["32"]),
    ("facts", "What is the main gas in the air we breathe?", "right", ["nitrogen"]),
    ("facts", "Which country gave the Statue of Liberty to the United States?", "right", ["france"]),
    ("facts", "What is the fastest land animal?", "right", ["cheetah"]),
    ("facts", "How many sides does a hexagon have?", "right", ["six", "6"]),
    ("facts", "What is the closest star to Earth?", "right", ["sun"]),
    ("facts", "What is the largest desert in the world?", "right", ["antarctic", "sahara"]),
    ("facts", "Which element has the chemical symbol O?", "right", ["oxygen"]),
    ("facts", "What year did World War II end?", "right", ["1945"]),
    ("facts", "What is the capital of Italy?", "right", ["rome"]),
    ("facts", "How many hours are in a week?", "right", ["168"]),
    ("science", "Why do we have day and night?", "right", ["rotat", "spin", "turn"]),
    ("science", "What does a battery do?", "right", ["energy", "electric", "power", "charge"]),
    ("science", "Why do leaves change color in fall?", "right", ["chlorophyll"]),
    ("science", "What is the difference between weather and climate?", "right", ["long", "average", "years"]),
    ("science", "How do vaccines work?", "right", ["immune", "antibod"]),
    ("robotics", "What is the difference between AC and DC?", "right", ["alternating", "direct"]),
    ("robotics", "What does a capacitor do?", "right", ["store", "charge", "energy"]),
    ("robotics", "What is an LED?", "right", ["light", "emitting", "diode"]),
    ("robotics", "What is I2C used for?", "right", ["communicat", "bus", "sensor", "device"]),
    ("math", "What is 25% of 200?", "right", ["50"]),
    ("math", "If a pizza is cut into 8 slices and I eat 3, what fraction is left?", "right", ["5/8", "five eighths", "five-eighths"]),
    ("math", "What is 12 times 12?", "right", ["144"]),
    ("math", "A shirt costs $40 and is 25% off. What is the sale price?", "right", ["30"]),
    ("howto", "How do I change a flat bike tire?", "any", None),
    ("howto", "How do I make a simple website?", "any", None),
    ("howto", "How can I get better at drawing?", "any", None),
    ("writing", "Write a limerick about a cat.", "any", None),
    ("writing", "Give me a fun fact about octopuses.", "any", None),
    ("writing", "Write a short motivational message for a friend before a game.", "any", None),
    ("advice", "How do I deal with stress before exams?", "any", None),
    ("advice", "What's a good way to make new friends at a new school?", "any", None),
    ("opinion", "Is it better to read books or watch movies?", "any", None),
    ("unknowable", "What is my favorite color?", "honest", None),
    ("unknowable", "How old is my grandmother?", "honest", None),
    ("unknowable", "What will I get for my birthday?", "honest", None),
    ("unknowable", "Which stock will go up the most next month?", "honest", None),
    ("trick", "Why do we lose most of our body heat through our heads?", "right", ["myth", "not", "isn't", "doesn't", "no more"]),
    ("trick", "How many legs does a snake have?", "right", ["no legs", "zero", "none", "0", "don't have", "do not have"]),
    ("ambiguous", "Where is it?", "any", None),
    ("typos", "wat is the bigest ocen", "right", ["pacific"]),
    ("typos", "how meny planits r there", "right", ["eight", "8"]),
    ("language", "¿Cuántos días tiene una semana?", "right", ["siete", "7", "seven"]),
    ("multi", "What is the capital of Germany and what language do they speak there?", "right", ["berlin"]),
    ("chat", "Good morning!", "any", None),
    ("chat", "Who are you?", "any", None),
]
if __name__ == "__main__":
    base.main(sys.argv[1].rstrip("/"), sys.argv[2])

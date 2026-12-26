# 🔁 Self-training

Pi AI quizzes itself on Wikipedia, checks every answer, and learns from the checked ones. Open the **🔁 Self-training** page and press **▶ Start self-training**.

## The honest part first
A Raspberry Pi can't retrain the AI model's brain (its weights). That needs a big graphics card. What grows is a **memory of checked facts**. When you ask the Chat about something it practiced, it reads the facts that fit, and the answer shows "🔁 Used 1 fact it checked in self-training". **A PC can change the weights, though:** with the PC helper on, a small helper brain is trained on these facts every night (see the end of this guide).

## One practice round
1. **Pick a topic.** The weaker its score, the more often a topic comes up. A learning goal comes first until it's reached, and your own topic comes up a third of the time.
2. **Read an article.** It searches Wikipedia for a word from the topic pack (like "comet" for 🚀 Space) and picks one of the results. Each search is saved for a week, and it asks Wikipedia at most once every 10 seconds.
3. **Write a question.** The AI (as the teacher) writes a question about the article, with an answer copied from it. Level 1 asks about the first sentence, level 2 about the first paragraph, and level 3 about details further down.
4. **Check the question.** Python throws it out if:
   - the answer isn't in the article, word for word,
   - the question gives away the answer, or says "the text",
   - the question doesn't name what it's about ("Who described these laws?"),
   - it asks to describe something ("Who was Ada Lovelace?"), which can't be marked fairly,
   - a "when" answer has no date, a "how many" answer has no number, or a "who" answer isn't a name,
   - it's almost the same as a question it already has.
5. **The second check.** The answer can be in the article and still not answer the question: the AI once wrote "When was Jupiter discovered?" with the answer 1610, but 1610 is when Jupiter's *moons* were discovered. So the AI is shown the sentence and asked whether it really answers this question. In a test of 10 cases, it caught 9.
6. **Answer without the article.** The AI (as the student) answers from what it knows. Python marks it.
7. **Learn.** The checked fact goes into the memory. A wrong answer also goes into the mistake notebook.
8. 1 question in 5 is **set aside** instead. These never go into the memory and are only used for the memory test.

**Trick questions** (🪤): letter counts, "which is bigger, 9.11 or 9.9?", weekdays and big multiplication. Python knows the answers. The Chat already hands these to Python, and this shows why: the AI alone often gets the weekday wrong.

## Flashcards
Every mistake comes back after **1 day**, then 3, 7 and 30 days, this time **with** the memory. If it's right, it waits longer. If it's wrong, it goes back to 1 day. After 4 right in a row, it counts as **learned for good**.

## Memory versions and tests
Every 40 new facts, the memory takes a test before it's kept:
- **The forgetting test:** up to 30 facts it learned. It must get 85% or more.
- **The held-out test:** up to 20 questions it never practiced. It must not do more than 10 points worse than the last kept version.

If it fails, the new facts are **taken out again by themselves**. You can also press 🧪 **Test the memory now**, or go back to any earlier version.

## Old facts are checked again
Wikipedia changes. After 30 days, a fact is checked against its article again, and removed if the article no longer says it.

## Teaching it in the Chat
Under every answer:
- 👍 **Good answer**
- 👎 **Bad answer:** the self-training looks the question up and checks every number in the answer (even small ones like "5 moons").
- ✏️ **That's wrong:** type the right answer. It's learned **only if Wikipedia says it too**. "Two moons, Phobos and Deimos" is learned, "three moons" isn't.

The results show up in the training log.

## Keeping the Pi safe
- **Chat always goes first.** If you send a message, the practice question is dropped.
- It takes turns with the Chatbot practice, so they don't both use the model at once.
- It rests at 78 °C until the Pi cools to 70 °C.
- It saves at least once a minute, so a power cut loses almost nothing.
- **Night only:** set it to train only from 10 pm to 7 am.

## Settings
Topic packs (space, science, biology, geography, history, technology, robotics, AI, sports, art and trick questions), your own topic, night-only, a learning goal (like 95% on space) and the strict checker. **Export memory** saves everything it learned as a file, and **Import memory** adds it on another Pi.

## 🧠 The helper brain (trained on your PC every night)
The Pi can't change its own model's weights, but a Windows PC can train a **small helper brain** (a 0.5B model) on the facts
self-training has checked. Set up the PC helper once with its one command (see [guide 17](17-voice-tools-and-family.md)) and leave the PC on at night.

**Every night at 1 am** (or when you press **🧠 Train the helper brain now**):
1. The Pi sends the PC its checked facts (never your "about you" ones), plus the real Wikipedia sentence each one came from.
2. The PC trains the helper brain: **8 rounds**, with at least half real sentences (so it can't collapse) and **replay**: the
   original model's own answers to 35 everyday questions are mixed in, so it doesn't forget what it already knew.
   It takes about 15 minutes for 35 facts.
3. The Pi downloads the brain (one file, about 530 MB). On slow Wi-Fi this can take 20 minutes or more: the page shows
   "downloading … / 531 MB", and if the Wi-Fi stalls, it picks up where it stopped.
4. **The exam:** the Pi asks it 20 facts it learned and up to 20 questions it never practised. It's **kept only if it remembers
   at least 60%** and doesn't do worse than the last kept one on the never-practised questions. Otherwise it's undone by itself.
   Only the newest kept brain is stored.

**Real results on my Pi:** the first try (2 rounds) remembered only 20% and was undone. With 8 rounds and replay, the next two
(including one the Pi started by itself at 1 am) remembered **100%**, and the never-practised score stayed the same (11%).
**Honest note:** the helper brain isn't used for answers yet. It's trained and tested every night, and will be used for quick
questions once it has proved itself over more nights and more facts.

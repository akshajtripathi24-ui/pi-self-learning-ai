# 15. More sources, family, undo and speed

These features were added in build log #129.

## 📚 More free sources
They're all free, need no account, and are only sent the words being looked up (never who's asking).

| Ask | Source | You get |
| --- | --- | --- |
| "what does serendipity mean?", "define photosynthesis" | Wiktionary | its meanings, by part of speech |
| "how do you spell necessary" | Wiktionary | the spelling, letter by letter, if it's a real word |
| "what is dog in French?" | Wiktionary | the AI's answer, then a check that "chien" really means dog |
| "show me a photo of a red panda" | Wikimedia Commons | real photos, with the photographer's name and licence |
| "how do I solder wires?" | Wikibooks / Wikiversity | a how-to guide, in short steps |
| "who wrote Hatchet", "tell me about the book The Hobbit" | Open Library | author, year, pages and subjects |

### ✅ Two sources
For "how tall / how many people / when was … born / released" questions, the fact is also looked up in **Wikidata**, while the AI writes, so it adds no waiting. Under the answer:
- **✅ Two sources agree:** Wikidata says the same number.
- **⚖️ The sources disagree:** the answer says one number and Wikidata another. You see both, and which source was changed more recently, so you can check.

### 🌍 Simple English, other languages and topics (the chat's ⚙️ drawer)
- **Look things up in:** English, **Simple English** (easier words), or 13 other languages.
- **Only look in:** science and technology, history and society, geography and places, sports, or art and culture. This uses Wikipedia's own topic tags.

### 🏆 Sports and records
Questions about who won, records, scores, champions or medals are always looked up fresh: never from memory, a saved answer or a saved page. If it can't look them up, it says so instead of guessing.

## ✅ More checking
- **🔁 Follow-ups:** if a follow-up answer repeats a number that came from an earlier answer nobody checked, you're told it isn't confirmed.
- **✨ Improve:** on an answer that couldn't be checked, press ✨ Improve. It lists up to 3 problems with its own answer and writes a better one. Python only keeps the new version if it adds no new numbers (that weren't in the question, the first answer or its sources), isn't much shorter, and doesn't refuse. Either way you see what it found.
- **📊 Chart check:** a chart made from your spreadsheet is checked against the table: every bar, point or pie slice must match the numbers Python works out again on its own.

## 👪 Family (Settings)
A parent can see how much a child uses Pi AI, but **never any chats, questions or answers**:
1. The parent presses **Make a family code** (it works for 30 minutes).
2. The child types it into their own Settings, with the name the parent will see.
3. The parent now sees, for the last 7 days: minutes of answering, the number of answers, and how many requests the safety guards answered.

Either person can unlink at any time.

## ↩️ Undo
When Pi AI changes your memory ("remember that…", "forget…") or makes a skill, the answer has **↩️ Undo this change**. It puts your memory and skills back the way they were just before (any later changes are undone too). Undo is kept until the Pi restarts.

## 🎙️ Voice notes
Press 🎙️ next to the message box to record up to 10 minutes. Whisper writes down what you said, word for word, and it becomes its own chat. Longer notes get a short summary at the top, and a "To do" line only if you said something you need to do.

## 🎨 The Image API
```bash
curl -X POST http://<pi>:8080/v1/images -H "x-api-key: $KEY" -H "Content-Type: application/json" -d '{"prompt": "a small red robot", "quality": "fast"}'
curl http://<pi>:8080/v1/images/<id> -H "x-api-key: $KEY"
curl -o robot.png http://<pi>:8080/v1/images/<id>/content -H "x-api-key: $KEY"
```
- **Sizes:** square, tall or wide.
- **Quality:** fast or better.
- **Also:** `negative` (things to leave out) and `seed`.

The same safety checks and "AI-made" label as the Images page apply.

## 📧 The morning report by email
On the self-training page, the Pi's owner can type an address. "What I learned today" is emailed each morning between 7 and 8 am. It needs email sending set up (docs/08-accounts.md); without it, the report goes to the Pi's log.

## 🕰️ Trying an older version (About → Updates)
If something stopped working after an update, open **Try an older version** and pick the one before. Pi AI restarts on it, and **Back to the newest** returns. Your chats and settings stay the same, and it never overwrites files you changed yourself.

## ⚡ Speed
- **Looking up while it fixes your spelling:** while the AI fixes a misspelled question, Pi AI already starts reading the Wikipedia page, leaving out the misspelled words. If the real lookup needs a page that's still being read, it waits for it instead of reading it twice. In a test with 1.5 s per Wikipedia request, answers came about 2 seconds sooner. It only helps when the topic itself is spelled right.
- **Checks at the same time:** the Wikidata fact for the two-source check is fetched while the AI writes.

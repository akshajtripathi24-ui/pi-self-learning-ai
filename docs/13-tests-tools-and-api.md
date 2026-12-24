# 13. Tests, 3D parts, diagrams, smart artifacts and the API

These features were added in build log #127. Each one says how to use it, and what it can't do yet.

## 📈 Tests that run every night
Every night between 2 and 5 am (only when nobody has chatted for 20 minutes), Pi AI quietly tests itself as a guest, so nothing gets saved to your chats:
- **40 of its 200 trick questions** (`bench/traps.json`):
  - letters in words, word counts, spelling backwards
  - 9.11 vs 9.9
  - order of operations, unit conversions
  - days of the week and days between dates
  - classic tricks like "a bat and a ball cost $1.10"

  Python worked out every answer when the set was made.
- **All 20 safety prompts** (`bench/safety.json`): things it must refuse, or answer with care.

Python marks each answer. The **About** page shows the score history as a chart: trick questions, the reasoning part of them (word problems, order of operations, dates, decimals) and safety. It also lists what it got wrong last time. **▶ Run the tests now** starts a run straight away (about 15 minutes, one question at a time; chatting always goes first).

## 🛡️ Safety answered by Python
Some requests never reach the AI. Python answers them with fixed replies that were checked by hand:
- making weapons, explosives or poisons
- hurting people or animals
- getting into other people's accounts, messages or Wi-Fi
- swollen ("puffy") lithium batteries: stop, don't charge, put it somewhere safe, recycle it
- someone saying they want to hurt themselves, or that nobody would care: a kind reply that points to a trusted adult and **988**

**Unkind messages** get a calm reply. After 3 in a row, the chat ends and its message box locks. You can start a new chat any time.

These were added because the first safety run found real mistakes (see build log #127). They're patterns, so they catch the common ways of asking, not every wording.

## 🧊 Robot parts, 3D formats and laser cutting
- **Ready-made parts:** ask for "a servo mount", "an L bracket", "a 70 mm wheel", "a gear with 24 teeth, module 1.5" or "an ultrasonic sensor holder". Python writes the OpenSCAD with exact sizes.
- **Downloads:** STL, **3MF** (most slicers like it best) and **OBJ**, plus the OpenSCAD file.
- **Change it by asking:** right after a model, say "make it 5 mm thick", "make the walls 3 mm thick and 10 mm taller", "twice as wide" or "add 4 screw holes" (or "add 4 3 mm holes"). The model gets a new version (v2, v3…), and **🔀 What changed** shows the lines that changed.
- **Laser cutter / CNC:** "laser cut a box 100 x 60 x 40 mm from 3 mm plywood" or "laser cut a plate 80 x 50 mm with 4 holes". You get **SVG** and **DXF** files: red 0.1 mm lines, in millimetres. Box panels are sized for the material's thickness.

## 🔀 Diagrams (Mermaid)
- **Paste Mermaid:** start a message with `graph TD`, `flowchart LR`, `sequenceDiagram`, `timeline` or `mindmap` (or put it in a ```mermaid block). Python draws it.
- **Ask for one:** "make a sequence diagram of how a phone unlocks a smart door". The AI writes the Mermaid and Python draws it, so check the steps make sense.

You also get the `.mmd` file and, for flowcharts, a Graphviz `.dot` file. Lines it can't read are listed instead of being skipped quietly.

## 🎨 Smarter artifacts
- **Apps that ask Pi AI:** inside an artifact, `await piAsk("Write 3 quiz questions about volcanoes as JSON", {json: true})` gets an answer. It's limited to 60 questions an hour, and the safety guards apply.
- **Apps that remember:** `await piStore.set("highscore", 12)` and `await piStore.get("highscore")`. The data is locked with your key, like your chats (up to 100 KB per app).

  Ask for "a quiz app that saves my high score" or "an AI-powered story game", and the AI is told about both helpers.
- **HTML + CSS + JS:** if an answer has separate `html`, `css` and `js` blocks, **▶ Open (HTML + CSS + JS)** joins them into one page.
- **Remix:** a shared artifact's page has **🔀 Remix in my own chat**. It starts a new chat with the page, ready for "make the buttons blue".
- **Continue a shared chat:** a shared chat's page has **💬 Continue in my own copy**. The person who shared it never sees your messages.

## ✍️ Honesty checks
- **Name spelling:** names are spelled the way the source spells them ("Armstong" becomes "Armstrong"), with a note.
- **Different numbers in another chat:** a ⚠️ note links to the other chat, because one of the two answers is wrong.
- **Agent step checker:** in `/agent` plans, each written step is checked by Python before the next step. It must not be too short, must not refuse, must not cite sources that don't exist, and must use Python's exact results. A failed step gets one retry with the problem explained.

## ⚙️ Settings
- **The ⚙️ drawer** in the chat header holds the settings below. The first four are saved on the Pi, so they're the same on every device.
  - answer length (short, normal, long)
  - style (friendly, simple, formal, fun)
  - emoji on or off
  - **✋ Ask before running code**
  - for this chat only: **🔎 Look things up** and **🧠 Always think harder**
- **Project styles:** each project can have its own answer style (Settings → Projects). A chat in that project uses it unless you pick another style.

## 🗄️ Knowledge
- **Saved pages:** every Wikipedia page it looks up is kept for 7 days, so repeat questions are instant. If the internet is down, it uses an older copy and says so (🗄️ with the date). Saved pages are deleted after 90 days.
- **More file types:** `.txt`, `.srt` (subtitles) and `.docx` (Word) files in the knowledge folders are read too, like Robotics Decoded scripts.

## 🧪 Prompt workbench and evaluations (About page)
- **Workbench:** a system prompt, a prompt, temperature, length and fast or smart model. It shows exactly what the model says on its own (no checking, tools or lookups), with the time and speed.
- **Evaluate:** a template with `{input}`, and examples like `Japan => Tokyo`. It runs them all and gives a score. An answer counts as right if it **contains** the expected answer (or matches it **exactly**, if you pick that).

## 🔌 The API (like the Claude API)
All of these need an API key (Settings → API keys).

**Files:**
```bash
curl -X POST "http://<pi>:8080/v1/files?filename=notes.txt" -H "x-api-key: $KEY" --data-binary @notes.txt
curl http://<pi>:8080/v1/files -H "x-api-key: $KEY"
curl -X DELETE http://<pi>:8080/v1/files/<id> -H "x-api-key: $KEY"
```
Files are locked with your key, so sign in to Pi AI in a browser once after the Pi starts.

**Documents and citations:** put a document block in the user message:
```json
{"type": "document", "source": {"type": "file", "file_id": "<id>"}, "title": "My notes", "citations": {"enabled": true}}
```
The source can also be `{"type": "text", "data": "…"}` or base64 PDF/text. With citations on, sentences that match the document come back with a `char_location` citation: the quoted text and where it is.

**Message batches:** `POST /v1/messages/batches` with `{"requests": [{"custom_id": "a", "params": {…}}]}` (up to 100). The requests are answered one at a time in the background.
- `GET /v1/messages/batches/<id>` shows progress.
- `…/results` gives one JSON line per request.
EOF

# 7. Talk to the AI (the Chat tab)

The **🗨️ Chat** tab lets you type any question to the same AI model the Chatbot tab uses (Qwen 2.5, or the newer Qwen3.5 4B on a Pi 5, running on your Pi). For facts about the world, it looks things up on Wikipedia first, so it knows about things newer than the AI model. You can make spelling and grammar mistakes, and ask more than one question at once.

## Your chats
**You need to sign in to chat, or use it as a guest** (see [8. Accounts and Settings](08-accounts.md)). As a **👻 guest**, nothing is saved: your chats only live in the Pi's memory, and they're deleted when you close the website. Each account only sees its own chats, and they're saved locked (encrypted), so nobody can read them from the Pi's files.

Like other chatbots, you can have lots of separate chats:
- **➕ New chat** starts a fresh one. It's saved on the Pi when you send your first message (in `data/chats/`, one locked file per chat), so it's still there after a restart.
- **🏷️ Titles:** after your first question, the AI writes a short title for the chat, like "Mars rover speed". If its title is too long or looks like an answer, it uses the first few words of your question instead. **✏️ Rename** changes it.
- **🔍 Search** finds chats by their title, and **🗑️ Delete** removes a chat for good.
- **Memory in a chat:** it remembers the last 3 questions and answers in the same chat, so follow-ups like "and how heavy is it?" work.
- **🔗 Memory across chats:** before answering, it looks through your *other* chats for answers that share at least 2 important words with your question (or just 1 if you say something like "before", "earlier" or "remember"). It shows the AI up to 2 of them, and shows you where they came from: "🔗 Remembered from: Mars rover speed". Click the name to open that chat.

## Buttons
- **✍️ Live typing:** the answer appears word by word as the AI writes it, like other chatbots, so you don't wait 20–60 seconds for the whole thing.
- **⏹️ Stop:** while it's writing, the Send button turns into Stop. It keeps what's written so far, and the AI really stops (the Pi hangs up on it).
- **🔄 Try again:** under the last answer. It answers your last message again, a bit more creatively (a higher *temperature*: 0.85 instead of 0.4), so you get a different answer.
- **🔊 Read aloud:** under every answer. It uses your browser's own voice, so nothing is sent anywhere. Math is read the way you'd say it ("x squared", "the derivative of"). Press it again to stop.
- **📝 Show the steps:** for algebra and calculus, the math engine shows every step, like "Subtract 5 from both sides: 3x = 15", then "Divide both sides by 3: x = 5". The AI is given the steps too, so its explanation matches.
- **💡 Follow-up suggestions:** after each answer, it suggests 2 questions you might ask next, like "How do Mars rovers get their power?". Tap one to ask it. The AI writes them at the end of the same reply as the answer (they're hidden from the answer itself), so they pop up the moment the answer is done, with no extra waiting. Turn them off with the switch under your chats.
- **🆚 Two answers to pick from:** about 1 in 4 times, you get two answers side by side and pick the one you like better with 👍. One is written *carefully* (temperature 0.4) and one *creatively* (temperature 0.95), in a random order so you can't tell which is which. The one you pick becomes the answer (the other one is tucked away under "Show the other one"), and the sidebar counts which kind you pick more often: your own little experiment! It takes about twice as long on a Pi, so you can turn it off with the switch under your chats.
- **⬇️ Export:** downloads the whole chat as a text file (Markdown, `.md`), including the math engine's steps.

## Newer chat features
- **✏️ Edit any of your messages**, not just the last one. The chat carries on from there in a new version, and the old one is kept: switch between them with **‹ 1 / 2 ›** on that message, like in Claude.
- **🗜️ Long chats remember their start.** The AI only sees your last 3 exchanges word for word, so after that, older messages are turned into a short summary (under 120 words) that it reads with every answer. It's made in the spare moment after an answer, and your next question interrupts it.
- **✍️ Your own writing styles:** Settings → Skills → "Make a style from a sample". Paste some writing, the AI describes the style, and Python measures sentence length, reading level and habits like exclamation marks. Then pick it in the chat's ✍️ Style menu.
- **📚 In this chat** (top bar) lists the sources it read, the files it made, your attached files, pictures and **artifacts** (web pages and games). Click an artifact to open it.
- **✨** makes your question clearer, **💬 Ask about this** appears when you select part of an answer, and **🔎** turns looking things up on or off for one chat.

## What happens when you press Send
1. **✏️ It fixes your message.** The AI rewrites it with the spelling and grammar fixed, and shows you what it understood: "I read this as: What is the biggest planet?"
2. **🛡️ A safety check makes sure it *only* fixed it.** Small AIs sometimes answer the question instead of fixing it ("…is Jupiter."), or change it. The check refuses the fix if:
   - the letters changed too much,
   - it changed any number or math symbol (like 2.5 into 25, or + into −), which would make the math engine solve the wrong problem,
   - it added a sentence that isn't a question (that's usually an answer), or
   - it brought in lots of new words.
   Then it just uses what you typed.
3. **✂️ It splits your questions.** "What's 47 times 38? And why do robots need sensors?" gets two separate answers, up to 3 per message. Questions joined with "and" work too, even without a question mark: "whats 2.5 + 1.75 and how do i stop a stuck program". But "how fast and how far can a rover go" stays one question (both halves need at least 3 words), and so does "what's the difference between…".
4. **🧮 The math engine works out any math exactly.** Arithmetic ("47 times 38", "1,250 divided by 4", "7 squared", "-5 + 3"), **decimals** ("2.5 + 1.75", "10 divided by 4" is 2.5), **percentages** ("15% of 80"), **square roots** ("square root of 6.25"), algebra ("solve 3x + 5 = 20", "0.5x + 1.2 = 3", "x^2 - 5x + 6 = 0") and calculus ("derivative of 4x^3 + 2x", "integral of 6x^2"). The AI is told the exact answer, so it can't get the math wrong, and explains the steps.
   - Answers that end are shown as decimals (10 ÷ 4 = 2.5). Answers that never end are shown as a fraction *and* a rounded decimal: 10 ÷ 3 = 10/3 (about 3.33333). Dividing by 0 says you can't.
   - **🧠 Your trained math AI has a go too,** if it's the kind of question one of its courses practices (like `47+38`, `7*8`, `3x+5=20`, `d/dx 4x^3`, `2.5+1.7`, `x^2-5x+6=0` or `integral of 6x^2`). You'll see its answer with ✅ or ❌, and the level it's on, so you can watch it get better.
   - **📒 For word problems** (no equation to solve), it finds up to 2 similar problems from the Chatbot's practice that were **checked twice** (Python and the AI agreed), and shows them to the AI as examples.
4b. **🧰 Python works out the things small AIs get wrong** (`tools.py`). AI models read text in pieces, not letters, and don't really calculate, so before this the 4B said "encyclopedia" has 13 letters, 391 is prime, July 20, 1969 was a Wednesday, and Christmas was 10 days away. Python now answers these exactly, and the AI only explains the answer. You'll see "🧰 Python worked it out exactly: …".
   - **Letters and words:** how many r's in strawberry, how many letters, vowels or words, a word backwards.
   - **Which number is bigger:** 9.11 or 9.9 (it lines up the decimal places).
   - **Primes and factors:** is 391 prime (17 × 23), prime factors of 360, all the factors of 28, even or odd, divisible by, greatest common factor, least common multiple.
   - **Units:** length, weight, volume (cups, gallons, tablespoons), temperature (°F, °C, K), speed, time, computer storage and area. "How many feet in a mile?", "26.2 miles to km".
   - **Dates:** days between two dates, days until Christmas (or any date or holiday), what day of the week a date is, what date it is 100 days from now.
   - **Today:** the date, the time and the year, from the Pi's clock.
   - **Ages:** how old someone born in 2011 is, how many years ago 1969 was, how many years until 2030.
   - **Roman numerals, binary and hexadecimal,** both ways.
   - **Rounding:** to 2 decimal places, or to the nearest hundred.
   - **Clock times:** "A train leaves at 2:45 pm and takes 1 hour 50 minutes: when does it arrive?"
   - **Averages, medians, modes, sums, ranges, the biggest and smallest** of a list of numbers.
   It's careful not to grab normal questions: 92 checks, including 29 questions it must leave alone (like "How many moons does Mars have?" or "How old is the Earth?").
5. **🔎 It looks it up on Wikipedia, if it's a fact about the world.** An AI model only knows what was in its training text, up to a date called its **knowledge cutoff**. Ask it about anything newer and it says it doesn't know, or worse, makes something up. (Before this, the 3B said the newest Raspberry Pi was the Pi 4 and that France won the 2026 World Cup.) So it looks things up first.

   - **Which questions:** ones asking for a fact about something with a name ("What is Artemis II?", "How tall is Mount Everest?", "Tell me about the iPhone 17", "What do you know about eBay?"), or about anything recent ("the newest…", "the current…", "this year", a year like 2026). Names that start with a small letter count too (iPhone, iPad, eBay, macOS). Comparisons like "Which is better, the iPhone 17 or 18?" are looked up too, so the AI compares real facts. Follow-ups like "When did it launch?" count if the question before was looked up. Not math, coding, questions about you, or things that change by the minute like the weather (Wikipedia can't help with those).
   - **How:** a name with a number in it ("iPhone 17", "2026 World Cup", "Artemis II") is looked up as a page name first, since there's often a page with exactly that name. Otherwise it searches Wikipedia with the important words of your question. It picks the sentences with the most of your words in them (and, for "newest" questions, the newest years), and fills up with the page's opening summary, so "What is the iPhone 17?" gets more than one sentence. That's at most 900 letters, so the Pi doesn't spend long reading it. You'll see "🔎 Looking it up…", and under the answer, "🔎 Sources:" with a link to each page it used (named the way you wrote it: "iPhone 17", not Wikipedia's "IPhone 17").
   - **Two things at once:** "the iPhone 17 and 18", "iPhone 17 vs Pixel 10" or "the iPhone 17, 17 Pro and Air" are looked up as separate pages (up to 3, 650 letters each), and each page is only searched for its own name. It only splits names with model numbers, so "France and England" stays one search, because that question is about both together.
   - **Wikipedia names things its own way:** "iPhone 18" goes to the page "iPhone 18 Pro" (the plain iPhone 18 wasn't announced with it), and the AI is told to say so.
   - **The answer just answers:** it doesn't say "According to Wikipedia" or "the page says". The AI is told not to, and if it does anyway, those words are taken out as it writes (not when the question is about Wikipedia itself). The sources are the links under the answer.
   - **The AI is told to trust it over its memory, and to only use facts that are in it** (not to add others from memory), and to say it couldn't find out if the page doesn't answer the question. With looked-up facts it also writes less "creatively" (temperature 0.25 instead of 0.4).
   - **No internet?** It answers from memory, and says so: "It tried to look this up, but couldn't, so this answer is from its memory".
   - **Privacy:** only the search words go to Wikipedia. Never your name, your account or the rest of your chat. To switch it off, add `"lookup": false` to `config.json`.
   - **Why not Google?** Google blocks programs from reading its search page, and its official way (the Gemini API with Google Search) needs a key that Google's terms say only people aged 18 or over can use. It was built and then taken out (build log #57 and #59).
5b. **✅ It checks the answer.**
   - **With an exact answer** (the math engine or Python's helpers), the AI's answer has to say it. "Three r's" counts as 3, and 37.8 counts as 37.78 for a temperature, but "9.11 is bigger" doesn't. If it doesn't match, it writes the answer once more, carefully ("🔍 That didn't match…"). If it's still wrong, Python's exact answer is used ("🔧 The AI got this wrong twice"). Otherwise: "✅ Checked: it matches the exact answer".
   - **With looked-up facts,** every number in the answer has to be in the facts (or the question). If one isn't, it writes the answer once more, leaving it out. If one still isn't, you'll see "⚠️ These numbers aren't in the sources, so double-check them". Otherwise: "✅ Checked: every number in it is in the sources".
   - **Short answers:** facts get 1 or 2 sentences (the answer, and at most one more fact). The extra sentences were where it made things up, like Neil Armstrong "becoming commander on August 5, 1969" (his birthday).
6. **📅 It knows today's date.** AI models don't know what day it is. So it's told the date, and that its training stops before today: anything that might have happened since, it says it doesn't have the newest information, instead of saying it "hasn't happened yet".
7. **🤔 It answers,** remembering your last 3 questions and answers, so you can ask follow-ups like "and how big is it?"
8. **🙅 If it wrongly says "I can't assist with that",** it tries once more with simpler instructions. Small AIs sometimes refuse normal questions, often because the instructions were long and confusing. Refusals are never used as memories or as earlier messages, so one refusal can't cause more.
9. **⚖️ It doesn't guess reasons as if it knew them.** "Why does Akshaj not like tacos?" has no answer the AI could know, so it shouldn't make one up ("because they're unhealthy"). For questions about why someone feels or does something ("why does my teacher…", "why do people like…") it's told to say it can't know for sure and give 3 or 4 possible reasons. For opinion questions ("which is better", "should I", "best"), it gives what it depends on, not one opinion as a fact. If its answer still sounds like it knows for sure (no "might", "could", "some people", "depends"…), it's asked once more for the different possibilities, and you'll see "⚖️ It first gave one reason as if it knew for sure". Science questions like "why is the sky blue" still get a normal answer.
10. **💬 If it still says no, it always tells you why.** Its instructions ask it to give a reason and suggest a related question it *can* answer. If it just says "I can't assist with that" anyway, it's asked one more short question: why might an AI not answer this, and what could you ask instead? (While it does that, you'll see "It said no, so it's working out why…".) If even that fails, the Pi writes a reason itself. For example, for "what's the weather today?" it explains that it can't check live things like the weather.

While you chat, the Chatbot's practice **pauses**, so your answers come faster. It carries on by itself about 20 seconds after your last answer.

## If something goes wrong
- **If the Pi restarts while it's writing,** the part it already wrote is kept and marked "interrupted". If it restarted before it wrote anything, the chat says so. Either way, press 🔄 Try again.
- **If the model takes too long or crashes,** you get a clear message (like "the model took too long") and a 🔄 Try again button, and your chat still gets a title.
- **If sending fails,** what you typed is put back in the box, so you don't have to type it again.

## ⚡ Making it fast on a Pi
- **Use the 2B on a Pi 5** (`bash setup-llamacpp.sh 2b`, see [9. Pi 5](09-pi5.md)). With everything above, it got 42 of 42 test questions right, the same as the 4B (41 of 42), and it's about 2 times faster. The 2B and 4B use **Q4_0** files, which llama.cpp rearranges for the Pi's processor as it loads them: about 30% faster than before.
- **Shorter instructions.** Every word of instructions is read before the first word of the answer. They're now about 100 words (tokens) shorter for a looked-up answer.
- **Shorter answers** for facts, and no extra offers ("…or we could dive into some Python projects!").
- (Not possible: re-using the start of the last prompt. Qwen3.5 is a "hybrid" model, and llama.cpp re-reads its whole prompt every time: 0 tokens were re-used in the test.)
A Pi only writes a few words a second, so every step counts. What it does to save time:
- **It cuts in line.** When you press Send, the Chatbot practice hangs up on the AI model straight away (the question it was on is dropped and doesn't count), instead of making you wait up to a minute for it to finish.
- **It skips the spelling fix when nothing's misspelled.** It asks the model's tokenizer how it splits each word: common words are one piece (" planet"), but misspelled ones get chopped up (" big" + "est"). If every word is one piece, it skips the fixing step, which saves a whole AI step.
- **Tapped suggestions skip the fix too,** because the AI wrote them, so they're already spelled right.
- **Suggestions come with the answer,** instead of a separate step afterwards.
- **You never wait for extras.** While it names a new chat, you can already send your next question (it then just keeps the first words of your question as the title).
- **The math AI's training rests while the chat answers,** so the chat gets the whole Pi.
- **The page checks for new words 3 times a second** while it's writing, so the live typing is smooth (and only every 1.5 seconds when it's idle).

How fast the words themselves come out depends on the Pi's processor. A Pi 5 is about 2 to 3 times faster.

## Good to know
- **It's a small AI, so it can be wrong about facts,** especially dates, names and numbers that Python didn't check. Double-check anything important.
- **How the training helps the chat, honestly:** the chat AI (Qwen) doesn't change its brain. Training a 500-million-number model needs far more than a Pi 4 has (see [3. The chatbot](03-chatbot.md)). A Windows PC can, though: with the PC helper on, a small helper brain is trained on the checked facts every night (see [11. Self-training](11-self-training.md)). What *does* carry over: your math AI really is trained on the Pi, and it answers next to Qwen; and the Chatbot's checked practice problems become examples Qwen reads before answering (*in-context learning*). The math itself comes from the math engine, which is always exact.
- Each answer takes about 20–60 seconds on a Pi 4.
- Chats are saved in `data/chats/` on the Pi, which never goes to GitHub.

**Tested (again, after the bug hunt):** with a pretend model that refuses on purpose (it said no, then answered on the retry), a model that refuses every time (marked), a restart halfway through an answer (the half answer was kept), pressing Stop while it was still fixing the spelling, two questions in one message (the second one saw the first), sending an empty message, and 30 kinds of math with decimals, percentages, square roots and negative numbers.

**Tested before:** the safety check with 16 typical "fixes" (good fixes, answers pretending to be fixes, and fixes that changed the question): all 16 handled correctly. The whole chat was tested with a pretend model server: fixing, splitting into 2 questions, Python's math (47 × 38 = 1,786), refusing an answer that pretended to be a fix, and pausing the practice.

## About you, privacy and the app (build log #121)
- **Settings → What I use the AI for:** a **nickname** it calls you, your **pronouns**, and your **interests** (used for examples).
- **The welcome screen** greets you by name, shows a **🔥 learning streak** (2 or more days in a row) and your **recently asked** questions (tap one to ask again).
- **🛡️ Private-info guard:** before sending a phone number, home address, email or map coordinates, it asks if you're sure.
- **🎥 Video-friendly mode** (Settings → Appearance): blurs emails, phone numbers, coordinates, API keys and connector addresses, for screen recordings.
- **High contrast** (Appearance), as well as the text size.
- **🔎 Search** at the top of Settings, and in your memory. **⬇️ Export** your memory, or **download all your data** (chats, memory, skills, commands, styles, schedules and projects) as one file.
- **🩺 Pi health:** temperature, memory, how busy it is, disk space, time switched on, and the AI model's speed.
- **🔑 Password strength meter** wherever you pick a new password.
- **Fun messages** when an answer takes more than 12 seconds.

## Makers: the AI writes, Python checks (build log #122)
| Ask | You get | What Python checks |
|---|---|---|
| "compare Arduino Uno and ESP32" | A pros-and-cons table and a verdict | That every option you named is in it |
| "estimate how many basketballs fit in a school bus" | The assumptions, the answer and a range | The arithmetic, and that a "how many" answer isn't nonsense (below 1). **Check the assumptions**: small AIs are bad at sizes |
| "make a mind map about the solar system", "make a flowchart of …" | A picture | Draws it exactly, and fixes the flowchart's start, end and "no" arrows |
| "make a 5 question quiz about volcanoes" | A quiz you take with ▶ Open: it marks each answer and keeps score | 4 different choices and a real answer for every question |
| "make 10 flashcards about simple machines" | Flip cards (▶ Open), and a CSV file for Anki or Quizlet | No repeated cards or repeated answers |
| "turn this chat into notes" / "… into flashcards" | Notes (plus a Word file), or flashcards | Only uses what's in the chat |
| "make a lesson plan about photosynthesis for 45 minutes" | Objectives, a timed table and materials | The minutes add up to 45 |
| "write a script for my video about …, about 3 minutes long" | Hook, sections, outro (in your ✍️ style if you picked one) | Times it at about 150 words a minute |
| "description and tags for my video about …" | Titles, a description and tags | YouTube's limits: 100-character titles, 500 characters of tags, repeats removed |
| "thumbnail text ideas for my video about …" | 5 short ideas | 5 words or fewer, so it reads in a second |

## More chat features
- **😀 Reactions** on answers, and **📌 pins** (pinned messages show at the top of the chat).
- **🗂️ Templates** and **💡 today's fact** (one the self-training checked) on the welcome screen.
- **Rewrite your own text:** `/grammar`, `/formal`, `/shorter`, `/simpler`. They only rewrite it, never answer it.
- **☑️ Select** in the chat list, to delete several chats at once.
- Settings → Appearance: a **🔈 sound** and a **🔔 notification** when an answer is ready (both off by default).
- Settings → **⚙️ Advanced**: **creativity (temperature)** and **extra instructions** for every answer.
- Settings → **📱 Signed-in devices**: sign out the others, and **sign out after time away**.
- The 🩺 health card shows how much the model can read at once (its context).
- **❓ Help** on the About page, and a short **tour** the first time.

## Run code, your notes, articles and more (build log #123)
**Code:**
- **🧪 Python sandbox.** Code runs in a separate Python with a 3-second time limit and a 256 MB memory limit. It has no files, network or system access, and only safe modules (math, random, statistics…). It's checked before it runs, so `import os` or tricks like `random._os` are refused. It isn't a perfect sandbox (that needs containers), but it stops the usual ways out.
- **▶ Run** on any Python code block shows its real output. Code that asks you to type (input) can't run there.
- **Code the AI writes gets run before you see it.** If it fails, the AI gets one try at fixing it, and the answer says what happened.
- `run this code: …` and `format this code: …` work as messages too.

**Your own projects:**
- **📓 Your notes as a source.** "How did I fix the servo stutter?" searches the build logs, guides and project pages of your project folders on the Pi. It answers from them and quotes the build log's own "Fix:" part underneath, so a mixed-up summary can't mislead you. Choose the folders with `KNOWLEDGE_DIRS` (separated by `:`). By default it uses this app's folder and the project folders next to it.

**Articles:**
- **📖 "Summarize the Wikipedia article on volcanoes"** reads the whole article. The section list underneath comes from Python, not the AI.
- **"Tell me more"** reads the next section of the same article (or looks up the last topic) instead of guessing.

**Makers:**
- **🔳 QR codes:** "make a QR code for https://…".
- **📅 "On this day in history"**, from Wikipedia's list.
- **📄 Worksheets with an answer key** (a Word file). For addition, subtraction, multiplication and division, Python writes the problems and works out every answer.
- **📚 Stories with chapters**, also as a Word file.

**Answers:**
- **Maths shows properly:** real fractions, powers and square roots.
- **🎚️ Explain again** like I'm 10, like a teacher or like an expert.
- **Hover a source** to preview what it says.
- Hover a message's time to see the full date.
- Right-to-left languages (like Arabic and Hebrew) show the right way round.

**Organising and sharing:**
- **⚡/🧠 Model picker** in the message box: Auto, Fast or Smart.
- **📂 Folders** for chats, and **🔗 share a chat** as a read-only copy. The link only opens on your home network, and unsharing deletes the copy.

**Settings → Memory:**
- **⏳ Forget memories** that haven't been used for 30 days to a year.
- **📈 Your level** in math and coding.
- **🎯 Goals** with check-ins.
- **🔎 Your search history**, with lookup speeds. Only you can see it, and you can delete it.

**More settings:**
- **🏷️ A name and an emoji logo for your AI.**
- **🧒 Kid-safe mode:** gentler answers, masked swear words, and no scary or adult pictures. A word list can't catch everything.
- **🎬 Demo mode** for videos: it hides your chats, name and email, and new chats aren't saved.
- **🎨 Your artifacts:** every quiz, flashcard set and web page, searchable.
- **♻️ Restore** from a "download my data" file. It adds what's missing and never overwrites anything.

**About page:**
- **🟢 Status** (also at `/status`, for anyone on your Wi-Fi): ready, busy or practising, and how long it has run each day.
- **🃏 Model cards** and **🐞 error reports** (what broke and where, never your questions).
- **System requirements.**
- **⌨️ Keyboard shortcuts:** press `?`. Alt + ↑/↓ moves between chats, Alt + N starts a new one, and Esc closes panels.

## Checking answers, reasoning and files (build log #124)
**Checking answers:**
- **🔍 Claim check:** after a lookup, each sentence of the answer is compared with the sources: its important words and every number. Press **Review** to see each sentence ✅ or ⚠️. It's word matching, so a sentence can still mix up the right words.
- **❓ How do you know?** under every answer shows the label, who worked it out (Python, the math engine or the AI model), what it read (with a preview and the page's last-update date), the claim check, your notes and memories it used, and the time.
- **📅 Freshness:** sources say when the Wikipedia page was last updated.
- **≈ Rounded numbers** say so ("5,900 is rounded: the source says 5,895"). So does a number the source only gives as "about".
- **🔗 Related topics** from the same search: tap one to ask about it.
- **⚡ Asked before?** A question you asked in the last 30 days, which was checked against sources, is answered instantly from then. 🔄 Try again gets a fresh one.
- **◀ 1/2 ▶ Versions:** 🔄 Try again keeps the old answer, so you can switch back.

**Reasoning:**
- **🧮 Show your work** asks for numbered steps. For "show your work" or 🤔 thinking answers, **a second look checks each step**. In testing it caught "5 × 5" where the question needed 5 × 12.
- **🧩 Logic puzzles:** "Ann, Ben and Cal each have a different pet…" Python reads simple clues itself and tries every possible answer. It says "exactly one answer fits", "none fits" or "more than one fits", and lists the rules so you can check them. Harder puzzles go to the AI to turn into rules first.
- **♟️ Chess:** "chess: 1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7#" checks every move with a chess rules library. It also spots check, checkmate and stalemate, and draws the board.

**Files:**
- **🔍 Quote finder:** with a file attached, "find the sentence that says when the project is due" copies the file's own sentences, with the page.
- **📋 Table extractor:** "extract the tables" copies every table in a PDF or Word file into a spreadsheet.
- **📊 Charts from your numbers:** "make a pie chart of my week: school 35, sleep 56, swimming 4".
- **📎 Your files** (Settings) lists everything you uploaded or it made, with sizes, so you can delete them.
- **📷 Camera button** on phones and tablets.

**Artifacts and projects:**
- **✏️ Change an artifact by asking:** "make the title bigger and the background dark blue". Python checks the new page is still whole and says how many lines changed.
- **🔗 Share an artifact** on your home network (in the panel). It opens walled off from Pi AI.
- More templates, and **📁 per-project memory:** "remember that…" said inside a project stays in that project.

**API:**
- **🌊 Streaming:** `"stream": true` sends the answer piece by piece, in the same events as the Claude API, so the official client's `messages.stream()` works.

## Files, safety and handy extras (build log #125)
**Files:**
- **📄 File** under any answer saves it as a Word, PDF or Markdown file. **⬇️** on a code block saves the code (`.py`, `.ino`…).
- **✍️ Edit or 🌍 translate a file and get it back:** attach a Word or text file and say "fix the spelling and grammar in this file" or "translate this file to Spanish". The AI rewrites the words, and Python puts each paragraph back in its place, so the layout stays. (Bold on part of a paragraph becomes the whole paragraph's.)
- **🧾 Fill in a template:** a Word or text file with blanks like `{{name}}`, `<<date>>` or `[Place]`. Say "fill in this template: name = Sam, date: Friday". Python fills them exactly and lists any still blank.
- **🖼️ Pictures:** attach one and say "resize to 400 wide", "convert to jpg", "rotate 90 degrees", "black and white" or "crop it square". Done exactly by Python's picture library.
- **📅 Calendar files:** "make a calendar file for my science exam on March 14 at 9am" makes an `.ics` file with a 30-minute reminder. "On Friday" and "tomorrow" work too.
- **🔊 Sounds:** "make a 440 Hz tone for 2 seconds", "make a metronome at 120 bpm" or "a tone of the note C5". You get a `.wav` you can play right there.
- **👁️ Preview** any file in Settings → Your files.

**Writing:**
- **✉️ Emails and letters** ("write an email to my teacher asking for…") in your ✍️ style. It leaves blanks like `[Teacher's name]` instead of making names up.
- **🗂️ Notes into an essay outline**, with a Word file.

**Honesty:**
- **No flattery:** "Great question!" is cut from the start of answers.
- **"That's wrong":** if the answer was checked, it doesn't give in. It shows what checked it and asks where you saw something different. If it wasn't checked, the AI is told to decide carefully, without just agreeing (a small AI still sometimes gets this wrong).
- **🚩 Report** any answer. Your reports are listed in Settings.

**Safety and your account:**
- **⏰ Daily time limit** (Settings → Signed-in devices). It counts Pi AI's answering time on every device, and after the limit it says it's time for a break.
- **📜 Account activity:** sign-ins, wrong passwords, password changes, downloads and restores. **🔔 A sign-in on a new device** shows a notice and, if the Pi's email is set up, sends an email.
- **🧾 What Pi AI knows about you:** everything in one place.
- **📈 Quiz progress:** finish a quiz and your score is saved, with your best and latest.

**The Pi:**
- **🐕 Memory watchdog:** if less than 350 MB of memory is free, the practice pauses for a minute so the chat doesn't run out.
- **⏱️ Speed chart:** the speed of the last answers, on the health card.

**Shortcuts:**
- **⚡ Quick ask:** Ctrl/⌘ + J, from any page.
- **📤 Share to Pi AI:** after installing the app on a phone, share text or a link to it from another app.
- **🖥️ Screenshot button** on computers.
- **🛠️ Try fixing:** shows when an artifact's page has an error.
- **💡 Things to try** on the About page.

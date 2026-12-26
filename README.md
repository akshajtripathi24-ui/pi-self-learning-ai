# 🧠 Pi Self-Learning AI

**🌐 [Project page](https://akshajtripathi24-ui.github.io/pi-self-learning-ai/): train a tiny AI and run the collapse experiment, right in your browser.**

**✅ Self-Learning AI 2.0 is done: all 700 of the [700 planned features](docs/10-feature-plan.md) work on a real Raspberry Pi 5,** from smart speaker mode ("Hey Pi") and pictures to circuit boards and a helper brain my PC trains every night. The real problems along the way are in the [build log](docs/06-build-log.md) (158 so far).

Three ways an AI can **teach itself**, all running on a Raspberry Pi:

| | Part | What happens |
|---|---|---|
| 🧮 | **The self-taught math AI** | A tiny GPT (the same kind of AI as ChatGPT, a million times smaller) starts knowing nothing. It writes its own quiz questions, mostly about what it's worst at, answers them, and a checker marks every answer. **Course 1:** adding and subtracting up to 999. **Course 2:** multiplying, algebra (solve for x) and calculus (derivatives), with a second, bigger brain. **Course 3:** decimals, quadratic equations, integrals and longer derivatives, with a third brain. All by itself. |
| 💬 | **The self-quizzing chatbot** | A small ready-made AI language model writes its own math problems (arithmetic, decimals, algebra and calculus), a math engine checks them, then it answers them. Wrong answers go into a notebook, and experiments test whether reading the notebook helps. |
| 🗨️ | **Chat with it** | Saved chats with AI-written titles, like other chatbots, and it remembers related things from your other chats. Type any question, even with spelling mistakes. It fixes your message, **looks up facts on Wikipedia** (so it knows about things newer than the AI), knows today's date, answers each question, and a math engine works out any arithmetic, decimals, percentages, algebra or calculus exactly. **Python answers what small AIs get wrong** (counting letters, which number is bigger, primes, units, dates, ages, Roman numerals and more), and **every answer is checked**: it has to match the exact answer, or only use numbers from the facts it looked up. If the AI wrongly says "I can't help with that", it tries again with simpler instructions. Your trained math AI has a go too, and the chatbot's checked practice problems help with word problems. It suggests follow-up questions, sometimes shows two answers to pick from, and gives possible reasons instead of guessing. |
| 🔁 | **Self-training (new in 2.0)** | The AI quizzes itself on Wikipedia. It writes a question about an article, answers it **without** the article, and a checker marks it. The question only counts if the answer is copied word for word from the article **and** a second check agrees the article really answers that question. Every checked fact goes into its memory, which the Chat uses. Mistakes come back after 1, 3, 7 and 30 days like flashcards, the weakest topics come up most, and every 40 new facts the memory takes a test before it's kept (if it gets worse, the new facts are undone by themselves). 👍, 👎 and "That's wrong" in the Chat teach it too, but only if Wikipedia agrees. **🧠 With a PC helper on, those facts also train a small helper brain every night at 1 am:** the PC really changes its weights, and the Pi keeps it only if it passes an exam (on my Pi it remembered 100%). |
| 🎨 | **Pictures and files (new in 2.0)** | Type "draw a robot on Mars" or use the Images page: pictures are made on the Pi with SD-Turbo (Powered by Stability AI), checked before and after drawing, and labeled "AI-made". Attach PDFs, Word, Excel, PowerPoint, CSV, code or pictures to a chat and ask about them: answers say which pages they read and are checked against your file, and a file can't give the AI orders. |
| 🔐 | **Accounts and Settings** | Or 👻 use it as a guest: nothing is saved, and it's all deleted when you close the website. Sign in with a code sent to your email (it never asks for your email password), then pick your account and type its password, with optional two-step verification. Each account has its own private chats, a profile picture (upload one, pick an emoji, or let the AI make one) and a "what I use the AI for" description the AI reads before answering. Passwords are hashed with scrypt, and profiles and chats are locked with AES-GCM encryption. |
| 🔬 | **The model-collapse experiment** | What happens when an AI learns only from its own writing? Round after round, its sentences get stranger and more repetitive, unless you keep real writing in the mix. |

The big idea: **an AI can only teach itself if something checks its work.** Parts 1 and 2 have a checker. Part 3 shows what happens without one.

![The math AI quizzing itself](docs/images/math.jpg)

## Features
- **🧮 Watch it quiz itself, live:** every question it asks itself, its answer and ✅ or ❌, plus its 📒 notebook of mistakes.
- **📈 Test scores and levels:** 7 levels. It moves up when it scores 97% on a test of new questions.
- **🎯 Its weak spots:** how good it is at each kind of question (like "adding with 2 carries"). It practices the weak ones more.
- **🙋 Ask it a question:** see its answer and its **attention**: which digits it looked at while writing each digit of the answer.
- **🔁 Self-training page:** its score and level on each topic, a learning curve, "what I learned today", a replay of every practice question, memory versions you can go back to, and settings (topic packs, your own topic, night-only, a learning goal).
- **💬 Chatbot practice:** watch a real language model write and solve its own problems, and see whether its notebook helps.
- **🔬 Collapse experiment:** run it with and without real facts, and compare the charts.
- Built from scratch in plain Python and numpy (no PyTorch), so you can read every step. It saves its progress, rests if the Pi gets too hot, and starts by itself when the Pi boots.


## 📈 Accuracy
**998-question test (exact answers):**
| | Before 2.0 | 2.0 (#97) | Now (#133, first 575 questions) |
|---|---|---|---|
| Score | 952/998 (95.4%) | 978/998 (98.0%) | **573/575 (99.7%)** |

**"Any question" test (questions of every kind, build log #133):** on 50 new questions it had never seen, it answered **50/50**,
and was right on **46 (92%)**. It's never blank or broken, and it says so when it can't know. Most of the accuracy comes from
Python, checked tables and lookups checking the small AI's answers, not from the model itself. How close it is to Claude, and
what a Pi can't match: [guide 19](docs/19-like-claude.md).

## 👉 New here? [Start with the checklist](docs/00-start-here.md)

## Guides
| # | Guide | What you'll learn |
|---|---|---|
| 0 | [**Start here**](docs/00-start-here.md) | The whole project as one checklist |
| 1 | [Install it](docs/01-install.md) | Install, open, update, uninstall |
| 2 | [The self-taught math AI](docs/02-math-ai.md) | How a tiny GPT works, how it quizzes itself, attention, and why it writes answers backward |
| 3 | [The self-quizzing chatbot](docs/03-chatbot.md) | Setting up a real language model on the Pi (Ollama or llama.cpp), and the notebook experiment |
| 4 | [The collapse experiment](docs/04-collapse-experiment.md) | What we found, and things to try |
| 5 | [Troubleshooting](docs/05-troubleshooting.md) | Problems and fixes |
| 6 | [Build log](docs/06-build-log.md) | The real problems we hit while building it |
| 7 | [Chat with it](docs/07-chat.md) | How the Chat tab fixes spelling, splits questions and checks math |
| 8 | [Accounts and Settings](docs/08-accounts.md) | Signing in, setting up email codes, two-step verification, and how your data is kept private |
| 9 | [Moving to a Raspberry Pi 5](docs/09-pi5.md) | Running this project on a Pi 5 with a bigger AI model (other projects stay on the Pi 4), and copying everything it learned |
| 10 | [The 2.0 plan](docs/10-feature-plan.md) | All 700 planned features, all done ✅ |
| 11 | [Self-training](docs/11-self-training.md) | How it quizzes itself on Wikipedia, what the checks are, and what it can and can't learn |
| 12 | [Pictures and files](docs/12-images-and-files.md) | Making pictures on the Pi (with safety checks), and asking about your PDFs, documents, spreadsheets and pictures |
| 13 | [Tests, 3D parts, diagrams and the API](docs/13-tests-tools-and-api.md) | Nightly trick-question and safety tests, robot parts and laser files, Mermaid diagrams, apps that ask Pi AI and save data, the workbench, and the API's files, citations and batches |
| 14 | [Training tools, voice, video and upkeep](docs/14-training-voice-and-upkeep.md) | Practice replay, the problems log and brain comparison, vote of 3 and small steps, My facts, documents and Arduino pin diagrams, voice settings, MP3/MP4, prompt caching, SD card care, the Update button and hooks |
| 15 | [More sources, family, undo and speed](docs/15-sources-family-and-speed.md) | Wikidata, Wiktionary, Commons, Wikibooks and Open Library, the two-source check, Simple English and other languages, ✨ Improve, the parent view, undo, voice notes, the Image API, the morning email and trying an older version |
| 16 | [Boards, new courses, maps, money and space](docs/16-boards-courses-and-maps.md) | Schematics, breadboard guides, 3D/STEP, real parts with footprint checks, costs, versions and changes by asking, Uno shields, Math AI courses 4–6, currency, NASA, maps and thinking between agent steps |
| 17 | [Voice conversations, tools, offline Wikipedia and family](docs/17-voice-tools-and-family.md) | Arduino compiling, Pi HATs, G-code, offline Wikipedia, tiny brains, My builds, talking hands-free, language practice, account switching, family projects and MCP tools |
| 18 | [Coding helper, smart home, practice at night and tuning](docs/18-coding-home-and-tuning.md) | /code for project folders, the browser helper, "Hey Pi", STEP files, reasoning and picture practice, the smart home and camera, SSD, auto-tune and shorter prompts |
| 19 | [How close is it to Claude? (and "always answers")](docs/19-like-claude.md) | What it does like Claude, how answers get checked, the real test scores (including 50 questions it never saw), and what a Pi can't match |
| 13 | [The API](docs/13-api.md) | Let your own programs ask Pi AI questions, with an API shaped like the Claude API |
| 14 | [Circuit boards](docs/14-circuit-boards.md) | From "a PCB with 4 LEDs" to Gerbers, drill files and a parts list, checked by KiCad |
| 15 | [Data analysis](docs/15-data-analysis.md) | Ask about your spreadsheets: exact answers and charts from real Python (pandas) |
| 16 | [Every file type](docs/16-file-formats.md) | Making 20 kinds of file, and converting files you attach ("convert this to PDF") |
| 17 | [Research mode](docs/17-research.md) | "Research …": several searches, several articles, a report with numbered, checked sources |
| 18 | [Exact tools](docs/18-exact-tools.md) | Dice, passwords, colours, resistors, Ohm's law, LED resistors, batteries, geometry, probability and chemistry, worked out by Python |
| 19 | [Thinking mode](docs/19-thinking.md) | 🤔 Off, Auto (only for puzzles) or Always, with a short, medium or long thinking budget |
| 20 | [Skills](docs/20-skills.md) | 🧩 Saved instruction packs used only when a question needs them; make them by chatting or in Settings |
| 21 | [Connectors](docs/21-connectors.md) | 🔌 Pi AI reads your ISS tracker, stock tracker, docking AI and weather station, with your permission |
| 22 | [Agent mode](docs/22-agent.md) | 🤖 "/agent …": it plans the steps, waits for ▶ Run it, then researches, writes, calculates and makes the file |
| 23 | [MCP server](docs/23-mcp.md) | 🔌 other AI apps (like Claude Code) can use Pi AI as a tool: exact math, look-ups and questions |
| 24 | [Commands and schedules](docs/24-commands-and-schedules.md) | ⌨️ your own /commands, and ⏰ "every morning at 7, quiz me…" and reminders |

## What you need
No wiring: just a Raspberry Pi 5 and its extras.

| Part | Why | Where to get it |
|---|---|---|
| **Raspberry Pi 5 (16 GB)** | Runs everything: the math AIs, the chatbot and the website. 8 GB is enough for the 3B model. | [Raspberry Pi 5 ↗](https://www.raspberrypi.com/products/raspberry-pi-5/) |
| **128GB microSD card** | Raspberry Pi OS (64-bit), the AI models (up to 2.7 GB each), the saved brains and the chats | [Raspberry Pi SD cards ↗](https://www.raspberrypi.com/products/sd-cards/) |
| **Active Cooler** | The AI practices all day, so it needs the fan. Practice also rests at 78 °C. | [Active Cooler ↗](https://www.raspberrypi.com/products/active-cooler/) |
| Case with a fan | Leave the lid open while the AI works: a closed lid trapped the heat (it hit 83 °C) | [Official Pi 5 case ↗](https://www.raspberrypi.com/products/raspberry-pi-5-case/) |
| **Official 15 W power supply** | Mine is the official 15 W (3 A) one, and it works. The official 27 W one gives the 5 A a Pi 5 likes best. | [15 W power supply ↗](https://www.raspberrypi.com/products/type-c-power-supply/) · [27 W power supply ↗](https://www.raspberrypi.com/products/27w-power-supply/) |
| Micro-HDMI cable | Only for the first start, if you don't set up Wi-Fi and SSH in Raspberry Pi Imager | [Micro-HDMI cable ↗](https://www.raspberrypi.com/products/micro-hdmi-to-standard-hdmi-a-cable/) |
| Home Wi-Fi | For the website, the sign-in emails and the Wikipedia lookups | |

### 🧰 Or buy it as a kit
- [RasTech Raspberry Pi 5 16GB Kit (64GB edition) ↗](https://www.amazon.com/dp/B0DSP2FVY8): a Raspberry Pi 5 with 16 GB (like mine), a 64GB microSD card, the Active Cooler, a Pi 5 case, a 27 W power supply and two micro-HDMI cables. The card is smaller than my 128GB one, but 64GB is plenty.

*Kits change what's inside from time to time, so check the listing before you buy.*

## Quick install (one command)
On the Raspberry Pi, paste this one line:
```bash
sudo apt update && sudo apt install -y git && git clone https://github.com/akshajtripathi24-ui/pi-self-learning-ai ~/selflearning && cd ~/selflearning && bash setup-all.sh
```
It installs and sets up **everything** (about 30-60 minutes the first time), starts Pi AI, starts it on every boot, and checks the web page opens:
the AI model server (llama.cpp) · pictures (SD-Turbo) · voice (Whisper, with the multilingual model for language practice, and Piper) ·
circuit boards (KiCad) · the Arduino compiler (avr-gcc) · the 3D printer slicer (PrusaSlicer, or Slic3r on older systems) · STEP files (CadQuery) · offline Wikipedia
(Simple English, about 1 GB, if there's 8 GB free) · Word, Excel, PowerPoint and PDF tools · smart speaker mode, if a USB
microphone is plugged in (it asks you to pick your Bluetooth speaker and paste an API key). At the end it lists what worked (✅) and what didn't (❌).

Then open **http://raspberrypi.local:8100** (or `http://YOUR-PI-IP:8100`).

**Update later (also one command):** `cd ~/selflearning && git pull && bash setup-all.sh` (anything already done is skipped).

It uses port **8100**, so it runs next to the [Pi Stock Tracker](https://github.com/akshajtripathi24-ui/pi-stock-tracker) (8000), the [Pi Space Station Tracker](https://github.com/akshajtripathi24-ui/pi-space-station-tracker) (8080) and [Pi Docking AI](https://github.com/akshajtripathi24-ui/pi-docking-ai) (8090).

## Files
| File | What it is |
|---|---|
| `tinygpt.py` | The tiny GPT: attention, the neural network, backpropagation and the Adam optimizer, written out by hand |
| `selfmath.py` | Part 1, course 1: the math AI's self-quizzing, checking, notebook and levels (adding and subtracting) |
| `advmath.py` | Part 1, courses 2 and 3: multiplying, algebra, calculus, decimals, quadratics and integrals, each with its own brain |
| `mathengine.py` | A small, exact math engine: decimals, percentages, square roots, solving equations, derivatives and integrals, without ever running text as code |
| `chatbot.py` | Part 2: the teacher, checker, student and notebook, talking to Ollama or llama.cpp |
| `images.py` | Making pictures: the queue, the word check, the picture checker, the AI-made label and the private gallery |
| `files.py` | Reading files: PDF, Word, Excel, PowerPoint, CSV, text and code, split into parts, with the guard against files that give orders |
| `tables.py` | Checked tables: all 118 elements, every country's capital, the planets, science constants and abbreviations |
| `setup-all.sh` | **Sets up everything in one command** (packages, the AI model, pictures, voice, circuit boards), starts it and checks the web page opens. Run it after every `git pull` |
| `setup-two-models.sh` | Two models on one port: the smart 4B for writing and explaining, the fast 2B for quick questions; each answer picks one |
| `setup-voice.sh` | Installs voice: Whisper (listening) and Piper (reading aloud), both on the Pi |
| `setup-images.sh` | Builds the picture engine on a Pi 5 and downloads the picture model and checker |
| `apikeys.py` | API keys for the local API (only a fingerprint of each key is saved) and the rate limit |
| `makefiles.py` | Making Word, PDF, Excel, PowerPoint, CSV and text files from what the AI writes |
| `agent.py` | Agent mode: plans a job in steps, checks the plan, and the tools each step can use |
| `piai_client.py`, `pi-ai-chat.py` | A tiny Python client for the API, and a chat in the terminal |
| `sandbox.py` | The safe Python sandbox: checks code first, then runs it with time and memory limits |
| `knowledge.py` | Your build logs, guides and project pages as a knowledge source |
| `articles.py` | Whole Wikipedia articles: summaries and "tell me more" |
| `claims.py` | Each sentence of an answer checked against the sources, and rounded numbers |
| `filetools.py` | The quote finder and the table extractor (exact, no AI) |
| `picedit.py` | Exact picture changes: bigger, text, thumbnails, cut-outs, icons, colour names |
| `diagrams.py` | Mermaid flowcharts, sequence diagrams, timelines and mind maps, drawn by Python (plus Graphviz files) |
| `evals.py` | The 200 trick questions and 20 safety tests, run every night, with the score history |
| `apifiles.py` | The API's Files, document citations and message batches |
| `workbench.py` | The prompt workbench and evaluations |
| `updater.py` | The ⬆️ Update button (git pull, keeping your own edits) and 🪝 hooks (your own scripts for events) |
| `sources.py` | Wikidata (the two-source check), Wiktionary, Wikimedia Commons, Wikibooks, Open Library, and other Wikipedias |
| `family.py` | The 👪 parent view: family codes and links (account numbers only, never chats) |
| `pcbextra.py` | More for circuit boards: schematics, breadboard guides, 3D views and STEP, real part numbers and footprint checks, cost estimates, versions and changes by asking |
| `arduino.py` | Compiles Arduino sketches with avr-gcc: errors on your line, memory use, a .hex to upload |
| `kiwix.py` | Offline Wikipedia from a Kiwix .zim file |
| `smallbrains.py` | Tiny brains trained on your own chats: a router, a spelling fixer and a title writer |
| `builds.py` | My builds: remembers what you're building and its parts (only if you turn it on) |
| `sharedproj.py` | Family projects with owner, member and viewer roles |
| `voicepractice.py` | Language practice by voice: phrases and word-by-word checking |
| `mcpclient.py` | Uses tools from MCP servers on your network (@name in a chat) |
| `speaker.py` | Smart speaker mode: a USB microphone and a speaker (Bluetooth works) on the Pi, "Hey Pi" always on |
| `setup-speaker.sh` | Sets up smart speaker mode (run by `setup-all.sh` when a USB microphone is plugged in) |
| `codefolder.py` | The coding helper: runs tests, finds the failing line, proposes and tries fixes on a copy |
| `picpractice.py` | Picture practice at night: plain vs detailed prompts, checked by the vision model |
| `homecam.py` | The Pi Smart Home (door, alarm, lights, its camera) and a camera on the Pi, look-only and off by default |
| `storage.py` | SSD support: where the data is, drive speed tests, and copying the data onto an SSD |
| `autotune.py` | Tries llama.cpp settings at night and keeps the fastest one that still answers correctly |
| `safety.py` | Kid-safe mode |
| `creators.py` | Makers the AI writes and Python checks: quizzes, flashcards, mind maps, flowcharts, lesson plans, scripts, estimates, comparisons |
| `moretools.py` | Exact tools: Sudoku, physics with units, graphs, counterexamples, significant figures, servos, pin-outs, regex, JSON, citations, timelines |
| `codehelp.py` | Explain code line by line, and fixes as a diff (with Python's own syntax check) |
| `studytools.py` | Study plans (exact dates), reading levels (measured), and comparing two documents |
| `apitools.py` | The API's structured outputs (JSON schemas) and tool use |
| `mcpserver.py` | Pi AI as an MCP server at /mcp (JSON-RPC), with 3 read-only tools |
| `connectors.py` | Connectors: reads your other projects' APIs (read-only), with permission |
| `skills.py` | Skills: built-in and your own instruction packs, and which ones a question needs |
| `maketools.py` | More exact tools: dice, passwords, colours, resistor bands, Ohm's law, LED resistors, battery life, geometry, probability, balancing equations |
| `research.py` | Research mode: plans searches, reads articles, and checks the report's sources and numbers |
| `convert.py` | Turns a file you attach into another format (pandoc, LibreOffice, Pillow, pandas, SQLite) |
| `analyze.py` | Data analysis: pandas answers questions about your spreadsheets and draws charts, and shows the code it ran |
| `gerber.py` | Draws a circuit board's factory files (Gerber and drill) as pictures |
| `pcb.py` | Circuit boards: works out the circuit, places KiCad parts, routes the traces, runs KiCad's check, exports factory files |
| `voice_worker.py` | Voice: Piper reads aloud and Whisper writes down what you say, both on the Pi |
| `threed.py` | 3D models: OpenSCAD to STL, 3MF and OBJ, measured and checked, with ready-made shapes and robot parts, edits by asking, and laser-cutter SVG/DXF outlines |
| `selftrain.py` | Self-training: Wikipedia quizzes, the two checks, the memory of checked facts, flashcards, topic levels, memory versions and their tests, and checking your feedback |
| `bench/` | The 998-question accuracy test (`make_tests.py` makes it, `run_bench.py` asks the real Chat each question and scores the answers, `scores.json` is the latest result) |
| `chat.py` | The Chat tab: fixing spelling and grammar, splitting questions, checking math, answering |
| `accounts.py` | Accounts: email codes, passwords (scrypt), two-step verification, and encryption (AES-GCM) |
| `collapse.py` | Part 3: the model-collapse experiment |
| `facts.txt` | 100 true space and robot facts, the starting sentences for part 3 |
| `server.py` | Runs everything and serves the website |
| `index.html` | The website |
| `setup-autostart.sh` | Makes it start by itself when the Pi boots |
| `robotkit.py` | 🤖 Robot kits: "make a line-following robot" gets instructions, a spreadsheet, a 3D-printable chassis and compiled Arduino code, all checked by Python |
| `helperbrain.py` | 🧠 The nightly helper brain: sends checked facts to the PC, downloads the trained brain (picking up where a slow download stopped), gives it an exam, and keeps it only if it passes |
| `pc_helper.py` | Runs on a Windows PC (optional): writes down "Hey Pi" questions faster for the smart speaker, and trains the helper brain |
| `pc_trainer.py` | On the PC: trains the helper brain (LoRA on a 0.5B model, 8 rounds with replay) and turns it into one GGUF file |
| `setup-pc-helper.ps1` | Sets up the PC helper in one command (Windows PowerShell) |
| `setup-llamacpp.sh` | Builds llama.cpp for this Pi and downloads the chat model (0.5B, 1.5B or 3B, or the newer Qwen3.5 2B or 4B on a Pi 5: the 2B is the fast one; the 3B gets a helper that makes it write faster) |
| `setup-email.py` | Sets up email, so sign-in codes are emailed instead of written in the log |
| `lookup.py` | Looks facts up on Wikipedia for the Chat tab, picks the best page and the sentences that fit the question, and checks the answer's numbers against them |
| `tools.py` | Exact answers from Python for what small AIs get wrong (letters, which number is bigger, primes, units, dates, the time, ages, Roman numerals, binary, rounding, clock times, averages), and the check that the AI's answer matches |
| `data/` | Made on your Pi: the math AI's brain, its progress, the experiments and the chatbot's notebook. Never uploaded to GitHub |

## Good to know
- **No accounts and no internet needed** for parts 1 and 3. Part 2 downloads a model once (about 400 MB to 2.7 GB), then runs on the Pi. The Chat tab uses the internet only to look facts up on Wikipedia (only the search words are sent), and works without it.
- **Keep it on your home network.** Don't forward ports on your router.
- A student learning project. The chat model in part 2 is [Qwen 2.5](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct), or [Qwen3.5 4B](https://huggingface.co/Qwen/Qwen3.5-4B) on a Pi 5 (both Apache 2.0 license). Looked-up facts come from [Wikipedia](https://en.wikipedia.org) (CC BY-SA).

## License
MIT. See [LICENSE](LICENSE).

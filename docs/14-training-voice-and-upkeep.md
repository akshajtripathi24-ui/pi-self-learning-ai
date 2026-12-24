# 14. Training tools, checking hard answers, voice, video and upkeep

These features were added in build log #128.

## 🧠 Self-training page
- **🎬 Practice replay:** pick any day from the menu to see every practice question that day: what it asked, what it said, the right answer and the source. Days are kept for 60.
- **📓 Problems it ran into:** like the build log. Each problem, how many times it happened, when it last happened, and what it did about it. For example: "Wikipedia was busy → waited 5 minutes".
- **🌡️ Heat limit:** it rests at this temperature until it's 8 °C cooler. Choose 70 to 85 °C; 85 °C is only for a Pi 5 with a fan.
- **🧱 Collapse guard:** at least half its facts must come from real Wikipedia text (the lesson from the collapse experiment). Facts without real text are held back until there are enough real ones.
- **🆚 Brain comparison:** type a question to see what its first memory and its newest memory answer, and which checked facts each one used.

## ✅ Checking hard answers
- **🗳️ Vote of 3:** with 🤔 thinking on, a number question Python can't solve exactly is solved 3 more times. If most answers agree with it, you see "4 of 4 say 43". If most say something else, the answer is marked ⚠️ and the vote is shown. Agreeing isn't proof, but disagreeing is a good warning.
- **🧩 Small steps:** with thinking on, a long word problem is split into 2 to 5 steps. Python does each step's arithmetic exactly, and the AI uses those results. Open "Broken into steps" under the answer to check them.
- **🎯 "I'm not sure" at the right times:** for each kind of question ("how many", "when", "who"…), it counts how often its first answer passed Python's check. When an answer can't be checked, and its first answers on that kind are right less than 60% of the time (after at least 10), it says so. Only counts are kept, never the questions.

## 📚 My facts (Settings)
Add facts for it to use:
- **A fact about the world** ("A volcano is a rupture in the crust of a planet") is checked against Wikipedia:
  - ✅ it matches, and is used
  - 🤔 it's unclear, and is used with care
  - ❌ Wikipedia disagrees, and it isn't used
- **A fact about you** ("My line follower uses an L298N") can't be checked, so 🙋 it's kept as your note.

Answers that used one say "📚 Used a fact you added".

## 🎯 Fact of the day quiz
The new-chat screen asks a fact from self-training. Press **Show the answer**, then **I knew it** or **I didn't**. One you didn't know comes back in 3 days, and your score is kept.

## 📑 Documents and 🔌 Arduino pins
- **📑 Document:** a long answer with headings (a report or an essay) gets a 📑 Document button. It opens in the side panel, like a page:
  - a table of contents
  - a version number when you make it again
  - a .md download, and Print for a PDF
- **🔌 Pins:** Arduino code gets a 🔌 Pins button. It shows an Uno with the pins the sketch uses, in colour (output, input, servo), and a table of names. It warns about:
  - `analogWrite` on a pin without PWM
  - pins 0 and 1 while Serial is on
  - writing to a pin without `pinMode(…, OUTPUT)`
  - one pin under two names

## 🔊 Voice (Settings)
- **Voice and speed** for 🔊 Read aloud, saved on each device.
- **💬 Captions:** the sentence being read is shown at the bottom of the screen.
- **The speed stat:** how fast the Pi made the speech ("6 s of speech in 1.2 s"), or words a minute for the device's own voice.
- **Pronunciation:** "how do you pronounce photosynthesis?" gives its syllables (pho·to·syn·the·sis, approximate), its letters, and **🐢 Say it slowly**.

## 🎵 Sounds and 🎬 videos
- "make a 440 Hz tone for 2 seconds as **mp3**" (or **ogg**): Python makes the sound, and FFmpeg converts it.
- "make a 10 second **countdown video**", "make a **bouncing ball animation**" or "make a **slideshow video**: My robot | It follows lines | It avoids walls": Python draws each frame, and FFmpeg makes an MP4 (1280 × 720) you can play in the chat.
- FFmpeg is needed: `sudo apt install ffmpeg`.

## 🧰 Keeping the Pi healthy
- **⚡ Prompt caching:** llama.cpp reuses the part of the prompt it already read. The parts that stay the same (its instructions, what it knows about you) now come first, so more is reused. The About page shows how much of the last prompt was reused.
- **💾 SD card care:** a chat that changes often is written at most once every 2 seconds. A power cut loses at most the last 2 seconds. Pi health shows how many writes were saved.
- **⬆️ Update (About page):** the Pi's owner (the first account made on it) can check GitHub for new changes and update. It never overwrites files you changed yourself; it stops and says which ones. Afterwards it restarts. It needs a Pi installed with `git clone`.
- **🪝 Hooks:** put an executable script in `~/.pi-ai/hooks/`, named one of these:
  - `chat-finished`
  - `file-uploaded`
  - `picture-made`
  - `training-version`

  It runs when that happens, gets details as `PI_…` environment variables (never your chat's words), and has 20 seconds. The About page shows the last runs. For example, this one logs every finished chat's title:
  ```bash
  #!/bin/sh
  echo "$(date) $PI_TITLE" >> ~/chats.log
  ```
- **🔔 Notifications** (Settings → Appearance, or the chat's ⚙️ drawer) also cover pictures, test runs and evaluations that finish while you're on another tab.
- **⭐ Starred chats:** drag them into your own order, or focus one and press Alt + ↑/↓.

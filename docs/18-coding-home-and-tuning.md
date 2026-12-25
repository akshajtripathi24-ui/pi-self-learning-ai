# 18. Coding helper, browser helper, smart home, practice at night and tuning

These features were added in build log #132.

## 👩‍💻 Coding helper (`/code`), a bit like Claude Code
The Pi's owner adds project folders in Settings → Coding folders (only folders inside your home folder). Then, in a chat:
| You type | It does |
| --- | --- |
| `/code robot files` | Lists the code files |
| `/code robot show drive.py` | Shows a file with line numbers |
| `/code robot test` | Runs the tests (pytest, unittest or `npm test`, up to 60 s) |
| `/code robot fix` | Runs the tests. If one fails, it finds the line in **your** code and proposes a fix |
| `/code robot add a docstring to move() in drive.py` | Proposes the change you asked for |

A change is shown as a diff, then **tried on a copy of the folder first** ("✅ the tests pass with this change"). It's only written when you press **✅ Apply**. The old file is kept as `.bak`, and the tests run again. Only the Pi's owner can use it.

## 📑 Browser helper
In Settings → Browser helper, drag **📑 Ask Pi AI** to your bookmarks bar. On any web page, press it: Pi AI opens with the page's text attached (or just the part you selected), ready for "What is this page about?". It only reads the page.

## 👂 "Hey Pi"
In the 🗣️ talk screen, choose **Wait for "Hey Pi"**. Then only what starts with "Hey Pi" gets answered ("Hey Pi, what's 15% of 80?"). "Hey Pi" on its own makes it answer "Yes?" and listen. It's off by default, and works while the talk screen is open.

## 📐 STEP files
Every 3D model now also comes as a **STEP** file for CAD programs (Fusion, FreeCAD, Onshape, SolidWorks), made with CadQuery's OpenCascade (`pip install cadquery-ocp`).

## 🌙 Practice at night
- **🧠 Reasoning:** on the Chatbot practice page, tick **Reasoning**. Python writes word problems with several steps (so it knows the answer), and the AI solves them step by step. The ones it gets right become worked examples the chat uses for similar questions.
- **🎨 Pictures:** on the Images page, turn on **Picture practice** (1–5 at night), or press ▶ One round now. It draws a subject from a plain prompt and from a detailed one, and the vision model says what it sees. Detailed prompts that drew perfectly teach the ✨ prompt improver.

## 🏠 Smart home & camera (Settings, the Pi's owner)
Connect your Pi Smart Home (its address and house password), then choose what Pi AI may do. Everything is off at first:
- **🔒 Status:** "is the door locked?", "is the alarm on?", "are the lights on?", "how warm is it inside?". Python reads these from the smart home, so there's no AI guessing.
- **🏠📷 Its camera:** "what does the smart-home camera see?"
- **📷 A camera on this Pi:** "take a picture" or "what do you see?". This needs a Pi camera or a USB webcam, like a Logitech
  one in any USB port. `bash setup-all.sh` installs the webcam tool (fswebcam) and takes a test picture to check the camera works.

It can only **look**: it never locks, unlocks, arms or switches anything. Anyone who can't check (another account, or the smart home isn't connected) gets "I can't check that" instead of a guess.

## 💽 Storage (SSD) and ⚙️ Auto-tune (Settings, the Pi's owner)
- **Storage:** shows where the data is (SD card or SSD), finds plugged-in SSDs, tests their real speed, and copies the data onto one. The old copy stays where it was.
- **Auto-tune:** tries settings for the AI server on a temporary second copy, and keeps the fastest one that still gets 6/6 check questions right and is at least 5% faster. You can run it now, or every night at about 3:30. Restart the AI server afterwards (`sudo systemctl restart llamaserver`).

## ✂️ Shorter prompts
The long "my training ended…" note is now only added to questions where time matters ("the latest", "current", prices, leaders, versions…). Other questions get just today's date, so answers start sooner on a Pi.

## 🖼️ Chat pictures
Settings → Appearance → **A small picture for each chat**: an emoji for the chat's topic on its own colour.

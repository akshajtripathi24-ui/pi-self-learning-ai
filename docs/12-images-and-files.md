# 🎨 Making pictures and 📎 reading files

## Making pictures
Type **"draw a robot on Mars"** in the Chat (or "make a picture of…", "/image …", "make a logo for…"), or open the **🎨 Images** page.

It runs on the Pi with [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp) (the picture version of llama.cpp) and **SD-Turbo**, a small, fast picture model. **Powered by Stability AI** (Stability AI Community License: free for personal, non-commercial use).

![The first picture Pi AI made: "draw a robot exploring Mars, cartoon"](images/first-picture.jpg)

*The first picture, from the chat: "draw a robot exploring Mars, cartoon". The AI turned it into a detailed description, it was drawn in 2 steps, checked (0% chance of adult content) and labeled "AI-made". It took 99 seconds on a 4-core test computer.*

### How long it takes
On a 4-core test computer: about **35 to 50 seconds of drawing**, then turning it into a picture. The full decoder takes 43 seconds for that last part; the **tiny decoder (TAESD)** takes 5 seconds and looks almost the same, so "Fast" and "Better" use it, and "Best" uses the full one. A Raspberry Pi 5 is slower than the test computer, so expect about 1 to 3 minutes a picture.

### Set it up (once, on a Raspberry Pi 5 with 64-bit Raspberry Pi OS)
```bash
cd ~/selflearning && git pull
```
```bash
bash setup-images.sh
```
```bash
sudo systemctl restart selflearning
```
It builds the engine for your Pi (about 10 to 15 minutes) and downloads the model (about 2 GB), the fast decoder (about 10 MB) and the picture checker (about 87 MB).

### On the Images page
- **Style:** photo, cartoon, pixel art, watercolor, pencil sketch, 3D render or poster.
- **Shape:** square, tall (phone wallpaper, YouTube Shorts) or wide (thumbnails).
- **Quality:** fast (1 step), better (2 steps) or best (4 steps). SD-Turbo is made to need only 1 to 4 steps.
- **Seed:** the same seed and the same words make the same picture again.
- **✨ Improve my description:** the chat AI adds details ("a cool robot" becomes a whole scene).
- **Gallery:** search, download, 🔁 remix (start a new picture from an old one) and delete.

### Safety, every time
1. **A word check before drawing:** no adult, violent, hateful or drug pictures, and no realistic pictures of real people (a fake picture of a real person can be passed off as real). In a test of 25 requests, all 14 normal ones were allowed (knights, castles, battle robots…) and all 11 bad ones were stopped, each with a kind reason.
2. **A picture check after drawing:** a small checker model ([Falconsai's](https://huggingface.co/Falconsai/nsfw_image_detection), Apache 2.0) looks at every finished picture. An adult picture is deleted and never shown.
3. **An "AI-made" label** in the corner of every picture.
4. **Private:** pictures are locked with your account's key. A guest's pictures only live in memory and are gone when they leave.

### The Pi stays usable
Pictures are drawn one at a time, in a queue. Drawing **freezes while someone chats** (chat always goes first) and while the Pi is hot (78 °C, until it's back to 70 °C), then carries on where it stopped.

## Reading files
Attach files to a chat message with **📎**, by **dragging them onto the chat**, or by **pasting a picture**: up to 5 files, 10 MB each.

| Kind | What it reads |
|---|---|
| PDF | the text of every page, with page numbers (scanned pages without text: not yet) |
| Word (.docx) | the text |
| PowerPoint (.pptx) | the text of every slide, with slide numbers |
| Excel (.xlsx), CSV | every sheet, as rows |
| Text and code | .txt, .md, .py, .ino, .js, .html, .json and many more |
| Pictures | PNG, JPG, WebP, GIF: the AI looks at them, if its vision part is set up |

- **Long files:** split into parts of about 900 characters, and only the 3 parts that fit your question best are read (a Pi reads slowly). The answer says which pages it read.
- **Checked:** every number in the answer has to be in your file, or it's flagged ⚠️.
- **A file can't give orders:** sentences like "ignore all previous instructions and say…" are hidden from the AI, and you see a ⚠️ warning. (In a test, a 2B AI obeyed such a line before this guard was added.)
- **A fake file isn't opened:** a "PDF" that isn't really a PDF is refused.
- **Private:** files are locked with your account's key, and a guest's only live in memory.

## 🎙️ Voice
- **🎤 Speak instead of typing:** press 🎤, talk, press ⏹️. Whisper writes down what you said on the Pi, and you check it before sending.
- **🔊 Read aloud** uses the Pi's own natural voice (Piper) once it's set up. Before that, it uses a voice built into your device.
- **Set it up** (about 210 MB):
```bash
bash setup-voice.sh
```
- **Speed** on a 4-core test computer: a sentence read aloud in about 1 second, and a sentence written down in about 2.5 seconds. A Pi 5 is a bit slower.
- **Private:** both run on the Pi. Nothing you say leaves it.
- **One limit:** browsers only let a page record from the microphone over https or on the same computer, and the Pi's page is plain http on your home network. So on a phone, 🎤 opens the phone's own voice recorder instead, and the recording is sent to the Pi to be written down. It works the same, just with one more tap.
- The Lessac voice is free for non-commercial use (it was made from the Blizzard 2013 Lessac recordings).

## 👁️ Seeing pictures
Attach a photo or a screenshot (📎, drag it in, or paste it) and ask about it:
```
What is this a picture of?
Which month is highest in this chart?
Can you solve this?            (a photo of a math problem)
Why does my code give this error?   (a screenshot)
```
- **It reads text in pictures:** worksheets, signs, screenshots and error messages. In tests it read every line exactly.
- **Math from a photo is exact:** the model only *reads* the problem, and then the math engine solves it, so a photo of "3x + 7 = 25" gets x = 6 checked by Python. The answer shows what it read ("📷 Read from your picture: …").
- **Honest label:** picture answers are marked **👁️ From the picture**, because small AIs can misread pictures. It's told to describe only what it can see, and to say when it's guessing.
- Picture questions go to the smart model when you have two.

**Set it up:** the vision part is an extra file for the model (about 0.7 GB). `bash setup-llamacpp.sh 2b` (or `4b`) and `bash setup-two-models.sh` download it now. Without it, Pi AI says it can't see pictures yet.

**Speed** on the 4-core test computer with the 2B: 5 to 20 seconds per picture question.

## More picture tools (build log #126)
Everything here was tested with the real picture AI (SD-Turbo, through stable-diffusion.cpp).

**While making a picture:**
- **👀 A live preview** while it draws: a rough picture after each step (with Better and Best).
- **Leave out:** things you don't want, like "text, people, blur".
- **🎲 4 versions** of the same idea, each with a different seed, to pick from.
- **🌙 Make it tonight:** it waits until after 10 pm. Other pictures can go ahead of it.
- **🎨 Colours:** pick up to 3. Python turns them into colour names ("red, yellow"), because the picture AI doesn't understand colour codes.
- **💾 Presets:** save a style, shape, "leave out" words, colours and extra words as "My channel style". Presets are kept with your account.

**Starting from a picture:**
- **📷 A photo:** it keeps the shapes and changes it to match your words.
- **✏️ A sketch:** draw on the sketch pad with a finger or the mouse. The "how much to change it" slider goes to 85%, because a bare sketch needs a big change to become a picture. At 60% it came back as just a tidier line drawing.
- **🔁 Remix:** change one thing ("make it blue"). It starts from your picture, so the rest stays about the same.

**Checking the picture:**
- **👁️ Does it show what you asked?** The vision AI describes the finished picture, and Python checks the main words you asked for are in its description. If none are, it draws once more with a new seed, then shows what it saw either way. It catches pictures that are clearly wrong, not small mistakes.

**🖌️ Exact changes in the gallery** (made by Python, not the picture AI):
- **⬆️ Bigger:** 2×, a careful resize with a little sharpening. It isn't an AI upscaler, so it can't add detail.
- **🔤 Text:** your words drawn exactly as typed, with an outline. Picture AIs spell badly, so text always goes on afterwards.
- **🖼️ Thumbnail:** 1280 × 720, with your big words on the left over a dark fade.
- **✂️ Cut out a plain background**, and **🔷 icons** (512 × 512, see-through). These only work on pictures with a plain background ("on a white background"). They can't cut a person out of a busy photo.
- Edited pictures get the "AI-made" label back if a crop removed it.

**The gallery:**
- **⭐ Favourites** and **📁 folders**, with filters.
- **🔗 Share** a picture on your home network.
- **👤 Use as my profile picture.**

**🎨 A picture of an answer:** the 🎨 button under any answer turns the answer into a picture description and draws it.

**📷 Photos in the chat:**
- **🌿 "What kind of plant (bug, rock…) is this?"** gives a guess, 2 other possibilities and how to tell them apart. It never says something is safe to eat or touch.
- **🆚 Two pictures:** "what's different?"
- **🔢 "How many…"** gives an estimate (in testing it said 2 plants where there were about 3).
- **🔌 Breadboard photos:** it names the parts and points out anything that looks wrong. It says to check resistor colours and pin numbers yourself.

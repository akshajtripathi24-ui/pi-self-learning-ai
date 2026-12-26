# 17. Voice conversations, tools, offline Wikipedia, tiny brains and family projects

These features were added in build log #131.

## 🔧 Arduino: check and compile
Paste a sketch and ask "does this compile?" (or "compile this for a nano"). Pi AI compiles it with **avr-gcc**, the same compiler the Arduino IDE uses:
- **Errors point to your line**, with likely fixes: "‘delya’ was not declared (did you mean **delay**?)", "a ; is probably missing at the end of line 2".
- **It shows how much memory it uses** (program space and RAM), and warns when RAM is over 75%.
- **You get a `.hex` file to upload,** with the avrdude command for the Pi.
- **Sketches the AI writes are compiled before you see them.** If one doesn't compile, the AI gets one go at fixing it; if that fails too, the answer says so.

Setup on the Pi: `sudo apt install gcc-avr avr-libc arduino-core-avr avrdude`. Built-in libraries (Wire, SPI, EEPROM, SoftwareSerial) work. Others, like Servo, go in `~/Arduino/libraries/` (the same place the Arduino IDE uses). Boards: Uno, Nano and Mega.

## 🍓 Raspberry Pi HATs
"a raspberry pi hat with 3 LEDs and 2 buttons" makes a 65 × 56.5 mm board that matches the Pi's mounting holes and 40-pin header. LEDs go on GPIO 17, 27, 22…, buttons on GPIO 23, 24…, and a buzzer on GPIO 18. You also get starter Python code that uses gpiozero. Solder a 2×20 **female** header on the bottom.

## 🖨️ G-code for your 3D printer
Under any 3D model, pick your printer (Ender 3, Prusa MK3 or Bambu A1) and material (PLA, PETG or TPU), then press **🖨️ Make G-code**. The Pi slices it with PrusaSlicer (or Slic3r on older systems; `bash setup-all.sh` installs whichever your system has) and tells you the layers, roughly how long it takes to print and how much filament it uses. Check the temperatures match your printer.

## 📴 Offline Wikipedia
Download a Wikipedia **.zim** file from library.kiwix.org (the "nopic" or "mini" English ones fit on a small card) and put it in `~/kiwix`. Then install the reader: `pip install libzim`. When the internet is down, lookups come from it, marked 📴. You can also choose to use it first (Settings → About → Offline Wikipedia).

## 🧠 Your tiny brains
Three small numpy models learn from **your own** chats:
- **🧭 Router:** guesses which tool a question needs, so lookups start early.
- **✏️ Spelling:** learns your usual typos, then fixes them instantly with no AI call.
- **🏷️ Titles:** learns how you like chats titled.

Each one switches itself on only after passing a test on chats it didn't learn from. They're never saved to disk (your chats are encrypted): they're retrained when you sign in and after every 10 messages. See them in Settings → About.

## 🤖 My builds
In Memory, turn on **Remember what I'm building** (it's off by default). When you say "I'm building a line-following robot with an Arduino Nano and an L298N", it's saved with the parts it recognises. Robotics answers then use the parts you really have. You can add, see and delete builds on the Memory page.

## 🗣️ Talk with it
Press **🗣️** next to the message box:
- **Conversation:** just talk. It answers out loud when you stop, then listens again. The answers are also written in the chat. Say "bye" or press End to stop.
- **✋ Interrupt:** start talking while it's speaking and it stops to listen. You can turn this off or make it more sensitive, or press ✋ Stop talking.
- **🌍 Language practice:** pick Spanish, French, German, Italian or Portuguese (hand-checked phrases), or Hindi, Japanese or Chinese (AI-written, so they may have mistakes). It says a phrase, you say it back, and every word turns green or red, with a score.

It needs voice typing set up on the Pi (`bash setup-voice.sh`) and a browser that's allowed to use the microphone (https, or the Pi's own address).

## 🔊 Smart speaker mode (a USB microphone and a speaker on the Pi)
Plug a USB microphone into the Pi (any port: it doesn't need a blue one) and run `bash setup-all.sh`. It finds the microphone,
lets you pick your Bluetooth speaker the first time, asks for an API key (Settings → API keys), and starts smart speaker mode
on every boot. Then just say **"Hey Pi, …"** from across the room. A beep means it heard you; talk over it to interrupt.
It says the answer a sentence at a time, so it starts talking a few seconds after you finish. A quick model listens for
"Hey Pi"; then a bigger, more accurate one (small.en, about 460 MB) writes your question down. Across a room it still gets
about 1 word in 4 wrong, so talking closer to the mic helps most. When it isn't sure what you said, it says "Sorry, I didn't
catch that" and listens again; you can also just say the right question over a wrong answer.

**🖥️ Faster with a PC helper.** A Windows PC on the same Wi-Fi can write the questions down for the speaker, about 3x faster
than the Pi (1.6 s instead of about 5 on Akshaj's i7-8700). In PowerShell on the PC:

```powershell
powershell -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/akshajtripathi24-ui/pi-self-learning-ai/main/setup-pc-helper.ps1 | iex"
```

The Pi finds it by itself and still listens for "Hey Pi" on its own: only the question after "Hey Pi" goes to the PC, and
nothing is saved there. When the PC is off or asleep, the Pi does it itself. (`"pc_helper": "off"` in speaker.json turns it off.)

**🧠 It also trains Pi AI's helper brain** every night at 1 am (about 15 minutes for 35 facts, longer for more): the Pi sends it the
checked facts it learned (never your "about you" ones), the PC fine-tunes a small 0.5B model (8 rounds, with replay so it
doesn't forget), and the Pi downloads it, tests it and keeps it only if it passes. Leave the PC on at night (not asleep), or press
**🧠 Train the helper brain now** on the Self-training page. How it works: [guide 11](11-self-training.md#-the-helper-brain-trained-on-your-pc-every-night).

The setup downloads the more accurate model with wget. If you ever need to download it by hand (about 460 MB), then restart the speaker:

```bash
mkdir -p ~/voice/whisper-small.en && cd ~/voice/whisper-small.en && for f in config.json tokenizer.json vocabulary.txt model.bin; do wget -c "https://huggingface.co/Systran/faster-whisper-small.en/resolve/main/$f" || break; done; cd ~/selflearning && systemctl --user restart pi-ai-speaker
```
Its log: `journalctl --user -u pi-ai-speaker -f` shows how long each step took. If it misses you, stop it
(`systemctl --user stop pi-ai-speaker`), run `python3 speaker.py --debug` to see what it heard, then start it again.
Keep the speaker a metre or so from the microphone. If its log shows answers but you hear nothing, check where the sound goes:
`python3 ~/selflearning/speaker.py --test-sound` lists the Pi's speakers, reconnects a paired Bluetooth speaker if it dropped,
and says "Can you hear me?". If it mishears you, `python3 ~/selflearning/speaker.py --test-mic` has you read 5 sentences and
scores how many words it got right, through the echo canceller and straight from the USB mic. If the USB mic does better, add
`"listen_through": "usb_mic"` to `~/.config/pi-ai/speaker.json` and restart it (`systemctl --user restart pi-ai-speaker`).

## 🔁 Accounts
- **Switch accounts:** click your name at the bottom of the menu. Up to 4 accounts can stay signed in on one browser, and one tap switches between them. **＋ Add another account** signs in a new one without signing out the others. Anyone using that browser can switch, so log out on shared computers.
- **Profile card:** the top of the account page shows your name, how long you've been here, your chats, your answered questions and two-step sign-in. Jump buttons take you to each section.

## 👪 Family projects
On the Projects page, under **Family projects**, share a project with accounts in your family (Settings → Family):
- 👑 **Owner:** changes everything, chooses who's in it and deletes it.
- ✏️ **Member:** changes the instructions and the shared notes.
- 👀 **Viewer:** uses it in their own chats.

Everyone's chats stay their own and stay encrypted. Only the project's name, instructions and notes are shared.

## 🧰 MCP servers (tools on your network)
The Pi's owner adds servers in Settings → MCP servers: a name, the address (only addresses on your network) and a key, if the server needs one. In a chat, type **@name** and your question, or "@name tools" to see what the server can do. Tools that only read things run straight away. A tool that could change something (like turning on a light) shows what it would do and waits for **▶ Run it**.

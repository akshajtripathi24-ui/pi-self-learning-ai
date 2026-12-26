# 0. Start here: the whole project, step by step

**Time:** about 30–60 minutes the first time (the setup command downloads the AI models), then a few minutes to try each part.
**You need:** a Raspberry Pi 5 (16 GB is best; 8 GB works with the 3B model) with Raspberry Pi OS (64-bit), connected to the
internet, and a computer or phone on the same Wi-Fi. Everything else is optional (a USB microphone and a speaker for "Hey Pi",
a webcam, and a Windows PC for the helper brain).

---

**Step 1. Install everything with one command.** On the Pi, paste this one line:
```bash
sudo apt update && sudo apt install -y git && git clone https://github.com/akshajtripathi24-ui/pi-self-learning-ai ~/selflearning && cd ~/selflearning && bash setup-all.sh
```
It installs and sets up everything, starts Pi AI, makes it start on every boot, and checks the web page opens. If a USB
microphone is plugged in, it also sets up smart speaker mode, and asks you to pick your Bluetooth speaker.
✅ You're done when it ends with a list of ✅ (anything with ❌ says what to do).

**Step 2. Open it.** On any device on your Wi-Fi, open **http://raspberrypi.local:8100** (or `http://YOUR-PI-IP:8100`).
✅ You're done when the chat opens. Ask it anything, like "how does a servo work?".

**Step 3. Watch the math AI teach itself.** Open **🧮 Math AI**. Check back every 10 minutes: the level goes up, and the ❌ turn into ✅.
✅ You're done when it reaches level 3 (about 15–30 minutes).

**Step 4. Start self-training.** Open **🔁 Self-training** and press **▶ Start self-training**. It quizzes itself on Wikipedia
and only learns facts that pass its checks. See [11. Self-training](11-self-training.md).
✅ You're done when **Facts learned** starts going up.

**Step 5. Run the collapse experiment.** Open **🔬 Collapse experiment** and press **▶ Start the experiment**. Come back in
about half an hour. Then tick **keep the real facts**, run it again, and compare.
✅ You're done when you've seen the sentences get weirder round after round, and stay normal with real facts.

**Step 6 (optional). "Hey Pi".** With a USB microphone and a speaker on the Pi, say "Hey Pi, …" from across the room.
Test it with `python3 speaker.py --test-sound` and `python3 speaker.py --test-mic`. See [17. Voice, tools and family](17-voice-tools-and-family.md).
✅ You're done when it beeps and answers out loud.

**Step 7 (optional). The PC helper.** On a Windows PC on the same Wi-Fi, run its one setup command (in [guide 17](17-voice-tools-and-family.md)).
It writes down "Hey Pi" questions faster, and trains the 🧠 helper brain every night at 1 am. Leave the PC on at night.
✅ You're done when the Self-training page says "🧠 Helper brain … v1 kept" the next morning.

**Update later (also one command):** `cd ~/selflearning && git pull && bash setup-all.sh` (anything already done is skipped).

---

**Stuck?** See [5. Troubleshooting](05-troubleshooting.md). The [build log](06-build-log.md) has every problem we hit, and how it got fixed.

# 1. Install it

> **The quick way:** one command sets up everything (packages, the AI model, pictures, voice with language practice, circuit boards, the Arduino
> compiler, the 3D printer slicer, STEP files and offline Wikipedia), starts it, and checks the web page opens. On a new Pi:
> ```bash
> sudo apt update && sudo apt install -y git && git clone https://github.com/akshajtripathi24-ui/pi-self-learning-ai ~/selflearning && cd ~/selflearning && bash setup-all.sh
> ```
> And to update it later (run it after every `git pull`; anything already done is skipped):
> ```bash
> cd ~/selflearning && git pull && bash setup-all.sh
> ```
> `SKIP_WIKI=1 bash setup-all.sh` skips the offline Wikipedia download (about 1 GB).

## Or step by step (only the basics)
If you'd rather see each step, this installs the core project without the AI models, pictures, voice and the rest.
Run every command on the Pi, one line at a time.

```bash
sudo apt update
sudo apt install -y git python3-numpy python3-cryptography python3-pil python3-docx python3-openpyxl python3-reportlab python3-pandas python3-matplotlib poppler-utils openscad
pip3 install --break-system-packages python-pptx
git clone https://github.com/akshajtripathi24-ui/pi-self-learning-ai ~/selflearning
cd ~/selflearning
bash setup-autostart.sh
```

| Command | What it does |
|---|---|
| `sudo apt install -y git python3-numpy python3-cryptography python3-pil python3-docx python3-openpyxl python3-reportlab python3-pandas python3-matplotlib poppler-utils openscad` | Installs git, **numpy** (the Python package for fast math with big lists of numbers: the AI's brain is about 100,000 numbers), **cryptography** (locks accounts and chats), and the packages that read and make files: Pillow (pictures), python-docx (Word), openpyxl (Excel), ReportLab (PDF), pandas and matplotlib (answering questions about spreadsheets, and charts), poppler (reading PDFs) and OpenSCAD (3D models) |
| `pip3 install --break-system-packages python-pptx` | Makes PowerPoint slide decks (it isn't in Raspberry Pi OS's own packages) |
| `git clone … ~/selflearning` | Downloads this project into a folder called `selflearning` |
| `bash setup-autostart.sh` | Starts it in the background and makes it start whenever the Pi boots |

Then open **http://raspberrypi.local:8100** (or `http://YOUR-PI-IP:8100`).

## Running next to your other projects
It uses port **8100**: the stock tracker uses 8000, the Space Station Tracker 8080 and the Docking AI 8090, so all four can run together. It runs at slightly lower priority so the others stay quick. **The chatbot (part 2) uses all 4 processor cores**, so pause the Docking AI while the chatbot practices.

## Useful commands
```bash
systemctl is-active selflearning          # is it running? (should say: active)
journalctl -u selflearning -n 30          # the last 30 lines of its log
sudo systemctl restart selflearning       # restart it (the math AI keeps what it learned)
```

## Update to the newest version
```bash
cd ~/selflearning && git pull && bash setup-all.sh
```

## Uninstall
```bash
sudo systemctl disable --now selflearning
sudo rm /etc/systemd/system/selflearning.service
rm -rf ~/selflearning
```

**Next:** [2. The self-taught math AI](02-math-ai.md)


## Optional extras
- **Circuit boards:** `sudo apt install -y kicad kicad-footprints` (about 1 GB). See [14-circuit-boards.md](14-circuit-boards.md).
- **Voice:** `bash setup-voice.sh` (about 210 MB). See [12-images-and-files.md](12-images-and-files.md).
- **Pictures:** `bash setup-images.sh` (about 2 GB). See [12-images-and-files.md](12-images-and-files.md).

## Two models on one port: smart and fast (Pi 5 with 8 GB or more)
```bash
bash setup-two-models.sh
```
This puts the **4B** (smarter) and the **2B** (about twice as fast) behind **one** port (8099), using llama.cpp's router mode: one server holds both models, and each request names the one it wants. Every answer picks one automatically:
- **🧠 the 4B** for writing, explaining ("why…", "how does…"), code, files, essays, thinking mode, study mode and long questions
- **⚡ the 2B** for quick questions (facts, greetings, sums that Python checks anyway), and for the background jobs: chat titles, the Chatbot practice and self-training

Each answer shows which model wrote it, next to how long it took (⏱️ 6 s · 🧠 4B). Both models are loaded when Pi AI starts, so the first question doesn't wait. They use about 4.5 GB together. To go back to one model:
```bash
bash setup-llamacpp.sh 4b
```

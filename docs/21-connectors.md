# 🔌 Connectors: Pi AI reads your other projects

Like Claude's connectors: when a question needs one of your own projects, Pi AI reads that project's API on your Pi (or home network) and answers from it. It only **reads**, and never changes anything.

| Connector | Ask things like | It reads |
|---|---|---|
| 🛰️ ISS tracker (port 8080) | "When does the space station fly over next?", "Who's on the space station?", "Where is the ISS right now?" | `/api/passes`, `/api/crew`, `/api/now` |
| 📈 Stock tracker (port 8000) | "What's the AAPL stock price?", "Is the stock market up today?" | `/api/quote`, `/api/market` |
| 🚀 Docking AI (port 8090) | "How is my docking AI doing?" | `/api/status` |
| 🌦️ Weather station (your ESP32's address) | "What does my weather station say?", "How hot is it in my room?" | `/data` |

## Permission
The first time, it asks: **✅ Allow once**, **Always allow** or **Deny**. Answers from a project are marked **🔌 From your project** and name which one.

## Settings → 🔌 Connectors
For each one: its **address** (where it runs, like `http://127.0.0.1:8080`, or your ESP32's address like `http://192.168.1.60`) and its **permission**: Ask first, Always allow, or Off.

## Honest notes
- If a project isn't running, the answer says it couldn't reach it.
- Times are turned into readable dates, and the AI is told the time now, so it says "will" for passes still to come.
- The **smart home** isn't a connector yet: it has its own login, and reading a camera or a door lock needs more care than this.
- Not tested yet with the real projects running on the Pi: the tests used stand-ins that answer the same way.

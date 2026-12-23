# 🔌 Pi AI's API

Your own programs can ask Pi AI questions, the same way programs use the Claude API. Pi AI's API is shaped like Claude's Messages API, so code written for one looks almost the same for the other.

## 1. Make a key
Settings → 🔑 API keys → type what it's for → **＋ Make a key**. Copy it straight away: it's only shown once. (The Pi keeps just a fingerprint of it, so not even someone with the SD card can read your keys.) Delete a key there to stop it working.

## 2. Ask a question
From a program on your home network (use your Pi's address):
```python
import json, urllib.request

KEY = "piai-..."                     # your key
req = urllib.request.Request(
    "http://pi5.local:8100/v1/messages",
    json.dumps({
        "max_tokens": 200,
        "system": "Answer in one short sentence.",
        "messages": [{"role": "user", "content": "Why do robots need sensors?"}],
    }).encode(),
    {"Content-Type": "application/json", "x-api-key": KEY},
)
answer = json.load(urllib.request.urlopen(req))
print(answer["content"][0]["text"])
print(answer["pi_ai"]["checked_by"])  # "math engine", "python", or None (from the AI model)
```

## What you get back
```json
{"id": "msg_…", "type": "message", "role": "assistant", "model": "pi-ai-2",
 "content": [{"type": "text", "text": "Robots need sensors to perceive their environment…"}],
 "stop_reason": "end_turn", "usage": {"input_tokens": 13, "output_tokens": 21},
 "pi_ai": {"checked_by": null, "model": "qwen3.5-2b-q4_0"}}
```
- Math, letters, dates, units, capitals and the other exact things are answered by the **math engine** or **Python** (`checked_by` says which), like in the chat.
- Everything else comes from the AI model. `usage` is an estimate (about 1.3 tokens a word).

## Other addresses
| Address | What it does |
|---|---|
| `POST /v1/messages` | Ask a question (a conversation: `messages` alternate `user` and `assistant`, ending with `user`) |
| `POST /v1/messages/count_tokens` | How many tokens some messages are, counted by the model itself |
| `GET /v1/models` | Which model is running |

## Limits
- **20 requests a minute per key**, so other people can still use the Pi. Too many gets a 429 error.
- Answers can be up to 1,024 tokens.
- Errors look like the Claude API's: `{"type": "error", "error": {"type": "authentication_error", "message": "…"}}`.
- Keep it on your home network. Don't open the Pi to the internet.

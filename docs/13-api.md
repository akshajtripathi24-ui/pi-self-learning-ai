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

## 🧱 Structured outputs (JSON that matches your schema)
Add `output_format` with a JSON schema. llama.cpp turns the schema into a grammar, so the model can only write matching JSON, and Python checks it again (one retry, then an error, never broken JSON).
```json
{"messages": [{"role": "user", "content": "Name our solar system, its 3 planets closest to the Sun, and how many moons Mars has."}],
 "max_tokens": 200,
 "output_format": {"type": "json_schema", "schema": {"type": "object",
   "properties": {"name": {"type": "string"}, "planets": {"type": "array", "items": {"type": "string"}, "minItems": 3, "maxItems": 3},
                  "moons_of_mars": {"type": "integer"}},
   "required": ["name", "planets", "moons_of_mars"], "additionalProperties": false}}}
```
The answer's text is the JSON: `{"name": "Our Solar System", "planets": ["Mercury", "Venus", "Earth"], "moons_of_mars": 2}`. The shape is guaranteed, but the facts inside still come from a small model.

## 🔧 Tool use (your own tools)
Describe your tools. Pi AI either answers, or asks for a tool with `stop_reason: "tool_use"`. Your program runs the tool and sends the result back, like with Claude.
1. You send `tools` and the question.
2. It answers with `{"type": "tool_use", "id": "toolu_…", "name": "get_weather", "input": {"city": "Paris", "unit": "celsius"}}`.
3. You run it, and send the conversation back with a `tool_result` block. Then it answers in words.

`tool_choice` can be `{"type": "auto"}` (the default), `{"type": "any"}` (must use a tool), `{"type": "tool", "name": "…"}` or `{"type": "none"}`. Up to 16 tools.

## Examples
**Python, with the official Anthropic library** (`pip install anthropic`). It works because the API has the same shape:
```python
import anthropic
pi = anthropic.Anthropic(base_url="http://192.168.1.50:8100", api_key="piai-YOUR-KEY")

r = pi.messages.create(model="pi-ai-2", max_tokens=300, messages=[{"role": "user", "content": "Why do robots need sensors?"}])
print(r.content[0].text)

tools = [{"name": "get_weather", "description": "Get the current weather for a city",
          "input_schema": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}]
msgs = [{"role": "user", "content": "What's the weather in Paris?"}]
r = pi.messages.create(model="pi-ai-2", max_tokens=200, tools=tools, messages=msgs)
if r.stop_reason == "tool_use":
    call = r.content[0]
    result = "14°C, light rain"                      # <- run your real tool here, with call.input
    msgs += [{"role": "assistant", "content": r.content},
             {"role": "user", "content": [{"type": "tool_result", "tool_use_id": call.id, "content": result}]}]
    r = pi.messages.create(model="pi-ai-2", max_tokens=200, tools=tools, messages=msgs)
print(r.content[0].text)                             # "The weather in Paris right now is 14°C, with light rain…"
```
**JavaScript (in Node, or the browser on your home network):**
```js
const r = await fetch("http://192.168.1.50:8100/v1/messages", {
  method: "POST",
  headers: {"Content-Type": "application/json", "x-api-key": "piai-YOUR-KEY"},
  body: JSON.stringify({max_tokens: 300, messages: [{role: "user", content: "Why do robots need sensors?"}]}),
});
const answer = await r.json();
console.log(answer.content[0].text);
```

## The ready-made Python client and command-line chat
`piai_client.py` (no extra libraries needed):
```python
from piai_client import PiAI
pi = PiAI("http://192.168.1.50:8100", "piai-YOUR-KEY")
print(pi.ask("Why do robots need sensors?"))
chat = pi.chat()                                  # remembers the conversation
print(chat.say("What is a servo?")); print(chat.say("How do I control one with an Arduino?"))
print(pi.ask_json("Name 3 planets", {"type": "object", "properties": {"planets": {"type": "array", "items": {"type": "string"}}}}))
```
**Chat in a terminal:** `python3 pi-ai-chat.py`. It asks for the address and key the first time and saves them in `~/.config/pi-ai-chat.json`, which only you can read. `/new` starts a new conversation and `/quit` leaves.

## Other addresses
| Address | What it does |
|---|---|
| `POST /v1/messages` | Ask a question (a conversation: `messages` alternate `user` and `assistant`, ending with `user`) |
| `POST /v1/messages/count_tokens` | How many tokens some messages are, counted by the model itself |
| `GET /v1/models` | Which model is running |

## Limits
- **20 requests a minute per key**, so other people can still use the Pi. Too many gets a 429 error.
- Answers can be up to 1,024 tokens (1,500 for structured and tool answers).
- Errors look like the Claude API's: `{"type": "error", "error": {"type": "authentication_error", "message": "…"}}`.
- Keep it on your home network. Don't open the Pi to the internet.

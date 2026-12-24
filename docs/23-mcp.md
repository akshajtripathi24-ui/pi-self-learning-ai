# 🔌 Pi AI as an MCP server

MCP (the Model Context Protocol) is how AI apps like Claude plug in tools. Pi AI is now an MCP server, so another AI app can use it as a tool, for example to get **exact math** from Python instead of guessing.

**Address:** `http://<your-pi>:8100/mcp` (the "streamable HTTP" kind of MCP)
**Key:** make one in Settings → 🔑 API keys (the same keys as the [API](13-api.md))

## Its tools

| Tool | What it does | Speed |
|---|---|---|
| `solve_math` | Exact math by Python: equations, percentages, fractions, units, Ohm's law, chemistry… with the steps. Says so when it can't. | instant |
| `look_up` | Short summaries of up to 3 Wikipedia articles, with links | a second or two |
| `ask_pi_ai` | Ask Pi AI anything. Exact when Python can work it out, otherwise the small model on the Pi, and it says which | seconds to a minute |

All three only read: they can't change anything on the Pi.

## Connect Claude Code (on a computer on your home Wi-Fi)

```bash
claude mcp add --transport http pi-ai http://192.168.1.50:8100/mcp --header "Authorization: Bearer piai-YOUR-KEY"
```

Use your Pi's address and your key. Then ask Claude Code something like "use pi-ai to solve 3x + 7 = 25".

## Test it with curl

```bash
curl -s http://192.168.1.50:8100/mcp -H "Authorization: Bearer piai-YOUR-KEY" -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

## Safety
- Every request needs a key. A wrong or missing key gets 401, and each key is limited to 20 requests a minute.
- Requests from web pages on other websites are refused (403), so a website you visit can't use your Pi AI behind your back.
- It only works on your home network. Apps that run in the cloud (like claude.ai's own connectors) can't reach a Pi at home. Don't open it to the internet to make that work.

## Tested
With the official MCP Python client (version 2.3):
- It connected (protocol 2025-06-18) and listed the 3 tools.
- `solve_math` "solve 3x + 7 = 25" gave x = 6 with the steps, and "15% of 240" gave 36.
- "why is the sky blue" was refused with "try ask_pi_ai instead".
- `look_up` "honey bee" returned the article with its link.
- `ask_pi_ai` answered in 1.5 seconds, labelled as written by the AI model.
- No key: 401. Another website: 403.

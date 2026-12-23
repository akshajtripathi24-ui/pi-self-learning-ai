#!/bin/bash
# Why is the AI slow? Prints what's using the Pi, its temperature, and how the AI model is running.
#   bash check-pi.sh
echo "== Temperature (it slows itself down above about 80-85 °C)"
vcgencmd measure_temp 2>/dev/null || echo "(no vcgencmd)"
T=$(vcgencmd get_throttled 2>/dev/null | cut -d= -f2)
echo "throttled=$T  (0x0 means fine; anything else means it slowed down: heat or a weak power supply)"
echo
echo "== The busiest programs right now"
ps -eo pcpu,pmem,etime,comm --sort=-pcpu | head -9
echo
echo "== Memory"
free -h | head -2
echo
echo "== The AI model server"
ps -o args= -C llama-server | tr ' ' '\n' | grep -E '\.gguf|^-t$|^-c$|^[0-9]+$|jinja|reasoning' | tr '\n' ' '; echo
systemctl is-active llamaserver selflearning dockingai 2>/dev/null | paste -sd' ' | sed 's/^/llamaserver, selflearning, dockingai: /'
echo
echo "== A speed test (about 20 seconds)"
python3 - <<'PY'
import json, time, urllib.request
body = {"messages": [{"role": "user", "content": "Write two sentences about the Moon."}], "max_tokens": 60, "chat_template_kwargs": {"enable_thinking": False}}
t = time.time()
r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8099/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=180))
n = r.get("usage", {}).get("completion_tokens", 0)
tm = r.get("timings", {})
print("%d tokens in %.1f s: %.1f tokens a second (writing: %.1f a second)" % (n, time.time() - t, n / max(0.1, time.time() - t), tm.get("predicted_per_second", 0)))
PY

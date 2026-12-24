"""A tiny Python client for Pi AI's API (feature 438). No extra libraries needed.

    from piai_client import PiAI
    pi = PiAI("http://192.168.1.50:8100", "piai-YOUR-KEY")
    print(pi.ask("Why do robots need sensors?"))

    chat = pi.chat()                 # a conversation that remembers what was said
    print(chat.say("What is a servo?"))
    print(chat.say("How do I control one with an Arduino?"))

    data = pi.ask_json("Name 3 planets", {"type": "object", "properties": {"planets": {"type": "array", "items": {"type": "string"}}}})
"""
import json
import urllib.error
import urllib.request


class PiAIError(Exception):
    pass


class PiAI:
    def __init__(self, url, key, timeout=300):
        self.url, self.key, self.timeout = url.rstrip("/"), key, timeout

    def _post(self, path, body):
        req = urllib.request.Request(self.url + path, json.dumps(body).encode(), {"Content-Type": "application/json", "x-api-key": self.key})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            try:
                raise PiAIError(json.load(e)["error"]["message"]) from None
            except (ValueError, KeyError, TypeError):
                raise PiAIError("HTTP %d" % e.code) from None

    def messages(self, messages, max_tokens=400, **extra):
        """The whole answer, shaped like the Claude API's."""
        return self._post("/v1/messages", dict({"messages": messages, "max_tokens": max_tokens}, **extra))

    def ask(self, question, max_tokens=400):
        """Just the answer's text."""
        return self.messages([{"role": "user", "content": question}], max_tokens)["content"][0]["text"]

    def ask_json(self, question, schema, max_tokens=400):
        """An answer that matches your JSON schema, already turned into Python data."""
        r = self.messages([{"role": "user", "content": question}], max_tokens, output_format={"type": "json_schema", "schema": schema})
        return json.loads(r["content"][0]["text"])

    def chat(self):
        return _Chat(self)


class _Chat:
    def __init__(self, pi):
        self.pi, self.history = pi, []

    def say(self, text, max_tokens=400):
        self.history.append({"role": "user", "content": text})
        try:
            answer = self.pi.messages(self.history[-20:], max_tokens)["content"][0]["text"]
        except PiAIError:
            self.history.pop()
            raise
        self.history.append({"role": "assistant", "content": answer})
        return answer

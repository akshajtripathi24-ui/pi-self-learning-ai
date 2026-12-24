"""📎 More of the local API, shaped like the Claude API (features 682, 685, 686).

- Files (686): POST /v1/files uploads a file (JSON {"filename", "data": base64}, or the raw bytes with ?filename=...);
  GET /v1/files lists them, GET /v1/files/<id> shows one, GET /v1/files/<id>/content downloads it, DELETE removes it.
  They're kept in the same locked file store as the chat's files, so you need to have signed in to Pi AI once since
  the Pi started (that's when your key is unlocked).
- Documents and citations (685): a user message can hold {"type": "document", "source": {...}, "citations": {"enabled": true}}.
  The source can be {"type": "text", "data": "..."}, {"type": "file", "file_id": "..."}, {"type": "content", "content": [...]}
  or {"type": "base64", "media_type": "application/pdf", "data": "..."}. With citations on, each sentence of the answer
  that matches a sentence in a document gets a citation (char_location: the quoted text and where it is).
  Python finds the quotes by matching words, so a sentence the AI wrote in its own words may not get one.
- Message batches (682): POST /v1/messages/batches with {"requests": [{"custom_id", "params"}]} (up to 100). They're
  answered one at a time in the background (people chatting always go first). GET /v1/messages/batches/<id> shows
  progress; GET /v1/messages/batches/<id>/results gives one JSON line per request.
"""
import base64
import json
import mimetypes
import re
import secrets
import threading
import time

import claims
import files as files_mod

MAX_DOC_CHARS = 6000


def file_info(info):
    return {"type": "file", "id": info["id"], "filename": info["name"], "size_bytes": info.get("size"),
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(info.get("time", time.time()))),
            "mime_type": info.get("mime") or mimetypes.guess_type(info["name"])[0] or "application/octet-stream", "downloadable": True}


def documents_from(message, store, owner):
    """The documents in a user message: [{"title", "text", "cite"}]."""
    docs = []
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
        return docs
    for b in content:
        if not isinstance(b, dict) or b.get("type") != "document":
            continue
        src, text = b.get("source") or {}, ""
        kind = src.get("type")
        if kind == "text":
            text = str(src.get("data") or "")
        elif kind == "content":
            text = "\n".join(str(x.get("text", "")) for x in (src.get("content") or []) if isinstance(x, dict))
        elif kind == "file":
            got = store.get(owner, str(src.get("file_id") or "")) if store else None
            if not got:
                raise ValueError("There's no file with id %s (or you haven't signed in to Pi AI since the Pi started)." % src.get("file_id"))
            text = "\n\n".join(t for _, t in got[1])
        elif kind == "base64":
            try:
                raw = base64.b64decode(src.get("data") or "")
            except ValueError:
                raise ValueError("The document's base64 data isn't valid.")
            ext = {"application/pdf": ".pdf", "text/plain": ".txt", "text/markdown": ".md", "text/html": ".html"}.get(src.get("media_type"), ".txt")
            text = "\n\n".join(t for _, t in files_mod.extract("document" + ext, raw)["parts"])
        else:
            raise ValueError("A document's source type must be text, content, file or base64.")
        docs.append({"title": str(b.get("title") or "Document %d" % (len(docs) + 1))[:120], "text": text[:MAX_DOC_CHARS],
                     "cite": bool((b.get("citations") or {}).get("enabled"))})
    return docs


def docs_prompt(docs):
    return ("Answer using these documents. Use their exact words where you can, and say so if they don't contain the answer.\n\n" +
            "\n\n".join("<document index=\"%d\" title=\"%s\">\n%s\n</document>" % (i, d["title"], d["text"]) for i, d in enumerate(docs)))


def _sentences_with_spans(text):
    for m in re.finditer(r"[^.!?\n]+[.!?]?", text):
        s = m.group(0).strip()
        if len(s.split()) >= 4:
            start = m.start() + (len(m.group(0)) - len(m.group(0).lstrip()))
            yield s, start, start + len(s)


def cite(answer, docs):
    """The answer as content blocks; sentences that match a document sentence carry a char_location citation."""
    cands = [(i, s, a, b, claims._words(s)) for i, d in enumerate(docs) if d["cite"] for s, a, b in _sentences_with_spans(d["text"])]
    blocks = []
    for sent in re.split(r"(?<=[.!?])\s+|\n+", answer.strip()):
        if not sent.strip():
            continue
        w = claims._words(re.sub(r"[*_`#>]", "", sent))
        best, score = None, 0.0
        for c in cands:
            shared = len(w & c[4])
            if shared < 2:
                continue
            sc = shared / len(c[4])                          # (how much of the document's sentence the answer's sentence covers)
            if sc > score:
                best, score = c, sc
        block = {"type": "text", "text": sent + " "}
        if best and score >= 0.6:
            i, s_, a_, b_, _ = best
            block["citations"] = [{"type": "char_location", "cited_text": s_, "document_index": i, "document_title": docs[i]["title"],
                                   "start_char_index": a_, "end_char_index": b_}]
        blocks.append(block)
    if blocks:
        blocks[-1]["text"] = blocks[-1]["text"].rstrip()
    return blocks or [{"type": "text", "text": answer}]


class Batches:
    """Message batches, answered in the background one at a time."""

    def __init__(self, lab):
        self.lab, self.batches, self.lock = lab, {}, threading.Lock()

    def create(self, owner, body):
        reqs = body.get("requests") if isinstance(body, dict) else None
        if not isinstance(reqs, list) or not reqs:
            raise ValueError("requests must be a non-empty list of {custom_id, params}.")
        if len(reqs) > 100:
            raise ValueError("A Pi answers slowly, so a batch can have at most 100 requests.")
        ids = [str(r.get("custom_id") or "") for r in reqs if isinstance(r, dict)]
        if len(ids) != len(reqs) or not all(ids) or len(set(ids)) != len(ids):
            raise ValueError("Each request needs its own custom_id.")
        bid = "msgbatch_" + secrets.token_hex(10)
        b = {"id": bid, "owner": owner, "created": time.time(), "ended": None, "cancel": False,
             "requests": [{"custom_id": r["custom_id"], "params": r.get("params") or {}} for r in reqs], "results": []}
        with self.lock:
            mine = [x for x in self.batches.values() if x["owner"] == owner and not x["ended"]]
            if len(mine) >= 3:
                raise ValueError("You already have 3 batches running. Wait for one to finish.")
            self.batches[bid] = b
        threading.Thread(target=self._run, args=(b,), daemon=True).start()
        return self.view(b)

    def _run(self, b):
        for r in b["requests"]:
            if b["cancel"]:
                b["results"].append({"custom_id": r["custom_id"], "result": {"type": "canceled"}})
                continue
            while self.lab.chat.busy:                     # (people chatting go first)
                time.sleep(2)
            try:
                p = dict(r["params"], _owner=b["owner"])
                p.pop("stream", None)
                msg = self.lab.api_answer(p)
                b["results"].append({"custom_id": r["custom_id"], "result": {"type": "succeeded", "message": msg}})
            except Exception as e:
                b["results"].append({"custom_id": r["custom_id"], "result": {"type": "errored", "error": {"type": "invalid_request_error", "message": str(e)[:300]}}})
        b["ended"] = time.time()

    def get(self, owner, bid):
        b = self.batches.get(bid)
        return b if b and b["owner"] == owner else None

    def view(self, b):
        done = {k: sum(1 for r in b["results"] if r["result"]["type"] == k) for k in ("succeeded", "errored", "canceled")}
        t = lambda x: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(x)) if x else None
        return {"id": b["id"], "type": "message_batch", "processing_status": "ended" if b["ended"] else ("canceling" if b["cancel"] else "in_progress"),
                "request_counts": {"processing": len(b["requests"]) - len(b["results"]), "succeeded": done["succeeded"],
                                   "errored": done["errored"], "canceled": done["canceled"], "expired": 0},
                "created_at": t(b["created"]), "ended_at": t(b["ended"]),
                "results_url": "/v1/messages/batches/%s/results" % b["id"] if b["ended"] else None}

    def list(self, owner):
        return [self.view(b) for b in sorted(self.batches.values(), key=lambda x: -x["created"]) if b["owner"] == owner][:20]

    def results(self, b):
        return "\n".join(json.dumps(r) for r in b["results"]) + "\n"

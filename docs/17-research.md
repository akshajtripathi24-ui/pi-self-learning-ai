# 🔬 Research mode

Start a message with **"research"** (or "do some research on", "write a report on", "deep dive into", or `/research`), and Pi AI writes a short report with numbered sources, like Claude's Research mode.

```
Research how honey bees make honey
Write a report on the Moon landing
/research volcanoes
```

## What it does
1. **Plans** several searches, one for each side of the question: what it is, how it works, its history, why it matters and what's next.
2. **Searches and reads** up to 6 Wikipedia articles (one new article per search), keeping the sentences that fit your question best. You see each step as it happens: 🔎 searching, 📖 reading, ✍️ writing.
3. **Writes** a report with a # title, ## sections and a ## Summary. Every sentence ends with the number of its source, like [2]. It always uses the smart model (🧠) when there are two.
4. **Checks** the report:
   - every [number] must be a real source (a made-up [9] is flagged, not linked)
   - every number in the report must be in the sources
   - if more than a third of its sentences have no source number, it says so

The source numbers are links: tap [2] to open that article. The full list of sources is under the report.

## Honest limits
- It only reads **Wikipedia**, the same as the rest of Pi AI. That keeps it safe and free, but it's not the whole internet.
- A small model can still word things in ways the sources don't quite say. The source numbers are there so you can check.
- On a Pi it takes a few minutes: about half a minute to search and read, and then the writing (about 400 words).

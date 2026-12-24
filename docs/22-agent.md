# 🤖 Agent mode

Like Claude working through a job by itself: give Pi AI a bigger job, and it plans the steps, waits for your OK, then does them one after another.

```
/agent make a study guide about volcanoes as a Word document
/agent make 4 slides about honey bees
agent: write a report on the ISS with how fast it goes, as a PDF
```

## 1. The plan (it waits for you)
It breaks the job into 2 to 5 steps, each with one tool, and shows them as a checklist. **Nothing happens until you press ▶ Run it.** If you want something different, change the job and ask again.

| Tool | What it does |
|---|---|
| 🔎 Research | Reads Wikipedia articles about a topic |
| ✍️ Write | Writes from what was found (with source numbers), building on earlier steps |
| 🧮 Math | An exact calculation by Python |
| 📄 File | Makes the final Word, PDF, slides, spreadsheet or e-book file, opened again to check it works |

Python checks the AI's plan:
- only these tools
- the file comes last
- a "Math" step that isn't really a calculation becomes writing
- empty steps are dropped

If the plan still doesn't make sense, Python makes a simple one: research, write, and make the file if you asked for one.

## 2. Running it
Each step shows ⏳ while it works, then ✅ (with what it did, like "3 articles" or "407 words") or ⚠️ if something went wrong. Each step gets the results of the ones before it, the way Claude's helpers (subagents) hand work to each other. At the end you get the written result, its sources, and the file.

## Honest notes
- On the 4-core test computer, a 4-step job took about 40 to 60 seconds. On a Pi, expect a few minutes.
- The plan is only as good as a small model's plan. That's why Python checks it and you OK it first.
- It can't browse the whole web, run code, or change files on your Pi: only the four tools above.

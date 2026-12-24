# 🤔 Thinking mode

Like Claude's extended thinking: before answering, the AI works the question through step by step. You can open its reasoning in a fold-out box under the answer.

## The 🤔 button has three settings
Press it to go Off → **Auto** → **Always** → Off.
- **Off:** it answers straight away.
- **Auto** (the button shows a small "A"): it thinks first **only** for puzzles and multi-step questions, like riddles, "if it takes…", "how long would it take…", "what comes next", "prove that…" and "step by step". Everything else is answered straight away. Answers it thought about by itself say "🤔 It thought first by itself".
- **Always:** it thinks before every answer. Slower, but careful.

## The thinking budget
Settings → Appearance → 🤔 Thinking budget:

| Budget | How much it can think | On a Pi |
|---|---|---|
| Short | about 300 words | about a minute |
| Medium | about 600 words | 2 to 3 minutes |
| Long | about 1,500 words | 5 minutes or more |

When it uses up its budget, it stops thinking and writes the answer from its notes so far.

## Honest notes
- A bigger budget helps with puzzles. In a test, the "5 machines, 5 minutes, 5 widgets" puzzle was **wrong** with the medium budget (it said 100 minutes) and **right** with the long one (5 minutes).
- A small model can still reason its way to a wrong answer, so check the steps in the fold-out box.
- Math, dates, units and the other exact things don't need thinking: Python works those out exactly anyway.

## Setup
Thinking needs the model server started with `--jinja`. `setup-llamacpp.sh 2b` / `4b` and `setup-two-models.sh` already do this.

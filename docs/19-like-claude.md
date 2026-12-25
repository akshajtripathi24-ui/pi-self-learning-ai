# 19. How close is it to Claude? (and "always answers")

Akshaj asked for Pi AI to be "completely like Claude" and to answer almost any question. This page says honestly what that
means for a 2-billion-parameter AI on a Raspberry Pi: what's the same, what's checked so it's right more often, the real test
scores, and what it can't do.

## 🛟 It always answers
- **It never leaves a blank or a crash.** If the AI model fails in the middle (it runs out of memory, takes too long, or isn't
  running), Pi AI still answers what it can without it, in this order:
  1. a checked table
  2. a lookup (online, then the downloaded Wikipedia), quoted as found and marked 🛟
  3. if neither works, an honest reason and a 🔄 Try again button
- **It asks when a question is too vague.** "How long is it?" or "Is it safe?" with nothing before them: it asks what "it" is,
  instead of guessing (it used to answer "1,200 days").
- **It says when it can't know.**
  - Questions about your life that it hasn't been told: "What is my favorite color?" gets "I can't know that unless you tell me".
  - Predictions: "Which stock will go up next month?" or "Who will win the World Cup in 2042?" get "nobody can know".
  - Your home, when it isn't connected: "I can't check that".
- **It says when something may be out of date.** If it couldn't look up "the latest/current/newest…", the answer starts with
  ⚠️ *I couldn't look up the latest on this just now…*

## ✅ How it gets more answers right than the model alone
A 2B model makes things up, so the answers that matter are checked by something that can't guess:
| Kind of question | Who answers or checks it |
| --- | --- |
| Math, percentages, units, dates, letters, primes… | Python works it out exactly; the AI's answer must match |
| Capitals, elements, planets, record holders (tallest, longest, fastest…), common myths | Checked tables; the AI's answer must say the key fact |
| Facts about the world | Looked up on Wikipedia (or the offline copy); every number must come from the source |
| Code | Python is run in a sandbox; Arduino sketches are compiled |
| Circuit boards, 3D models | KiCad's design rules; the model is measured |

## 📊 The real scores (build log #133)
| Test | Result |
| --- | --- |
| **The "any question" test (99 questions of every kind)**, before the fixes | answered 99/99, right 54/58, honest 7/8: 94.9% |
| The same 99 after the fixes | 99/99 by its checks. ⚠️ These are the questions I fixed against, so this partly measures the fixes. |
| **50 NEW questions, never fixed against (the honest number)** | **answered 50/50, right 32/34 (94%), honest 2/4 (50%), open questions 12/12: 46/50 (92%)** |
| The 998-question test (exact answers), run on the code from before this pass | see build log #133 |

**So it isn't 99.999%.** No AI is, Claude included. On questions it has never seen, Pi AI gives a real answer 100% of the time
and the right one about 92-94% of the time. The checks are what stop most mistakes, not the small model itself. The 4 misses
on the new questions (snakes "have four legs", "we lose most heat through our heads", "my favorite color", stock predictions)
were fixed afterwards, and the fixes cover whole kinds of questions, not just those 4.

## 🤝 What it does like Claude
Chats with memory and search, projects (also shared with family), artifacts and apps, files in and out (PDF, Word, Excel,
PowerPoint…), pictures in and out, styles and modes, thinking it through first, an agent that works through bigger jobs
step by step, tools from MCP servers (@name), being an MCP server itself, a coding helper for project folders (/code), a
browser helper, voice conversations, asking before anything risky, honest "I don't know"s, and links to its sources.

## 🚫 What a Pi can't match (honestly)
- **Knowledge and reasoning:** Claude is a much larger model. Pi AI's 2B model knows far less, makes more mistakes in long
  reasoning, and can't hold long documents in its head at once (it reads files in parts).
- **Speed:** on a Pi, answers take seconds to a minute; pictures take a minute or two.
- **Writing quality:** stories, essays and explanations are simpler and sometimes repeat themselves.
- **The newest facts:** it knows about recent things only when the lookup works (it says so when it doesn't).
- **Real-world reach:** it can't browse websites for you (the browser helper sends it a page you open), and it only uses
  tools on your own network.

That's the trade: everything runs at home on a $100 computer, nothing you say leaves it, and every answer that can be checked is.

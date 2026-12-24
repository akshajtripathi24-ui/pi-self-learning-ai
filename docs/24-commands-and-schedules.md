# ⌨️ Your own commands, and ⏰ scheduled tasks

## Slash commands
Type `/` in the message box to see every command: the built-in ones and yours. Use the arrow keys and Enter, or tap one.

| Built in | What it does |
|---|---|
| `/wiki` | Look it up and answer |
| `/math` | Exact math |
| `/quiz` | Quiz me with 3 questions |
| `/draw` | Make a picture |
| `/explain`, `/summarize`, `/translate` | What they say |
| `/agent` | Plan a bigger job, then do it ([agent mode](22-agent.md)) |
| `/command` | Make your own command |

**Make your own** by chatting:
```
/command /eli5: Explain {input} like I'm 5, in 2 sentences
```
Then `/eli5 magnets` sends "Explain magnets like I'm 5, in 2 sentences". `{input}` is what you type after the command; without it, your words go at the end. You can also add and delete them in Settings → Skills (up to 30).

## Scheduled tasks and reminders
Ask in plain words:
```
every morning at 7, quiz me on 5 spelling words
quiz me on state capitals every weekday at 4pm
at 6:30 pm every Friday, give me a fun science fact
remind me at 5pm to do my homework
remind me tomorrow at 7:15 am to bring my robot to school
```
- A task runs through the AI and shows up as a new chat marked ⏰. A reminder just shows the reminder (no AI needed).
- When it's ready, a pop-up tells you if the page is open, and the chat list shows ⏰.
- "Morning" means 7 am, "afternoon" 3 pm, "evening" 6 pm, "night" 8 pm.
- See and delete them in Settings → Skills (up to 20).
- The task has to start with what to do ("quiz me", "tell me", "give me"…), so "I go to school every day" isn't taken as a task.

### Honest limits
- **It only runs while you're signed in on the Pi.** Your chats are locked with a key that only exists while you're signed in, so after the Pi restarts, sign in again.
- If the Pi is busy answering someone, a task waits and runs a bit later (it says how late). If it's more than 3 hours late (like the Pi was off), it skips that day and says it missed one, instead of quizzing you at midnight.
- Times are the Pi's own clock and time zone.

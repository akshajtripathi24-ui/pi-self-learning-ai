# 📊 Data analysis: ask questions about your spreadsheets

Attach a spreadsheet (📎, or drag it in) and ask about it in plain words. This works for anything: school grades, a science fair experiment, sports stats, pocket money, a sales list, weather readings.

```
Which month sold the most?
What's the average score?
Make a bar chart of points by player
Is rain linked to the number of visitors?
Clean up duplicates
```

## How it gets exact answers
The AI model never does the sums. Python (the **pandas** library) writes a short program from your question, runs it on your file, and the answer is what that program printed. Under the answer, **🐍 Show the code it ran** shows the program exactly as it ran, so you can check it or learn from it.

- Money and percentages like `$1,200` or `45%` are read as numbers.
- Words in your question are matched to the columns, including everyday words: "sold" finds a "Sales" column, "spent" finds "Cost".
- If the file has duplicate rows, the answer says so, because they change totals and averages.

## What you can ask
| Ask | You get |
|---|---|
| "Which … the most / the least?" | The top (or bottom) one, plus the next three |
| "Total …", "how much …" | The sum, and how many rows it came from |
| "Average …", "median …" | The average or the middle value |
| "How many rows are from North?" | A count |
| "Chart / graph / plot …" (bar, line or pie) | A chart, drawn by matplotlib |
| "Is … linked / correlated with …?" | The correlation, in plain words (and a reminder that a link isn't proof that one causes the other) |
| "Clean up duplicates" | A cleaned file to download |
| "Summarize this file" | The rows, the columns, and the statistics for each number column |

Works with **CSV**, **TSV** and **Excel (.xlsx)** files, up to 10 MB.

## Set it up on the Pi
```bash
sudo apt install -y python3-pandas python3-matplotlib
```

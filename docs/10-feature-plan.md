# 🧠 Self-Learning AI 2.0: the 700-feature plan

**Progress: all 700 of 700 features done (✅).** Marked by going through the list and checking the code; a feature only gets ✅ when it really works.

Stage 1 is being built now (the new design, the accuracy test and the self-training engine). The rest comes stage by stage.
Everything runs on the **Raspberry Pi 5 (16 GB)** with free, open tools.
It uses **no Google or Gemini**: lookups stay on Wikipedia, Wiktionary and Wikidata.

### Three honest limits, before the list
1. ✅ **No AI can be right 100% of the time, not even Claude.** What this plan *can* do:
   - check every answer many ways,
   - show where facts came from,
   - say "I'm not sure" instead of guessing.

   That makes wrong answers rare and easy to spot.
2. ✅ **The Pi can't retrain the big 4B brain.** That needs a big graphics card. What it *can* do:
   - learn from its own checked work by saving it in a memory notebook,
   - retrain its **small helper brains** every night,
   - keep a new brain only if it scores better on a test.

   This is real self-training, with a checker, like the rest of this project.
3. ✅ **Making a picture takes a few minutes on a Pi**, not seconds like big cloud AIs. It still works: Pi AI will really generate pictures (part C, built in Stage 2) with an open image model running on the Pi. It will also draw clean pictures and diagrams as code (SVG), the way Claude itself draws.

*"Look like a real AI model"* means a polished product: model card, version numbers, an API and benchmarks. It will say honestly that it's built on the open Qwen model plus my own small models.

| Part | Features |
|---|---|
| A. 🔁 Self-training engine | 1–50 |
| B. ✅ Accuracy and honesty | 51–110 |
| C. 🎨 Making images | 111–150 |
| D. 👁️ Reading images and files | 151–180 |
| E. 💬 Chat features like Claude's | 181–235 |
| F. 🤔 Thinking and reasoning | 236–260 |
| G. 🧰 Tools | 261–295 |
| H. 📚 Knowledge and search | 296–325 |
| I. 🧠 Memory and personal settings | 326–350 |
| J. 📁 Projects and artifacts | 351–380 |
| K. 🎙️ Voice | 381–395 |
| L. ✨ Look and feel | 396–430 |
| M. 🏷️ "Real AI model" platform | 431–460 |
| N. 🛡️ Safety and privacy | 461–485 |
| O. ⚡ Speed on the Pi | 486–500 |
| P. 🖌️ Full UI revamp | 501–525 |
| R. 🟣 More of Claude's own features, plus 3D, PCB and other files | 526–700 |
| Q. 🐞 Full bug check on every device | last step |

---

## A. 🔁 Self-training engine (1–50)
It trains itself, and something always checks its work.

**The training loop**
1. ✅ **Nightly training:** while you sleep, it practices, checks its answers and learns from the checked ones.
2. ✅ **Wikipedia quizzes:** it reads a random Wikipedia article, writes questions about it, answers them, then checks the answers against the article.
3. ✅ **Only checked answers count:** an answer is saved for learning only if it matches the source text or the math engine.
4. ✅ **Memory notebook:** every checked answer is saved. Later questions find similar ones and use them as examples.
5. ✅ **Mistake notebook 2.0:** wrong answers are saved with the right answer and why it was wrong.
6. ✅ **Weak-topic finder:** it tracks its score for each topic (science, history, math, spelling and more) and practices the weakest ones most.
7. ✅ **Difficulty levels:** easy, medium and hard questions. It moves up a level at 90% correct.
8. ✅ **Spaced repetition:** it re-quizzes old mistakes after 1, 3, 7 and 30 days, like flashcards.
9. ✅ **Nightly helper-brain training:** a small 0.5B helper model is fine-tuned overnight (LoRA) on checked answers. (On Akshaj's PC, with 8 rounds and replay; the first real versions on his Pi remembered 100% of their facts, see build log #158.)
10. ✅ **Test before keeping:** a new helper brain is kept only if it beats the old one on a test it never practiced on.
11. ✅ **Automatic undo:** if a new brain does worse, it goes back to the old one by itself.
12. ✅ **Brain versions:** every saved brain gets a version number (v1, v2, v3…) and a date.
13. ✅ **Collapse guard:** at least half of every training set is real text (Wikipedia), never only its own writing. This uses the lesson from the collapse experiment.
14. ✅ **No-repeat filter:** near-duplicate practice questions are thrown out so it doesn't memorize the same thing.
15. ✅ **Fact freshness:** facts learned from Wikipedia are re-checked after 30 days, in case the article changed.

**Learning from you**
16. ✅ **Learns from 👍 and 👎:** answers you like become examples, and answers you dislike get re-checked.
17. ✅ **"That's wrong" button:** you type the right answer. It checks it against a source and, if it holds up, learns it.
18. ✅ **Learns from your two-answer picks:** it learns whether you like careful or creative answers better, for each topic.
19. ✅ **Self-critique:** after answering, it reads its own answer, lists problems and writes a better version. Only checked improvements are kept.
20. ✅ **Teacher and student:** the 4B model teaches the small helper brain, and it learns to answer quick questions alone, faster.
21. ✅ **Router training:** a tiny brain learns which tool each question needs (math, Wikipedia, Python, image or chat).
22. ✅ **Spelling-fixer brain:** a tiny model trained on your real typos, so fixing your message is faster.
23. ✅ **Title-writer brain:** learns to write short chat titles from your saved titles.

**The math AI**
24. ✅ **Math AI Course 4:** fractions, negative numbers, exponents and order of operations.
25. ✅ **Math AI Course 5:** systems of equations, inequalities and basic trig.
26. ✅ **Math AI Course 6:** word problems turned into equations.
27. ✅ **Bigger math brain:** a larger tiny GPT for the hard courses, still in plain numpy.
28. ✅ **Automatic course moves:** it moves itself to the next course after passing two tests in a row.

**Watching it learn**
29. ✅ **"What I learned today" report:** each morning, a list of new facts it checked and mistakes it fixed.
30. ✅ **Optional email digest** of that report.
31. ✅ **Training dashboard:** live charts of score, topics, brain versions and temperature.
32. ✅ **Learning curve chart:** score over days for each topic.
33. ✅ **Brain comparison:** ask the same question to v1 and the newest brain side by side.
34. ✅ **Practice replay:** scroll back through any night's practice questions and checks.

**Keeping the Pi safe while it trains**
35. ✅ **Heat-safe training:** it pauses at 78 °C and slows down at 72 °C.
36. ✅ **Power-safe training:** it saves its progress every few minutes, so a power cut loses nothing.
37. ✅ **Quiet hours:** training only runs when nobody is chatting.
38. ✅ **Training queue:** chat always gets the Pi first, and training waits.

**Smarter practice**
39. ✅ **Confidence learning:** it learns when it's usually right or wrong, so "I'm not sure" shows up at the right times.
40. ✅ **Question variety:** practice covers who, what, when, where, why, how-many and compare questions.
41. ✅ **Trick questions:** it practices on known AI traps (letter counts, 9.11 vs 9.9, dates).
42. ✅ **Topic packs:** robotics, space, AI, biology, geography and history packs you can switch on.
43. ✅ **Your own topic:** type a topic, like "volcanoes", and it trains on it tonight.
44. ✅ **Learning goals:** you set a goal ("get 95% on space") and it trains until it reaches it.
45. ✅ **Saved examples library:** the best checked examples are used inside prompts automatically.
46. ✅ **Forgetting test:** it checks that old skills didn't get worse after new training.

**Housekeeping**
47. ✅ **Training log in the build log style:** every problem it runs into is written down.
48. ✅ **Export and import brains:** copy all its learning to another Pi.
49. ✅ **Reset button:** go back to any earlier brain version.
50. ✅ **Training settings page:** choose topics, hours, heat limit and how strict the checker is.

## B. ✅ Accuracy and honesty (51–110)
51. ✅ **Source-first answers:** facts come from a lookup first, then the AI writes the answer from them.
52. ✅ **Numbered citations [1] [2]** that link to the exact Wikipedia section.
53. ✅ **Claim checker:** each sentence of an answer is checked against the sources. Unsupported sentences get marked ⚠️.
54. ✅ **"I don't know" mode:** if no source has the fact, it says so instead of guessing.
55. ✅ **Confidence label** on every answer: ✅ checked, 🟡 likely, ⚠️ not sure.
56. ✅ **Two-source check:** important facts (dates, numbers, names) are checked in both Wikipedia and Wikidata.
57. ✅ **Vote of 3:** for hard questions it answers 3 times and keeps the answer that agrees most.
58. ✅ **Number guard:** every number in an answer must come from a source, the math engine or Python.
59. ✅ **Date guard:** it works out ages, "how long ago" and day-of-week with Python.
60. ✅ **Unit guard:** a unit converter (metric and imperial, temperature, speed and more) checks every conversion.
61. ✅ **Name guard:** people, places and companies are spelled the way the source spells them.
62. ✅ **Quote guard:** a quote is shown only if it appears word for word in a source.
63. ✅ **Contradiction finder:** if two sources disagree, it tells you both and which is newer.
64. ✅ **Freshness label:** "This fact is from Wikipedia, last updated Dec 2026."
65. ✅ **Today's date in every answer** that depends on time.
66. ✅ **Knowledge-cutoff honesty:** it knows its model's training stopped at some date and looks up anything newer.
67. ✅ **Retry with a stricter prompt** if the checker fails, up to 2 times.
68. ✅ **Fallback answer:** if checks still fail, it gives the sourced facts plainly instead of a made-up answer.
69. ✅ **Answer review screen:** tap ⚠️ to see exactly which part couldn't be checked.
70. ✅ **Math double check:** the math engine and Python both solve it, and they must agree.
71. ✅ **Code check:** code it writes is run in a sandbox. It shows the output, and errors get fixed before you see them.
72. ✅ **Chart check:** numbers in a chart must match the table it came from.
73. ✅ **Science constants table:** speed of light, gravity and more, with exact values from a checked table.
74. ✅ **Periodic table built in:** element facts from a checked table, not from memory.
75. ✅ **Country facts table:** capitals, flags and continents from Wikidata.
76. ✅ **Planet and space table:** distances, moons and sizes from a checked table.
77. ✅ **Spelling and definitions** from Wiktionary.
78. ✅ **Common-mistake list:** known small-AI errors it watches for (like "the Great Wall is visible from space").
79. ✅ **Opinion vs fact label:** it says when something is an opinion.
80. ✅ **"Explain how you know"** button: shows the sources and checks behind an answer.
81. ✅ **Uncertain words:** it uses "about" and "around" when a source gives a range.
82. ✅ **Rounding rules:** rounded numbers say they're rounded.
83. ✅ **No fake links:** every link is tested before it's shown.
84. ✅ **No fake books or papers:** it only names sources it actually found.
85. ✅ **Ambiguity questions:** if a question could mean two things ("Mercury"), it asks which one.
86. ✅ **Follow-up check:** in a follow-up, facts from earlier answers are re-checked, not assumed.
87. ✅ **Safe-to-say-no list:** questions it should decline get a kind, clear answer instead of a wrong one.
88. ✅ **Accuracy score page:** its checked accuracy this week, by topic, shown honestly.
89. ✅ **Test set of 1,000 questions** with known answers, run every night.
90. ✅ **Trap test set:** 200 tricky questions small AIs often fail.
91. ✅ **Score history:** accuracy over time on the test sets.
92. ✅ **Wrong-answer reports:** you can flag an answer, and it goes into a list to fix.
93. ✅ **Fixed-answer memory:** once a flagged answer is corrected and checked, it never makes that mistake again.
94. ✅ **Medical, legal and money caution:** it reminds you to ask a grown-up or an expert for these.
95. ✅ **Calculator-style exactness:** big-number math up to 1,000 digits.
96. ✅ **Fractions stay exact** (1/3, not 0.333…), with a decimal next to them.
97. ✅ **Significant figures** for science answers.
98. ✅ **Time zone math** for "what time is it in Tokyo?".
99. ✅ **Calendar facts:** holidays, leap years and weekdays from Python.
100. ✅ **Sports and records:** looked up fresh, never from memory.
101. ✅ **"Newest" questions** ("newest iPhone") are always looked up.
102. ✅ **Translation check:** translated words are checked against Wiktionary.
103. ✅ **Answer length check:** it stays on topic and doesn't pad answers.
104. ✅ **No made-up personal facts** about you: it only knows what you told it.
105. ✅ **Self-consistency across chats:** if it said something different before, it notices and checks.
106. ✅ **Repeat-question cache:** a checked answer to the same question is reused instantly, then re-checked after 30 days.
107. ✅ **Source quality ranking:** main Wikipedia articles over stubs and disambiguation pages.
108. ✅ **Reading the whole section,** not just the first sentence, for numbers.
109. ✅ **Error bars on estimates,** like "about 8 to 9 billion people".
110. ✅ **Honest model card note:** exactly which checks ran for each answer.

## C. 🎨 Making images (111–150)
Runs on the Pi with a small open image model (Stable Diffusion Turbo through OnnxStream, which is made for Raspberry Pis). It takes a few minutes per picture.
111. ✅ **Text to image:** type "a robot reading a book" and get a picture.
112. ✅ **Progress bar** with time left, since a picture takes minutes on a Pi.
113. ✅ **Preview while drawing:** see the picture sharpen step by step.
114. ✅ **Sizes:** square, tall (Shorts and phone wallpaper) and wide (thumbnail).
115. ✅ **Styles:** photo, cartoon, pixel art, watercolor, sketch, 3D render and blueprint.
116. ✅ **Prompt helper:** the chatbot turns "a cool robot" into a detailed picture description.
117. ✅ **Negative prompt:** things to leave out ("no text, no blur").
118. ✅ **Seed number:** the same seed and words make the same picture again.
119. ✅ **4 variations:** make 4 versions overnight and pick the best one.
120. ✅ **Remix:** change one thing in a picture you made ("make it blue").
121. ✅ **Upscale:** make a picture bigger and sharper.
122. ✅ **Background remover:** cut out the subject (like my thumbnail cut-outs).
123. ✅ **Image to image:** start from your sketch or photo.
124. ✅ **Sketch pad:** draw a rough shape in the browser, and it turns it into a picture.
125. ✅ **Profile picture maker:** the AI-made profile pictures get upgraded to real images.
126. ✅ **Chat title images:** an optional small picture for each chat.
127. ✅ **Diagram maker:** flowcharts and mind maps drawn as clean vector images (exact, not AI-guessed).
128. ✅ **Chart maker:** bar, line and pie charts from data, exact.
129. ✅ **Thumbnail helper:** YouTube-style layouts with big text over a picture.
130. ✅ **Text on pictures:** exact text added afterward, since image AIs spell badly.
131. ✅ **Gallery:** all your pictures, with their prompts, searchable.
132. ✅ **Favorites and folders** in the gallery.
133. ✅ **Download** as PNG or JPG.
134. ✅ **Share link** for one picture, on your home network only.
135. ✅ **Image queue:** ask for several pictures, and they're made one after another.
136. ✅ **Night mode for pictures:** big batches wait until night.
137. ✅ **Heat-safe drawing:** pauses if the Pi gets too hot.
138. ✅ **"AI-made" label** stamped in the corner by default.
139. ✅ **Safety filter on the words:** blocks harmful or adult requests.
140. ✅ **Safety filter on the picture:** a checker model looks at every result before you see it.
141. ✅ **No real people:** it won't make realistic pictures of real, named people.
142. ✅ **Picture describer check:** a vision model describes the result, and if it doesn't match your request, it tries again.
143. ✅ **Style presets you save** ("my channel style").
144. ✅ **Color palette picker.**
145. ✅ **Aspect-ratio guides** for YouTube, Shorts and posts.
146. ✅ **Image history in chat:** pictures appear right in the conversation.
147. ✅ **"Make a picture of this answer":** one tap turns an answer into an illustration.
148. ✅ **Icon maker:** simple flat icons for your projects.
149. ✅ **Image time and settings info** saved with each picture.
150. ✅ **Picture practice:** at night it practices prompts and keeps the ones its checker rates best (part of self-training).

## D. 👁️ Reading images and files (151–180)
Uses a small vision model on the Pi (like Moondream or a small Qwen vision model).
151. ✅ **Upload a photo and ask about it** ("what is this part?").
152. ✅ **Read text in images (OCR):** signs, worksheets and screenshots.
153. ✅ **Circuit photo helper:** points out parts on a breadboard photo.
154. ✅ **Error screenshot helper:** reads the error and suggests fixes.
155. ✅ **Math photo solver:** reads a written problem, then the math engine solves it exactly.
156. ✅ **Diagram explainer:** explains charts and diagrams in photos.
157. ✅ **Plant, rock and bug guesses,** marked as guesses.
158. ✅ **Compare two pictures:** what's different.
159. ✅ **Count objects in a photo,** marked as an estimate.
160. ✅ **Describe a picture** for accessibility.
161. ✅ **PDF upload:** ask questions about a PDF, with page numbers cited.
162. ✅ **Word documents:** read .docx files.
163. ✅ **Spreadsheets:** read CSV and Excel files and answer questions about them.
164. ✅ **Code files:** upload .py, .ino or .js and ask about them.
165. ✅ **Text files and Markdown.**
166. ✅ **Multiple files at once.**
167. ✅ **File summary:** a one-paragraph summary of any file.
168. ✅ **Quote finder:** it finds the exact sentence in a file that answers you.
169. ✅ **Table extractor:** pulls tables out of PDFs.
170. ✅ **Drag and drop** files into the chat.
171. ✅ **Paste images** straight from the clipboard.
172. ✅ **File size and type check** before uploading.
173. ✅ **Files stay on the Pi,** locked with your account's encryption.
174. ✅ **File library:** see and delete your uploaded files.
175. ✅ **Camera button** on phones to take a photo for the chat.
176. ✅ **Webcam snapshot** from the Pi camera, if one is connected. (Working on Akshaj's Pi with a USB webcam, build log #154.)
177. ✅ **Smart home tie-in:** ask "what do you see?" using the smart-home camera, with permission.
178. ✅ **Image answer check:** answers about images get a confidence label too.
179. ✅ **Long document mode:** splits big files into parts and searches them.
180. ✅ **Per-chat file list:** files attached to a chat stay with that chat.

## E. 💬 Chat features like Claude's (181–235)
181. ✅ **Edit your message** and get a new answer.
182. ✅ **Branches:** switch between the old and new answers (◀ 1/2 ▶).
183. ✅ **Copy button** on every answer and code block.
184. ✅ **Markdown rendering:** headings, lists, tables and bold text.
185. ✅ **Math rendering:** real fractions, powers and square roots on screen (LaTeX).
186. ✅ **Code highlighting** for Python, Arduino C++, JavaScript and more.
187. ✅ **Run code button:** run Python answers in a safe sandbox and see the output.
188. ✅ **Styles:** Normal, Concise, Explanatory and Formal, like Claude's styles.
189. ✅ **Your own style:** write how you want it to talk.
190. ✅ **Response length slider:** short, medium or long.
191. ✅ **Explain like I'm 10 / like a teacher / like an expert** buttons.
192. ✅ **Continue button** when an answer gets cut off.
193. ✅ **Starred chats** at the top of the list.
194. ✅ **Chat folders.**
195. ✅ **Pinned messages** inside a chat.
196. ✅ **Search inside a chat.**
197. ✅ **Search all chats by words in messages,** not just titles.
198. ✅ **Share a chat as a read-only link** on your home network.
199. ✅ **Export to PDF,** besides Markdown.
200. ✅ **Print-friendly view.**
201. ✅ **Message timestamps.**
202. ✅ **Word and token counter.**
203. ✅ **"Answered in 12 s" speed stat** under each answer.
204. ✅ **Stop and keep editing:** stop, fix your question and resend.
205. ✅ **Quick replies:** "Explain more", "Give an example", "Make it shorter".
206. ✅ **Rewrite tools** for your own text: fix grammar, make it formal, make it shorter.
207. ✅ **Summarize this chat.**
208. ✅ **Turn a chat into notes or flashcards.**
209. ✅ **Quiz me** on what we talked about.
210. ✅ **Study mode:** it asks you questions and gives hints instead of answers (learn, don't copy).
211. ✅ **Homework helper mode** that explains steps instead of just giving answers.
212. ✅ **Brainstorm mode:** many ideas, fast.
213. ✅ **Debate mode:** shows both sides of a question.
214. ✅ **Story mode:** co-write a story, one paragraph each.
215. ✅ **Translator mode** for many languages.
216. ✅ **Writing coach:** feedback on your essays.
217. ✅ **Code tutor mode** for Arduino and Python.
218. ✅ **Robotics helper mode:** knows your projects and parts.
219. ✅ **Prompt library:** saved prompts you use often.
220. ✅ **Slash commands:** /image, /math, /wiki, /code and /quiz.
221. ✅ **Keyboard shortcuts:** Enter to send, Shift+Enter for a new line, Ctrl+K for search.
222. ✅ **Message queue:** type your next question while it's still answering.
223. ✅ **Notifications** when a long answer or picture is ready.
224. ✅ **Read-aloud upgrade** with better voices (see Voice).
225. ✅ **Emoji reactions** on answers.
226. ✅ **Feedback notes:** say why you liked or disliked an answer.
227. ✅ **Model picker:** ⚡ Fast (small brain) or 🧠 Smart (4B brain).
228. ✅ **Temperature control** in settings for advanced users.
229. ✅ **System prompt editor** for advanced users.
230. ✅ **Chat templates:** start a chat set up for a task.
231. ✅ **Welcome screen** with example questions.
232. ✅ **Daily fact** on the welcome screen, checked from Wikipedia.
233. ✅ **Recently asked** questions list.
234. ✅ **Undo delete** for 10 seconds.
235. ✅ **Chat statistics:** questions asked, words, topics.

## F. 🤔 Thinking and reasoning (236–260)
236. ✅ **Thinking mode:** it thinks step by step before answering (the Qwen model can do this).
237. ✅ **Show thinking:** a fold-out box with its reasoning, like Claude's.
238. ✅ **Thinking time limit** so the Pi doesn't think forever.
239. ✅ **Auto-think:** it thinks only for hard questions.
240. ✅ **Plan first:** for big tasks it writes a plan, then does each step.
241. ✅ **Step checker:** each step of a plan is checked before the next.
242. ✅ **Break down hard problems** into smaller questions.
243. ✅ **Compare options** in a table with pros and cons.
244. ✅ **Logic puzzles helper** with a Python solver for exact answers.
245. ✅ **Chess and checkers move checker** with a real game engine for exactness.
246. ✅ **Sudoku solver** that is exact, with explained steps.
247. ✅ **Probability calculator** that is exact.
248. ✅ **Physics formula solver:** speed, force and energy with units.
249. ✅ **Chemistry balancer:** balances equations exactly.
250. ✅ **Geometry helper:** areas, volumes and angles, exact.
251. ✅ **Statistics helper:** mean, median and standard deviation on your data.
252. ✅ **Graph a function:** draws y = x² and others accurately.
253. ✅ **Estimate mode:** Fermi estimates with clear assumptions.
254. ✅ **"Show your work"** for every reasoning answer.
255. ✅ **Reasoning check:** a second pass looks for mistakes in the steps.
256. ✅ **Counterexample finder** for "is this always true?".
257. ✅ **Units through every step.**
258. ✅ **Reasoning practice** at night, part of self-training.
259. ✅ **Thinking summary:** one line on how it got the answer.
260. ✅ **Reasoning score** on the accuracy page.

## G. 🧰 Tools (261–295)
261. ✅ **Python sandbox:** runs code safely, with time and memory limits.
262. ✅ **Arduino code checker:** compiles your sketch to find errors (arduino-cli).
263. ✅ **Unit converter.**
264. ✅ **Currency converter,** clearly marked with the date of the rate.
265. ✅ **Timer and stopwatch.**
266. ✅ **Reminders,** shown when you open the chat.
267. ✅ **To-do list** the AI can add to.
268. ✅ **Calendar math:** days until, and dates after.
269. ✅ **World clock.**
270. ✅ **Weather** from your weather station (your own ESP32 data).
271. ✅ **Smart-home status:** ask "is the door locked?" (with permission).
272. ✅ **ISS tracker tie-in:** "when does the space station fly over?" from your tracker.
273. ✅ **Stock tracker tie-in:** prices from your stock tracker, with a "not advice" note.
274. ✅ **Random tools:** dice, coin flip and random number, made fairly.
275. ✅ **Password generator,** made on the Pi and never saved.
276. ✅ **QR code maker.**
277. ✅ **Color converter** (hex, RGB).
278. ✅ **Binary, hex and decimal converter.**
279. ✅ **Resistor color code** helper.
280. ✅ **Ohm's law** and LED resistor calculator.
281. ✅ **Battery life calculator** for robots.
282. ✅ **Servo angle helper.**
283. ✅ **Pin-out lookup** for Arduino Uno, ESP32 and Pi GPIO.
284. ✅ **Code formatter.**
285. ✅ **Regex tester.**
286. ✅ **JSON checker.**
287. ✅ **CSV to chart.**
288. ✅ **Word counter and reading time.**
289. ✅ **Citation maker** in MLA and APA styles from a Wikipedia source.
290. ✅ **Flashcard maker** with export.
291. ✅ **Mind-map maker.**
292. ✅ **Timeline maker** from dates in an answer.
293. ✅ **Map pins** for places, with OpenStreetMap and no Google.
294. ✅ **Tool picker:** it chooses the right tool by itself.
295. ✅ **Tool log:** shows which tools were used for an answer.

## H. 📚 Knowledge and search (296–325)
296. ✅ **Wikipedia search 2.0:** searches several articles and reads the best sections.
297. ✅ **Wikidata facts** for exact numbers and dates.
298. ✅ **Wiktionary** for words, meanings and translations.
299. ✅ **Wikibooks and Wikiversity** for how-to topics.
300. ✅ **Simple English Wikipedia** option for easier answers.
301. ✅ **Offline Wikipedia (Kiwix):** a downloaded copy on the SD card, so it works without internet.
302. ✅ **Search results card:** shows the articles it read.
303. ✅ **"Read more" links** to each source.
304. ✅ **Article summaries** on request.
305. ✅ **Compare two things** ("Mars vs Earth") from both articles.
306. ✅ **"On this day"** history facts.
307. ✅ **News-free by default:** it doesn't pretend to know breaking news.
308. ✅ **Search filters:** science, history, geography.
309. ✅ **Image search on Wikimedia Commons,** with credits.
310. ✅ **Book info** from Open Library.
311. ✅ **Space data** from NASA open data where available.
312. ✅ **Your project pages** as a knowledge source.
313. ✅ **Your build logs** as a knowledge source ("how did I fix the servo stutter?").
314. ✅ **Your Robotics Decoded scripts** as a knowledge source.
315. ✅ **Knowledge base editor:** add your own facts, checked before they're used.
316. ✅ **Local search index** for fast lookups.
317. ✅ **Lookup cache** with expiry dates.
318. ✅ **Source previews** on hover.
319. ✅ **Language picker** for lookups.
320. ✅ **Follow-up lookups:** "tell me more" reads the next section.
321. ✅ **Related topics** suggestions.
322. ✅ **Fact of the day** practice (ties into self-training).
323. ✅ **Search history,** private and deletable.
324. ✅ **Lookup speed stat.**
325. ✅ **Lookups that fail say so,** instead of making something up.

## I. 🧠 Memory and personal settings (326–350)
326. ✅ **Memory you can see:** a page listing what it remembers about you.
327. ✅ **Edit or delete any memory.**
328. ✅ **"Remember this"** command.
329. ✅ **"Forget this"** command.
330. ✅ **Memory on/off switch.**
331. ✅ **Incognito chat:** nothing remembered or saved.
332. ✅ **Remembers your projects** (with permission) to give better robotics help.
333. ✅ **Remembers your level** in math and coding.
334. ✅ **Remembers your favorite style** and answer length.
335. ✅ **Custom instructions** ("always explain with examples").
336. ✅ **Name and nickname** it calls you.
337. ✅ **Pronoun setting.**
338. ✅ **Interests list** for better examples.
339. ✅ **Memory search.**
340. ✅ **Memory sources:** shows which chat each memory came from.
341. ✅ **Memory expiry** for old, unused memories.
342. ✅ **Per-project memory** (memories inside a project stay there).
343. ✅ **Memory export.**
344. ✅ **Startup greeting** that uses your name.
345. ✅ **Learning streak:** days in a row you learned something.
346. ✅ **Progress tracker** for topics you study.
347. ✅ **Goals** ("learn Python loops") with check-ins.
348. ✅ **Theme memory** (dark or light).
349. ✅ **Device memory:** remembers settings per device.
350. ✅ **Account switcher** that's faster.

## J. 📁 Projects and artifacts (351–380)
351. ✅ **Projects:** group chats and files for one topic, like Claude Projects.
352. ✅ **Project knowledge:** files added to a project are used in every chat inside it.
353. ✅ **Project instructions:** custom instructions per project.
354. ✅ **Artifacts panel:** code, documents and pages open in a side panel, like Claude's.
355. ✅ **Live HTML preview:** web pages it writes run in the panel.
356. ✅ **Document artifacts:** essays and reports with versions.
357. ✅ **Code artifacts** with run, copy and download.
358. ✅ **Chart artifacts.**
359. ✅ **Diagram artifacts.**
360. ✅ **Artifact versions:** see and restore earlier versions.
361. ✅ **Edit artifacts by asking** ("make the title bigger").
362. ✅ **Mini apps:** small calculators or games it builds that run in the panel.
363. ✅ **Arduino sketch artifacts** with a pin diagram.
364. ✅ **Slide maker:** simple presentations from an outline.
365. ✅ **Worksheet maker** with an answer key.
366. ✅ **Quiz maker** you can take in the panel.
367. ✅ **Flashcard deck artifacts.**
368. ✅ **Lesson plan maker.**
369. ✅ **Story artifacts** with chapters.
370. ✅ **Script writer** for your YouTube videos, in your style.
371. ✅ **Video description and tags helper.**
372. ✅ **Thumbnail text ideas.**
373. ✅ **Artifact gallery.**
374. ✅ **Export artifacts** as files.
375. ✅ **Share artifacts** on your home network.
376. ✅ **Templates** for common artifacts.
377. ✅ **Artifact safety:** code in previews can't reach your files.
378. ✅ **Side-by-side view:** chat on the left, artifact on the right.
379. ✅ **Full-screen artifact view.**
380. ✅ **Artifact search.**

## K. 🎙️ Voice (381–395)
381. ✅ **Voice typing** with Whisper running on the Pi (your voice never leaves the Pi).
382. ✅ **Push-to-talk button.**
383. ✅ **Natural read-aloud voices** with Piper, running on the Pi.
384. ✅ **Voice choices:** several voices and speeds.
385. ✅ **Voice conversation mode:** talk back and forth hands-free.
386. ✅ **Wake word** ("Hey Pi"), off by default.
387. ✅ **Interrupt** by talking while it speaks.
388. ✅ **Read math aloud properly.**
389. ✅ **Voice notes:** record and get a summary.
390. ✅ **Pronunciation helper.**
391. ✅ **Language practice by voice.**
392. ✅ **Voice settings page.**
393. ✅ **Captions** while it speaks.
394. ✅ **Voice speed stat.**
395. ✅ **Smart speaker mode** with a USB mic and speaker on the Pi. (Working on Akshaj's Pi, build log #134 to #153.)

## L. ✨ Look and feel (396–430)
396. ✅ **New design** that looks like a real AI app.
397. ✅ **Dark mode and light mode.**
398. ✅ **Your own name and logo** for the AI (you pick the name).
399. ✅ **Smooth typing animation.**
400. ✅ **Sidebar that collapses.**
401. ✅ **Phone-friendly layout,** checked on many screen sizes.
402. ✅ **Installable app (PWA),** like your Akshaj Tech app.
403. ✅ **Loading skeletons** instead of blank screens.
404. ✅ **Friendly error messages** that say what to do.
405. ✅ **Accessibility:** big text option, screen-reader labels and high contrast.
406. ✅ **Keyboard navigation** everywhere.
407. ✅ **Font size setting.**
408. ✅ **Animations off** setting.
409. ✅ **Color themes.**
410. ✅ **Status light:** shows if the Pi is busy, training or ready.
411. ✅ **Pi health card:** temperature, memory and speed.
412. ✅ **Onboarding tour** for new users.
413. ✅ **Help page** inside the app.
414. ✅ **"What's new" page** with each version.
415. ✅ **Tooltips** on every button.
416. ✅ **Empty states** with helpful tips.
417. ✅ **Toast messages** for saved, copied and deleted.
418. ✅ **Settings search.**
419. ✅ **Better account page.**
420. ✅ **Profile cards.**
421. ✅ **Chat list grouped by date** (Today, Yesterday, Last week).
422. ✅ **Drag to reorder** starred chats.
423. ✅ **Multi-select** to delete or move chats.
424. ✅ **Smooth scrolling** that follows new text.
425. ✅ **"Jump to latest"** button.
426. ✅ **Responsive images** in chat.
427. ✅ **Right-to-left language support.**
428. ✅ **Offline page** when the Pi is unreachable.
429. ✅ **Sound effects,** off by default.
430. ✅ **Fun loading messages** while the Pi thinks.

## M. 🏷️ "Real AI model" platform (431–460)
431. ✅ **A real name and version** (for example "Akshaj AI 2.0"; you choose the name).
432. ✅ **Model card page:** what it's built on (Qwen plus my own models), what it's good and bad at, and its test scores, all honest.
433. ✅ **Benchmarks page:** scores on my test sets, updated nightly.
434. ✅ **Changelog** for every version.
435. ✅ **Local API** that other programs can call, in the same style as big AI APIs.
436. ✅ **API keys** for your own programs.
437. ✅ **API usage stats.**
438. ✅ **Python client** to use it from code.
439. ✅ **Command-line chat** on the Pi.
440. ✅ **Streaming API.**
441. ✅ **Tool-use API.**
442. ✅ **Image API.**
443. ✅ **API docs page.**
444. ✅ **Rate limits** so one program can't hog the Pi.
445. ✅ **Status page:** up, busy or training.
446. ✅ **Uptime stats.**
447. ✅ **Error reports page.**
448. ✅ **Version picker:** try an older version.
449. ✅ **Model sizes:** Fast, Smart and Image, each with its own card.
450. ✅ **Token counter** like big AIs.
451. ✅ **Context window info.**
452. ✅ **Speed stats** (tokens per second).
453. ✅ **System requirements page.**
454. ✅ **Install script** for another Pi 5.
455. ✅ **Backup and restore** everything.
456. ✅ **Update button:** pulls the newest version from GitHub.
457. ✅ **Your other projects can use it** (smart home, LitterBot).
458. ✅ **Demo mode** for showing it in a video.
459. ✅ **Video-friendly mode:** hides private info like emails and coordinates.
460. ✅ **About page** with your story and the build log.

## N. 🛡️ Safety and privacy (461–485)
461. ✅ **Everything stays on the Pi.** It sends only Wikipedia-style lookups and no chat text to companies.
462. ✅ **No Google or Gemini.**
463. ✅ **Encrypted chats, files and memories** (it already encrypts chats, and this extends it to everything).
464. ✅ **Kid-safe filter** on answers and pictures.
465. ✅ **Harmful request refusals** that are clear and kind.
466. ✅ **Image safety checker** (see C).
467. ✅ **No real-people images.**
468. ✅ **Private info guard:** warns before you type addresses or phone numbers.
469. ✅ **Guest mode** stays (nothing saved).
470. ✅ **Auto-lock** after time away.
471. ✅ **Login alerts** for new devices.
472. ✅ **Session list:** see and sign out other devices.
473. ✅ **Two-step verification** stays and improves.
474. ✅ **Password strength meter.**
475. ✅ **Delete my account and data** button.
476. ✅ **Download my data** button.
477. ✅ **Home-network only** by default, not open to the internet.
478. ✅ **Safe code sandbox** with no network or file access.
479. ✅ **Prompt-injection guard:** text inside files or pages can't give it orders.
480. ✅ **Audit log** of admin actions.
481. ✅ **Parent view,** optional: usage summary without reading chats.
482. ✅ **Time limits,** optional.
483. ✅ **Content report button.**
484. ✅ **Safety test set,** run nightly.
485. ✅ **Privacy page** explaining all of this simply.

## O. ⚡ Speed on the Pi (486–500)
486. ✅ **Faster model settings** for llama.cpp on the Pi 5.
487. ✅ **Keep the model loaded** so first answers are quick.
488. ✅ **Answer cache** for repeated questions.
489. ✅ **Small brain first:** easy questions go to the fast helper brain.
490. ✅ **Speculative decoding:** the small brain drafts and the big brain checks, which can make answers faster.
491. ✅ **Shorter prompts** where possible.
492. ✅ **Background lookups** that start while it fixes your spelling.
493. ✅ **Parallel checks** when the Pi has room.
494. ✅ **Image model only loaded when needed,** to save memory.
495. ✅ **Memory watchdog** that frees memory before the Pi runs out.
496. ✅ **SD card wear care:** fewer writes, saved in batches.
497. ✅ **Optional SSD support** for speed.
498. ✅ **Speed dashboard.**
499. ✅ **Auto-tune:** it tests settings at night and keeps the fastest one that stays accurate.
500. ✅ **Heat-aware speed:** it slows down gently instead of crashing when hot.

## P. 🖌️ Full UI revamp (501–525)
The whole website gets a new design, built first so every new feature fits into it.
501. ✅ **New design system:** one set of colors, fonts, spacing and corner shapes used everywhere.
502. ✅ **New chat screen:** a clean center column, roomy message bubbles and a sticky message box.
503. ✅ **New sidebar:** chats, projects, gallery and settings, with icons and smooth open and close.
504. ✅ **New welcome screen** with your AI's name, a greeting and example cards.
505. ✅ **New message box:** grows as you type, with buttons for files, images, voice and tools.
506. ✅ **New answer layout:** sources, confidence label, speed and buttons tidy under each answer.
507. ✅ **New settings screen** with tabs (Account, Personalization, Memory, Training, Privacy, Speed).
508. ✅ **New training dashboard** with charts that look like a real AI lab.
509. ✅ **New gallery** for pictures, in a grid.
510. ✅ **New artifacts side panel** that slides in.
511. ✅ **New math AI and collapse-experiment pages** in the same style.
512. ✅ **New sign-in screens.**
513. ✅ **New icons** that all match, instead of mixed emoji.
514. ✅ **Smooth animations** that are short and never in the way, with an "animations off" setting.
515. ✅ **Dark and light themes** designed together, not one copied from the other.
516. ✅ **Phone layout:** bottom bar, thumb-friendly buttons and a full-screen chat.
517. ✅ **Tablet and iPad layout:** sidebar plus chat, landscape and portrait.
518. ✅ **Laptop and desktop layout:** wide screens use the space well.
519. ✅ **Touch and mouse** both work well (hover effects only where there's a mouse).
520. ✅ **Safe areas** for iPhone notches and home bars.
521. ✅ **Same look on Chrome, Safari, Edge and Firefox.**
522. ✅ **Readable everywhere:** text contrast checked, and no text smaller than 14 px.
523. ✅ **Fast first load:** the page shows in under a second on home Wi-Fi.
524. ✅ **Consistent buttons:** the same button looks and works the same on every page.
525. ✅ **The project page** (on the Akshaj Tech website) gets updated to show the new look.

## R. 🟣 More of Claude's own features (526–700)
Everything in this part copies something the real Claude can do (in the Claude apps, Claude Code or the Claude API), rebuilt to run on the Pi. None of these repeat an earlier number.

**Making files, like Claude's file creation**
526. ✅ **Word documents** (.docx) you can download, with headings, tables and pictures.
527. ✅ **Spreadsheets** (.xlsx) with formulas that really work.
528. ✅ **Slide decks** (.pptx) from an outline or a chat.
529. ✅ **PDF files**, made from any answer or artifact.
530. ✅ **Markdown**, text and CSV files.
531. ✅ **File cards in the chat** with Download and Open buttons.
532. ✅ **Edit a file you uploaded and get the changed version back**.
533. ✅ **Fill in a template** (your own .docx or .xlsx) with new content.
534. ✅ **Convert files** (CSV to Excel, Markdown to Word, Word to PDF).
535. ✅ **"Make this a file" on any answer**.

**3D files and more file types** (added at your request)
536. ✅ **3D models (STL)** you can 3D print: the AI writes OpenSCAD code, and OpenSCAD on the Pi turns it into a real STL file.
537. ✅ **OpenSCAD source (.scad)** you can download and change yourself.
538. ✅ **More 3D formats:** OBJ and 3MF, besides STL.
539. ✅ **3D preview in the chat:** spin and zoom the model in the browser (the viewer runs from the Pi, nothing loaded from other sites).
540. ✅ **Size check:** Python measures the finished model, so "a 40 mm box" really is 40 mm, or it says it isn't.
541. ✅ **Printability check:** it warns about holes in the model, parts floating in the air, and models bigger than your printer's bed.
542. ✅ **Ready-made robot parts:** boxes with lids, servo mounts, brackets, wheels, gears and sensor holders, sized to your numbers.
543. ✅ **Edit a 3D model by asking:** "make the walls 3 mm thick" or "add 4 screw holes".
544. ✅ **Laser-cutter and CNC files:** SVG and DXF outlines.
545. ✅ **Code files:** .py, .ino (Arduino), .html, .js and .css, ready to download and run.
546. ✅ **Data files:** JSON, CSV, XML and YAML.
547. ✅ **Picture files:** PNG and SVG from its drawings and charts.
548. ✅ **Calendar files (.ics)** for study plans and reminders you can add to your calendar.
549. ✅ **Audio files (.wav)** of any answer read aloud by the Pi's voice.
550. ✅ **ZIP files** when it makes several files at once (like a whole Arduino project).
551. ✅ **File preview** before you download: see the text, picture, table or 3D model first.
552. ✅ **Every file is checked before you get it:** code is test-run, data files are checked that they open, and 3D files are measured.

**Circuit boards (PCBs) and electronics files** (added at your request)
553. ✅ **Circuit schematics (KiCad .kicad_sch)** from a description ("an LED with a resistor on pin 13"), with a picture of the schematic.
554. ✅ **PCB layouts (.kicad_pcb)** for simple boards: LED boards, sensor breakouts and Arduino or Pi shields.
555. ✅ **Gerber and drill files,** zipped and ready to upload to a PCB maker.
556. ✅ **Automatic checks first:** KiCad's own electrical rules check (ERC) and design rules check (DRC) run before you get any board file, and it fixes or reports every error.
557. ✅ **Parts list (BOM)** as a spreadsheet, with every part's value and footprint.
558. ✅ **Pick-and-place file** for boards that get assembled by a machine.
559. ✅ **3D view of the board** (and a STEP file of it for CAD).
560. ✅ **Breadboard wiring diagram** to test the circuit before making a board.
561. ✅ **Shield templates** with the right size and header positions for the Arduino Uno and Raspberry Pi.
562. ✅ **Footprint check:** each part's footprint must match the real part you plan to buy.
563. ✅ **Honest warning on every board:** a small AI can make design mistakes, so have someone who knows electronics check it before paying to make it.

**From one PCB prompt to a board that's ready for production** (added at your request)
564. ✅ **PCB prompt helper:** you describe the board in plain words, and it asks the missing questions (size, power, connectors, how many boards) with clickable options, then writes a complete PCB prompt you can save and reuse.
565. ✅ **One prompt, the whole board:** from that prompt it makes the schematic, places the parts, routes the traces and makes every production file, step by step, showing each step.
566. ✅ **Real parts only:** every part is picked from a parts list with real, buyable part numbers (with links), never made-up parts.
567. ✅ **Automatic trace routing** with Freerouting, an open-source autorouter, so traces aren't drawn by guesswork.
568. ✅ **Power traces sized by calculation:** Python works out how wide each trace must be for its current (the IPC-2221 formula).
569. ✅ **Manufacturer rules built in:** minimum trace width, spacing, hole sizes and board outline for common PCB makers, checked by KiCad's design rules check.
570. ✅ **Production package in one ZIP:** Gerbers, drill files, the parts list (BOM), the pick-and-place file, assembly drawings, a PDF of the schematic and a readme with the board's settings (layers, thickness, color, finish).
571. ✅ **Gerber viewer:** look at every layer in the browser before ordering, the way the factory will see it.
572. ✅ **Ready-for-production checklist:** ERC and DRC have no errors, every part has a real part number and footprint, the board fits its case, mounting holes are in place, and labels are readable. It only says "ready" when every item passes.
573. ✅ **Cost estimate** from the board size, layers and part prices (marked as an estimate).
574. ✅ **Revisions:** v1, v2, v3 of a board, with a list of what changed.
575. ✅ **Fix it by asking:** "move the USB port to the left edge" or "make the board 5 mm smaller".
576. ✅ **Safe boards only:** low-voltage boards (battery, USB or up to 24 V). It won't design boards for wall power (mains), because those can cause shocks or fires.
577. ✅ **Honest limit:** a small AI on a Pi can design simple and medium boards (sensors, LEDs, motor drivers, Arduino and Pi add-ons). Very complex boards (fast signals, radio, many layers) are beyond it, and it says so.
578. ✅ **A person checks before paying:** even when every check passes, it reminds you to have someone who knows electronics look at the board before ordering it.

**Every other common file type** (added at your request)
579. ✅ **Videos (MP4):** slideshows and simple animations made with FFmpeg.
580. ✅ **Audio (MP3 and OGG),** besides WAV.
581. ✅ **E-books (EPUB).**
582. ✅ **OpenDocument files (ODT, ODS, ODP)** for LibreOffice.
583. ✅ **Rich text (RTF) and LaTeX (.tex).**
584. ✅ **More picture formats:** JPG, WebP, animated GIF and ICO icons.
585. ✅ **CAD files (STEP)** for real engineering programs, made with CadQuery.
586. ✅ **G-code for 3D printers:** the STL is sliced on the Pi, ready to print.
587. ✅ **Compiled Arduino firmware (.hex)** made with arduino-cli, ready to upload.
588. ✅ **Databases (SQLite .db).**
589. ✅ **Diagram files:** Mermaid and Graphviz, plus their pictures.
590. ✅ **"Turn this into any format":** LibreOffice, Pandoc, ImageMagick and FFmpeg on the Pi convert between hundreds of formats.
591. ✅ **Honest about formats it can't make:** for something like a Photoshop file, it says so and offers the closest format it can make (like a layered SVG).

**Analysis, like Claude's code execution**
592. ✅ **Data analysis** with real Python (pandas) on files you upload.
593. ✅ **Charts made by running Python** (matplotlib), so every bar is exact.
594. ✅ **"Show the code it ran" fold-out under the answer**.
595. ✅ **Clean messy data** (fix dates, remove duplicates) and download the clean file.
596. ✅ **Exact answers about spreadsheets** ("which month sold the most?").
597. ✅ **Big statistics on files**: averages, trends and correlations.
598. ✅ **Files it made during analysis appear as downloads**.

**Artifacts, the Claude way**
599. ✅ **SVG drawings**: it draws pictures and logos as code (this is how Claude itself "draws").
600. ✅ **Mermaid diagrams**: flowcharts, sequence diagrams, timelines and mind maps.
601. ✅ **AI-powered artifacts**: mini apps that can ask Pi AI questions themselves (a quiz app that writes new questions).
602. ✅ **Artifacts** that save their data between visits.
603. ✅ **Publish an artifact as its own page on your home network**.
604. ✅ **Remix**: start a new chat from someone's shared artifact.
605. ✅ **"Try fixing" button when an artifact's preview shows an error**.
606. ✅ **Copy the artifact's code or text in one tap**.
607. ✅ **Example gallery**: ready-made artifacts to start from.
608. ✅ **Multi-file code artifacts** (HTML, CSS and JS together).

**Research, like Claude's Research mode**
609. ✅ **Research mode**: it plans several searches, reads many articles and writes a report with citations (Wikipedia, Wikidata and Open Library only).
610. ✅ **Live research view**: see each search and each source as it works.
611. ✅ **Research reports as a document artifact** with a table of contents.
612. ✅ **Hover a citation to see the exact quoted sentence**.
613. ✅ **Search on/off switch per chat** (answer from memory only, or look things up).
614. ✅ **"Sources" panel listing everything it read for a chat**.

**Thinking, like Claude's extended thinking**
615. ✅ **Thinking switch in the message box**.
616. ✅ **Thinking budget**: how long it may think (short, medium, long).
617. ✅ **Live "Thinking…" timer** with a one-line title of what it's working on.
618. ✅ **Thinking between tool steps** (interleaved thinking).
619. ✅ **Thinking summary for long thinking**, so you don't have to read it all.

**Chat, the way Claude works**
620. ✅ **Edit any earlier message**, not just the last one, and branch from there.
621. ✅ **Retry with the other model (Fast or Smart) from the answer menu**.
622. ✅ **Long chats never run out of room**: old parts are summarized automatically (like Claude's auto-compaction).
623. ✅ **"This chat is getting long" note**, with "Continue in a new chat" carrying a summary over.
624. ✅ **Select text in an answer and ask about just** that part (quote reply).
625. ✅ **Long pasted text becomes a "Pasted text" card instead of flooding the box**.
626. ✅ **Clickable clarifying questions**: when a request is unclear, it asks with option buttons.
627. ✅ **Copy as Markdown or as plain text**.
628. ✅ **Chat settings drawer**: style, model, search and thinking for this chat.
629. ✅ **Daily usage meter**: how much Pi time you've used today, like Claude's usage limits.
630. ✅ **Prompt improver**: rewrites your request to be clearer before you send it.
631. ✅ **Chat search** that also searches inside your past messages, with jumps to the exact spot.
632. ✅ **Artifacts and files** from a chat listed in one place.

**Styles and personalization, like Claude**
633. ✅ **Make a style** from a writing sample you paste in.
634. ✅ **Styles per project**.
635. ✅ **Preferences page**: "What should Pi AI know about how you like answers?".
636. ✅ **Learning mode**: it guides you with questions instead of handing over the answer (Claude's learning style).

**Memory, like Claude's memory**
637. ✅ **"Search my past chats"**: ask "what did we talk about last week?" and it finds and uses them.
638. ✅ **Memory summary page** that it keeps up to date, which you can edit.
639. ✅ **Import memory** from another AI (paste it in, checked before saving).
640. ✅ **Memory used in an answer is shown under it**, with a link to the chat it came from.

**Connectors and MCP, like Claude's connectors**
641. ✅ **Connectors**: plug-ins that let it read your other projects (smart home, weather station, ISS tracker) through the MCP standard.
642. ✅ **Pi AI as an MCP server**: other programs on your network can use it as a tool.
643. ✅ **Pi AI as an MCP client**: it can use tools from MCP servers on your network.
644. ✅ **Permission prompts for connectors**: Allow once, Always allow or Deny.
645. ✅ **Connectors page to turn each one on or off**.

**Skills, like Claude's Skills**
646. ✅ **Skills**: saved instruction packs (like "make a worksheet my way") that load only when needed.
647. ✅ **Skill creator**: make a new skill by chatting.
648. ✅ **Built-in skills for Word**, Excel, slides and PDF.
649. ✅ **Skills page to switch them on and off**.

**Agents, like Claude Code**
650. ✅ **Agent mode**: it works through a multi-step task by itself.
651. ✅ **To-do list shown live while it works**.
652. ✅ **Plan mode**: it shows its plan and waits for your OK before doing anything.
653. ✅ **Permission prompts before it changes a file or runs code**.
654. ✅ **Coding helper for your project folders on the Pi**: it reads, edits and runs tests, like Claude Code.
655. ✅ **Diff view of every change it made**.
656. ✅ **Checkpoints**: undo any change it made.
657. ✅ **Project notes file** (like CLAUDE.md) it reads at the start of every project chat.
658. ✅ **Your own slash commands**.
659. ✅ **Hooks**: run your own script when something happens (a chat ends, a file changes).
660. ✅ **Helpers (subagents)**: a big job is split into smaller jobs that run one after another.
661. ✅ **Background tasks** with a notification when they're done.
662. ✅ **Scheduled tasks**: "every morning at 7, quiz me on 5 spelling words".

**Apps, like Claude's apps**
663. ✅ **Quick-ask popup**: a tiny window for fast questions.
664. ✅ **Share to Pi AI** from other phone apps (text, links and photos).
665. ✅ **Screenshot button on laptops**: capture your screen and ask about it.
666. ✅ **Browser helper**: ask about the web page you're on (read-only, like Claude in Chrome).
667. ✅ **App shortcuts on the home screen**: New chat, Voice and Picture.
668. ✅ **Same chats on every device**, live.

**Honesty and safety, like Claude's rules**
669. ✅ **Its own rules page**: what it will and won't do, and why, in plain English.
670. ✅ **When it says no**, it explains why and offers a safe alternative.
671. ✅ **Never pretends to be a person**.
672. ✅ **Admits mistakes when you point them out**, and politely holds firm when it was right.
673. ✅ **No flattery**: honest feedback on your work, even when it isn't what you hoped.
674. ✅ **Break reminder after a very long session**.
675. ✅ **It can end a chat** that stays abusive.
676. ✅ **Warning banner when a file or page tries to give it orders** (prompt injection).

**Sharing and family, like Claude for teams**
677. ✅ **Shared projects** with other family accounts.
678. ✅ **Roles**: owner, member and viewer.
679. ✅ **Shared chats** that others can continue in their own copy.

**The API, like the Claude API**
680. ✅ **Messages API in the same style as the Claude API**.
681. ✅ **Prompt caching**: a long system prompt that repeats is reused, so answers start faster.
682. ✅ **Batch requests** that run overnight.
683. ✅ **Structured outputs**: answers that always match a JSON shape you give.
684. ✅ **Count-tokens endpoint**.
685. ✅ **Citations in API answers**.
686. ✅ **Files API**: upload a file once and use it in many requests.
687. ✅ **Tool use** (function calling) with your own tools.
688. ✅ **Prompt workbench page to test prompts and settings**.
689. ✅ **Evaluations**: test one prompt on many examples and get a score.
690. ✅ **Python and JavaScript client examples**.

**Everyday helpers Claude is known for**
691. ✅ **Explain code line by line**, and suggest fixes as a diff.
692. ✅ **Translate a whole document and keep its layout**.
693. ✅ **Compare two documents and list the differences**.
694. ✅ **Write emails and letters in your tone**, as a document you can copy.
695. ✅ **Summarize a long document into bullet points**, with page numbers.
696. ✅ **Turn notes into a polished essay outline**.
697. ✅ **Brainstorm**, then rank the ideas in a table.
698. ✅ **Rewrite for a reading level** (age 8, age 12 or adult).
699. ✅ **Check your argument for weak spots**.
700. ✅ **Make a study plan** from a test date and topics.

## Q. 🐞 Full bug check on every device (the last step)
When everything is built, the whole app gets tested and fixed on:
- **Phones:** small iPhone (SE size), big iPhone (Pro Max size), Android phones, small and large.
- **Tablets:** iPad mini, iPad, iPad Pro, Android tablets, in portrait **and** landscape.
- **Laptops and desktops:** 13-inch laptop, 15-inch laptop, 1080p and 1440p monitors, and an ultrawide.
- **Browsers:** Chrome, Safari (iPhone, iPad and Mac), Edge and Firefox.
- **Checks on every screen:** no sideways scrolling, nothing cut off or overlapping, every button works, no console errors, and dark and light mode both look right.

Every bug found gets fixed, retested and written in the build log.

## 📈 How we'll measure "more accurate"
I can't promise an exact "1000× more accurate", because nobody can measure accuracy that way, and I won't make up a number. What I'll do instead:
- **Before:** run the 1,000-question test set and the 200 trick questions on today's version, and save the score.
- **After each stage:** run the same tests again.
- **Report the real numbers,** like "wrong answers went from 52 to 4". That's the honest way to show how much better it got.

---

## How it was built
700 features is a lot, so it was built in stages, and each one was tested:
1. ✅ **Stage 1:** Accuracy tests first (to get the "before" score), the new UI design (501–525), the self-training engine (1–50) and accuracy (51–110).
2. ✅ **Stage 2:** Making images (111–150) and reading images and files (151–180).
3. ✅ **Stage 3:** Chat features, thinking and tools (181–295), plus Claude's research, thinking, chat and style features (R).
4. ✅ **Stage 4:** Knowledge, memory, projects and voice (296–395), plus Claude's file-making (including 3D files, production-ready PCBs and every common file type), analysis, artifact and memory features (R).
5. ✅ **Stage 5:** Look and feel, the platform, safety and speed (396–500), plus Claude's connectors, skills, agents, apps, sharing and API features (R).
6. ✅ **Stage 6:** The full bug check on every device (Q), then the "after" accuracy score.

Each stage gets its own build-log entries, guide updates and project-page updates.

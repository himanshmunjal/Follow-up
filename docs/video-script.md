# Demo video script

Target length: **4 minutes 30 seconds**. The assignment asks for 3–5 minutes, end to end, including a real interview.

Read the **Say** lines aloud. Everything else is direction.

## Before you record

1. Deploy the latest code, set up the emailed codes and set `AGENT_NAME`. Do one full rehearsal on the live site.
2. Prepare an Excel file with the headings **Name** and **Email** and three rows. Use addresses you own. With Gmail, `you+asha@gmail.com` and `you+ben@gmail.com` both reach your inbox.
3. Sign in as the recruiter in one browser window. Use a separate browser profile for the candidate, so the two sign-ins stay apart.
4. Finish one rehearsal interview in advance. Use its report if the new one is still being scored.
5. Wear earphones, use a quiet room, zoom the browser to 125% and turn off notifications.
6. Never show `.env`, the Heroku settings page or a terminal with keys in it.

Job description to paste:

> Build and maintain backend services in Python. Design PostgreSQL tables, handle failures and retries safely, debug production problems and explain technical decisions clearly.

## 1. The problem · 0:00–0:20

**Show:** the sign-in page, then the workspace.

**Say:** "First-round technical interviews take up a lot of a hiring team's time. They're inconsistent, and it's hard to check later why someone was rejected. This is Follow-up, an AI voice interviewer. It asks every candidate the same approved questions, follows up when an answer is incomplete, and links every rating to the candidate's own words."

## 2. Setting up the interview · 0:20–1:00

**Show:** New interview → Many candidates. Enter Backend Engineer, 6 minutes and the job description. Click Generate. Cut the wait. Open the scoring criteria of one question, then approve.

**Say:** "I can interview one person using their resume, or a whole group using only the job description. I'll choose a group. Gnani's language model drafts the questions, the scoring criteria and the possible follow-ups. Nothing goes out until I approve it."

**Show:** enter 3, choose the Excel file, tick the time slot box, create the links and open the downloaded file.

**Say:** "I upload a list of students, and I get it back with a private link and a time slot for each one."

## 3. Checking who the candidate is · 1:00–1:20

**Show:** open one link in the candidate profile. Enter a wrong email and show the refusal. Enter the right one, then the code from the inbox.

**Say:** "A forwarded link isn't enough to get in. The candidate has to enter the email address that was invited, and then a code sent to that inbox."

## 4. The real interview · 1:20–2:55

Record this in one take, then trim the silences. Keep the interviewer's voice audible.

**Show:** the consent page.

**Say:** "Before anything starts, the candidate is told they're talking to an AI, what is stored and for how long. They can decline."

**Show:** consent, check the microphone and start. The first question asks about a project and one decision you made.

**Answer 1, incomplete on purpose:** "I built an AI voice interviewer. One decision I made was to save every answer in PostgreSQL as the interview goes on."

The interviewer should ask why you chose that. The exact words can vary.

**Answer 2, complete:** "Keeping the answers in memory was simpler, but a refresh or a server restart would lose them. Saving each answer means the interview can carry on from where it stopped. I checked it by restarting the voice worker in the middle of an answer, and the whole answer was kept."

**Voice-over, added in editing:** "I left out the reason, so it asked for it. That follow-up was approved in advance."

**Show:** when the second question starts, talk over it with "Sorry, could you repeat that?" Let it stop and repeat the question.

**Voice-over:** "I can interrupt it, and asking for a repeat doesn't cost me the question."

**Show:** begin answering, refresh the page and rejoin the audio if asked. Finish that answer, then say "I'd like to stop the interview" and confirm.

**Voice-over:** "If the page reloads, the interview resumes with the saved answers."

## 5. The report and the decision · 2:55–3:40

**Show:** open the report in the recruiter window. Point to who took the interview. Open one rating and click its quote to jump to the transcript. Add a note and save a decision.

**Say:** "The report shows who took the interview and how they were checked. Each rating comes with an exact quote, and clicking it opens that moment in the transcript. If the quote can't be found in the transcript, the rating is withheld. It also lists tab switches, reloads and pastes as context, but they never change the score. The system doesn't recommend hiring or rejecting anyone. I make that decision and record my reason."

**Show:** the Compare candidates page, if two interviews are finished.

**Say:** "Because everyone had the same questions, I can compare candidates skill by skill."

## 6. Architecture and scale · 3:40–4:20

**Show:** `/architecture`. Scroll through the system diagram, the voice turn diagram and the load test table.

**Say:** "The frontend is Next.js and the backend is FastAPI with PostgreSQL. LiveKit carries the audio, and Gnani handles speech to text and text to speech. The language models understand the answer, but Python code decides what happens next, so the time limit and the approved questions are always respected. Scoring runs in a separate worker.

In a load test on one laptop, the database and API handled 500 simulated interviews within my target. That test didn't include audio or AI models. Ten thousand is a plan, not a result: it needs more voice workers, database connection pooling and larger speech quotas. The page shows those calculations."

## 7. Close · 4:20–4:30

**Show:** the workspace, then the live URL and the GitHub URL on screen.

**Say:** "That's Follow-up: the same questions for everyone, real follow-ups, and ratings you can check. Thank you for watching."

## If something goes wrong

| Problem | What to do |
| --- | --- |
| No follow-up is asked | Give a shorter first answer with no reason in it, and record again with a new link. |
| "All interviewers are busy" | Another interview is still running. Finish it or wait two minutes. |
| The code doesn't arrive | Check spam, then use **Send a new code** after one minute. |
| The report isn't ready | Cut to the rehearsal report. Don't present it as the interview just shown. |
| The video is over 5 minutes | Cut the comparison page first, then shorten the second answer. |

## Before you submit

- [ ] The video is between 3 and 5 minutes and includes the real voice interview.
- [ ] No passwords, keys or other people's email addresses are visible.
- [ ] The video link, live URL, `/architecture` and GitHub repository all open in a private window.

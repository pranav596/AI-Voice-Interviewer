# Voice Interviewer

An AI mock interviewer. It asks questions aloud, listens to your spoken answers, asks follow-ups and gives a scored report.

## Features
- Choose job role, level, interview type and number of questions
- Questions read aloud, answers captured by microphone (or typed)
- AI follow-up questions and feedback report
- Saved history, with resume and delete
- Demo mode that works without an API key

## How it works

    Browser (HTML + JavaScript)          FastAPI server              Services
    - speaks the question       <-->     - checks input      <-->    Gemini API
    - turns your voice to text           - runs the interview  <-->  SQLite / PostgreSQL

Speech is handled by the browser, so there is no separate speech service to pay for.

| File | What it does |
|---|---|
| `backend/main.py` | API routes |
| `backend/ai.py` | Prompts and Gemini calls |
| `backend/database.py` | Two tables: interviews and turns |
| `frontend/` | The web page, voice input and output |
| `tests/test_api.py` | Automated tests |

## Step 1: Install the tools
1. Install [Python](https://www.python.org/downloads/) 3.11 or newer. On Windows, tick **Add Python to PATH**.
2. Install [Git](https://git-scm.com/downloads) and [VS Code](https://code.visualstudio.com/).
3. Use Chrome or Edge for voice input.

## Step 2: Set up the project
Unzip the project, open the `voice-interviewer` folder in VS Code, then open **Terminal > New Terminal**.

Windows (PowerShell):

    py -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    copy .env.example .env

Mac or Linux:

    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    cp .env.example .env

## Step 3: Get an AI key
1. Go to [Google AI Studio](https://aistudio.google.com/apikey) and create an API key.
2. Paste it into `.env` after `GEMINI_API_KEY=`.
3. Never commit `.env` or share the key. It is already listed in `.gitignore`.

Free-tier content can be used by Google to improve its products, so use test answers. If you get a model error, check the current model names in AI Studio and change `GEMINI_MODEL`.

## Step 4: Run it
Windows:

    .venv\Scripts\python -m uvicorn backend.main:app --reload --env-file .env

Mac or Linux:

    .venv/bin/python -m uvicorn backend.main:app --reload --env-file .env

Open http://localhost:8000 and allow the microphone. Press Ctrl+C to stop.

## Step 5: Test
Windows: `.venv\Scripts\python -m pytest`
Mac or Linux: `.venv/bin/python -m pytest`

The tests use demo mode, so they need no key. Also check by hand:

- [ ] The question is spoken aloud
- [ ] Speaking fills the answer box
- [ ] A vague answer gets a follow-up
- [ ] The report appears after the last question
- [ ] History still shows after a page reload
- [ ] It works on your demo laptop and network

## Step 6: Put it on GitHub
Create an empty repository on GitHub, then run these in the project folder. Replace `YOUR-NAME`.

    git init
    git add .
    git commit -m "Voice interviewer"
    git branch -M main
    git remote add origin https://github.com/YOUR-NAME/voice-interviewer.git
    git push -u origin main

Check on GitHub that `.env` is **not** there.

## Step 7: Deploy on Render
1. Sign up at [render.com](https://render.com) with GitHub.
2. Choose **New > Blueprint** and select your repository. Render reads `render.yaml`.
3. Enter your `GEMINI_API_KEY` when asked, then apply.
4. Open the `https://...onrender.com` link. The microphone needs HTTPS, which Render provides.

Free plan limits ([details](https://render.com/docs/free)):
- The server sleeps after 15 minutes without traffic and takes about a minute to wake. Open it before your demo.
- The free database expires 30 days after you create it.
- Only one free database is allowed per workspace.

## Troubleshooting
| Problem | Fix |
|---|---|
| "Demo mode" banner | Key is missing from `.env`. Restart the server after adding it. |
| AI error 400, 403 or 404 | Check the key and `GEMINI_MODEL`. |
| AI limit used up | Free quota reached. Wait, or try another free model. |
| Microphone does nothing | Use Chrome or Edge, allow the mic, check your internet. |
| `No module named backend` | Run the command from the `voice-interviewer` folder. |

## Limits
- History is tied to a random ID in your browser. It is not a real login.
- The rate limit is basic and resets when the server restarts.
- AI scores are practice feedback, not a hiring decision.

## Hackathon pitch ideas
- Demo flow: give one vague answer on purpose to show the follow-up question.
- Possible additions: resume upload for personalised questions, Hindi or Marathi interviews, filler-word counting, progress chart.

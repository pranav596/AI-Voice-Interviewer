# Upgrade steps (Windows + VS Code)

Adds resume-based questions, a progress graph and PDF reports.

## 1. Stop the app and make a backup
1. In the VS Code terminal where the app is running, press **Ctrl+C**.
2. In File Explorer, copy the whole `voice-interviewer` folder and name the copy `voice-interviewer-backup`.

The backup includes your `.env` and `interviews.db`. Keep it private and do not upload it.

## 2. Save your current code in Git
Open the `voice-interviewer` folder in VS Code, then **Terminal > New Terminal**.

If you already use Git:

    git status
    git add -u
    git commit -m "Before upgrade"
    git switch -c upgrade

If `git status` lists new source files of your own, `git add` those by name too. If Git says "not a git repository", skip this step. Your backup is enough.

## 3. Copy the new files
1. Extract `voice-interviewer-upgrade.zip` (right-click > **Extract All**) somewhere else, such as Downloads.
2. Open the extracted folder until you see `backend`, `frontend` and `tests`.
3. Select everything there, copy it, paste it **into** your existing `voice-interviewer` folder and choose **Replace the files in the destination**.

Do not delete your folder first. The zip has no `.env` and no database, so both stay as they are.

### Replaced files
| File | What changed |
|---|---|
| `backend/main.py` | Resume, progress and PDF routes |
| `backend/ai.py` | Resume-aware questions and follow-ups |
| `backend/database.py` | New `interview_profiles` table |
| `frontend/index.html` | Dashboard layout |
| `frontend/style.css` | Responsive design |
| `frontend/app.js` | Upload, graph and download |
| `requirements.txt` | Adds `pypdf` and `fpdf2` |

### New files
| File | Purpose |
|---|---|
| `backend/resume.py` | Validates and reads the PDF |
| `backend/report_pdf.py` | Builds the report |
| `backend/fonts/` | Fonts for the PDF, with licence |
| `frontend/vendor/` | Chart.js, with licence |
| `tests/test_upgrade.py` | Tests for the new features |
| `UPGRADE.md` | This guide |

If you had edited any replaced file, run `git diff` to see what was overwritten and copy your changes back.

## 4. Install the two new libraries

    .venv\Scripts\python -m pip install -r requirements.txt

No virtual environment yet? Run `py -m venv .venv` first.

## 5. Run the tests

    .venv\Scripts\python -m pytest

Expected: **10 passed** (more if you added your own tests).

## 6. Run the app

    .venv\Scripts\python -m uvicorn backend.main:app --reload --env-file .env

Open http://localhost:8000 and press **Ctrl+F5** so the browser loads the new page.

The database upgrades itself: the new table is created at startup and old interviews remain. Old interviews show "Not provided" as the candidate name in PDFs.

## 7. Check by hand
- [ ] Upload a text-based PDF resume (maximum 2 MB, 5 pages) and tick the consent box
- [ ] The questions mention things from your resume
- [ ] A vague answer gets a probing follow-up
- [ ] Voice input and "Hear again" still work
- [ ] After two finished interviews, **Progress** shows two points
- [ ] **Download PDF report** contains your name, scores and transcript
- [ ] Try the page in a narrow window

## 8. Commit and redeploy

    git status

Check that `.env` and `interviews.db` are **not** listed. Then:

    git add .
    git commit -m "Add resume questions, progress graph and PDF reports"
    git switch main
    git merge upgrade
    git push

Render redeploys from GitHub. If it does not, choose **Manual Deploy** in the Render dashboard. Your Render environment variables stay as they are.

## Privacy: what is stored
- The PDF file is never saved.
- Emails, links and phone numbers are masked. Your name, address and other details may remain.
- Extracted text is stored only while an interview is unfinished. It is erased at the end, or when you delete the interview.
- Questions, answers, feedback and your name stay until you delete the interview. These may mention resume details.
- History is tied to a random ID in the browser, not a login. Do not treat it as account-level security.

## Problems
| Problem | Fix |
|---|---|
| `No module named pypdf` or `fpdf` | Repeat step 4. |
| "Too little text found" | The PDF is a scan or image. Export it from Word or Google Docs. |
| Graph is empty | Finish an interview with your API key set. Demo interviews have no scores. |
| Questions ignore the resume | The "Demo mode" banner means the key was not loaded. Use `--env-file .env`. |
| Old design still showing | Press Ctrl+F5. |

The PDF font covers English and most Latin text. Devanagari (Hindi, Marathi) does not render in it.

To undo the upgrade, use your backup folder.

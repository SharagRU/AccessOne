Here is a clean, ready-to-use README.md tailored to your exact folder structure and commands.

README.md
Markdown
# AccessOne

Full-stack web application built with a **FastAPI** (Python) backend and a **Next.js** frontend.

---

## Project Structure

```text
accessone/
├── backend/
│   ├── app/
│   │   └── main.py          # FastAPI application entry point
│   ├── .venv/               # Python virtual environment (ignored in Git)
│   └── requirements.txt     # Python dependencies
└── frontend/
    ├── package.json         # Next.js scripts and dependencies
    └── ...
Prerequisites
Python 3.10+

Node.js 18+ and npm

Getting Started (Local Development)
Run the backend and frontend in two separate terminals at the same time.

1. Start the Backend (Terminal 1)
PowerShell
# Navigate to the backend directory
cd backend

# Activate the virtual environment (Windows PowerShell)
.\.venv\Scripts\Activate.ps1

# Install dependencies (first time only)
pip install -r requirements.txt

# Run the FastAPI server
python -m uvicorn app.main:app --reload
Backend API: http://127.0.0.1:8000

Interactive API Docs (Swagger): http://127.0.0.1:8000/docs

(If PowerShell blocks script execution, run Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned before activating .venv.)

2. Start the Frontend (Terminal 2)
PowerShell
# Navigate to the frontend directory
cd frontend

# Install dependencies (first time only)
npm install

# Run the Next.js development server
npm run dev
Frontend App: http://localhost:3000

Environment Variables
Do not commit .env or secret key files to version control. Configure any required environment variables locally inside backend/.env and frontend/.env.local before starting the servers.


---

### How to Add & Push It to GitHub

1. In `C:\Users\Sharag\Downloads\AccessOne_v2\accessone`, create `README.md` (run `notepad README.md` in PowerShell, paste the markdown above, save, and close).
2. Commit and push it to your repository:
   ```powershell
   git add README.md
   git commit -m "Add README with local setup instructions"
   git push
Refresh [https://github.com/SharagRU/AccessOne](https://github.com/SharagRU/AccessOne) to see it rendered directly on your repo's home page.

## Separate Command Recording

AccessOne can optionally capture the original microphone audio separately from Wispr Flow's transcription. The browser asks for explicit consent and microphone permission before recording. After the streamed task completes, the recording is uploaded to the backend and linked to that task ID.

- Recordings are stored on the backend under `backend/data/voice_recordings/`.
- Maximum upload size: 20 MB per recording.
- Recording history, playback, and deletion are available in the Separate Command Recording panel.
- Recordings are private to the authenticated user and are excluded from Git by `.gitignore`.
- The feature is optional; the normal typed/Wispr Flow task workflow still works without recording.

The API endpoints are `POST /api/v1/recordings`, `GET /api/v1/recordings`, `GET /api/v1/recordings/{recording_id}/audio`, and `DELETE /api/v1/recordings/{recording_id}`. All require the same AccessOne bearer authentication as the task endpoints.

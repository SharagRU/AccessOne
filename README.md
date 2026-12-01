# AccessOne

### Your Voice-First AI Research & Procurement Assistant

AccessOne is an AI-powered research and procurement assistant designed to turn natural-language requests into structured research, vendor comparisons, and approval-ready actions.

Instead of manually searching multiple websites, comparing suppliers, and organizing information, users can describe what they need using voice or text. AccessOne researches the request, presents relevant findings with citations, and helps users evaluate available options.

**Research first. Verify evidence. Approve explicitly.**

---

## What is AccessOne?

AccessOne explores how AI agents can make research and procurement workflows more efficient while keeping important decisions under user control.

The system combines a Next.js frontend with a FastAPI backend, AI-powered research, workflow orchestration, security controls, and optional voice recording.

## Key Features

### 1. Voice-First Interaction
- Natural-language task input.
- Browser microphone support.
- Wispr Flow-compatible voice-to-text workflow.
- Optional separate microphone recording.
- Recording history, playback, and deletion.

### 2. AI-Powered Research
- Groq-powered research workflow.
- Natural-language research requests.
- Structured research results.
- Dynamic vendor information.
- Source citations and evidence.
- Practical caveats and uncertainty handling.

### 3. Vendor Research & Comparison
- Identify relevant suppliers.
- Compare available vendor information.
- Review published prices and minimum order quantities where available.
- Distinguish verified information from estimates.
- Select a vendor for the next workflow stage.

### 4. Human Approval Workflow
AccessOne is designed around explicit user approval.

- Prepare actions before execution.
- Review the proposed action.
- Require explicit approval.
- Maintain action status and audit records.
- Avoid presenting an unapproved action as completed.

### 5. Security & Reliability
- Authentication and permission checks.
- Read, prepare, and execute permission scopes.
- Prompt-injection sanitization.
- Audit logging.
- Idempotency support.
- User-scoped task and recording access.
- Request hardening headers.

### 6. Demo Procurement Workflow
AccessOne includes a simulated procurement checkout experience.

- Demonstration vendor selection.
- Simulated checkout.
- Demo-only QR visualization.
- Simulated approval and receipt.

**Important:** The checkout is a demonstration only. It does not initiate real payments, transfer money, or place real orders.

---

## Architecture

```text
                 USER
                  |
          Voice / Text Input
                  |
                  v
          NEXT.JS FRONTEND
                  |
                  v
            FASTAPI BACKEND
                  |
          Workflow Orchestration
                  |
       +----------+-----------+
       |          |           |
       v          v           v
    Research   Security    Evaluation
       |          |           |
       v          v           v
   Groq AI    Permissions   Test Suite
       |
       v
  Research Results
       |
       v
 Vendor Comparison
       |
       v
 Human Approval
       |
       v
 Demo Workflow
```

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 15 |
| UI | React 19 |
| Backend | Python, FastAPI |
| AI Research | Groq API |
| AI Integration | OpenAI-compatible Python SDK |
| Agent Workflow | LangGraph |
| Validation | Pydantic |
| API Server | Uvicorn |
| Testing | Pytest |
| Containerization | Docker, Docker Compose |

---

## Project Structure

```text
AccessOne/
│
├── backend/
│   ├── app/
│   │   ├── automation/
│   │   ├── eval/
│   │   ├── graph/
│   │   ├── mocks/
│   │   ├── research/
│   │   ├── security/
│   │   ├── storage/
│   │   ├── tools/
│   │   ├── voice/
│   │   ├── demo_checkout.py
│   │   └── main.py
│   │
│   ├── tests/
│   ├── data/
│   ├── Dockerfile
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   └── components/
│   ├── Dockerfile
│   └── package.json
│
├── docker-compose.yml
├── .gitignore
└── README.md
```

---

## Getting Started

### Prerequisites

- Python 3.11+
- Node.js 20+
- npm
- Git

### 1. Clone the Repository

```bash
git clone https://github.com/SharagRU/AccessOne.git
cd AccessOne
```

### 2. Configure the Backend

```bash
cd backend
python -m venv .venv
```

Activate the environment on Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Configure your backend environment variables in `backend/.env`.

The research integration requires:

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-20b
```

The Groq API key must remain on the backend. Never expose it through frontend environment variables or commit it to GitHub.

**Note:** Ensure the OpenAI-compatible Python SDK used by the Groq integration is installed before running the research workflow.

Start the backend:

```bash
python -m uvicorn app.main:app --reload
```

Backend:

`http://localhost:8000`

API documentation:

`http://localhost:8000/docs`

### 3. Configure the Frontend

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

Frontend:

`http://localhost:3000`

---

## Docker

AccessOne includes Dockerfiles for both the frontend and backend, along with a Docker Compose configuration.

The intended architecture is:

- Backend container: FastAPI on port 8000.
- Frontend container: Next.js on port 3000.

Docker Compose configuration is included in the repository. Before using it, configure the environment variables to match the current backend requirements, including `GROQ_API_KEY`, and ensure the frontend API URL points to the backend correctly.

Docker Compose is intended to simplify running the application without manually setting up each service.

---

## API Overview

| Endpoint | Description |
|---|---|
| `GET /health` | Backend health check |
| `GET /api/v1/tools` | List available tools |
| `POST /api/v1/tasks` | Execute a research task |
| `POST /api/v1/tasks/stream` | Stream task progress |
| `GET /api/v1/tasks/{task_id}` | Retrieve a task |
| `POST /api/v1/recordings` | Upload a command recording |
| `GET /api/v1/recordings` | List user recordings |
| `POST /api/v1/actions/prepare` | Prepare an action |
| `POST /api/v1/actions/{action_id}/approve` | Approve or reject an action |
| `POST /api/v1/evals/run` | Run evaluation suite |

Interactive API documentation is available at `/docs` when the backend is running.

---

## Design Philosophy

AccessOne follows three important principles:

**1. Evidence over assumptions**

AI-generated answers should distinguish between verified sources, estimates, and missing information.

**2. Human control over automation**

Preparing an action and approving an action are separate steps. Users should remain in control of consequential decisions.

**3. Transparency over false completion**

The application should communicate what it researched, what it verified, and what it actually executed.

---

## Current Development Status

AccessOne is an actively developed project.

The repository contains:
- Next.js frontend.
- FastAPI backend.
- AI research integration.
- Workflow orchestration.
- Security and permission controls.
- Voice recording functionality.
- Demo procurement workflow.
- Docker configuration.
- Backend tests.

Deployment configuration, environment variables, and end-to-end behavior should be validated before production use.

---

## Future Direction

- More reliable multi-source research.
- Improved vendor verification.
- Stronger research evaluation.
- More capable agent workflows.
- Persistent production-ready storage.
- Improved deployment and observability.
- Expanded integrations.

---

## Author

**Sharag**

GitHub: [@SharagRU](https://github.com/SharagRU)

Repository: [AccessOne](https://github.com/SharagRU/AccessOne)

---

*AccessOne — From natural language to evidence-backed decisions.*

# AccessOne

AccessOne is a voice-first research and procurement assistant built with Next.js and FastAPI. The frontend supports browser-native speech recognition, typed prompts and optional Wispr Flow input. Research runs on the backend through Groq and live web search.

## What this version includes

- **Voice and text input:** browser-native speech recognition where supported, typed requests and optional Wispr Flow.
- **Groq live web research:** normal prompts use Groq's web-search-enabled research flow. Vendor information is shown with source links/citations when returned by the research provider. The app does not silently fall back to mock suppliers.
- **Dynamic vendor shortlist:** supplier cards are built from the backend research response. The user selects a vendor, reviews the proposed action and presses **APPROVE ACTION** as a separate step.
- **Honest action semantics:** confirming a vendor selection records the choice only. It does not place an order, contact a supplier, submit an external form or initiate a payment.
- **One isolated hardcoded demo prompt:** `Choose top 2 vendors available for buying 100 notebook` opens the two existing mock vendors. The user selects one, reviews the proposed demo action and explicitly approves it before a demo bill and non-payment QR are generated.
- **Simulated receipt:** the user can simulate a mobile scan and generate a fake demo receipt. This is not connected to UPI, a bank or a payment gateway and cannot transfer money.
- **Neo-brutalist interface:** bold type, hard borders, sharp corners, offset shadows and high-contrast accent colors, while retaining the responsive research console and execution trace.

The two notebook vendors and their prices are **fixed demo data** from the project's mock supplier data. They are not live supplier offers. All other prompts use the Groq research path.

## Requirements

- Python 3.10+
- Node.js 18+
- A Groq API key with access to the configured model and browser-search tool

## Setup on Windows PowerShell

Keep the backend key in `backend/.env`. Never put it in a frontend environment file or commit it.

### 1. Backend

```powershell
cd C:\path\to\accessone\backend

# Activate your existing virtual environment
.\.venv\Scripts\Activate.ps1

# Install backend dependencies
python -m pip install -r requirements.txt

# Create a local environment file from the example
Copy-Item .env.example .env
notepad .env
```

Add your Groq key to `backend/.env`:

```env
APP_ENV=dev
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-20b
```

Save the file, then start the backend:

```powershell
python -m uvicorn app.main:app --reload
```

Backend: http://127.0.0.1:8000  
API docs: http://127.0.0.1:8000/docs

### 2. Frontend

```powershell
cd C:\path\to\accessone\frontend
npm.cmd install
npm.cmd run dev
```

Frontend: http://localhost:3000

Run npm commands from the `frontend` directory because that is where its `package.json` is located.

## Test the features

1. Open http://localhost:3000.
2. Use the microphone, type a request or dictate into the focused field with Wispr Flow.
3. Try: `Find wholesale notebook suppliers in Bengaluru for 500 units and compare their MOQ, price and delivery details.` The normal research path uses Groq live web research.
4. Select a vendor card. Review the action summary and press **APPROVE ACTION**. AccessOne records the selection only; no order is placed as it is a real data and to generate demo might not be proper hence left like that.
5. Try the exact demo prompt: `Choose top 2 vendors available for buying 100 notebook`.
6. Select one of the two fixed demo vendors, review the proposed action and press **APPROVE ACTION**. Only after approval does the demo bill and non-payment QR appear.
7. Click **Simulate mobile scan**, then **Generate demo receipt** to display fake transaction details.

## Demo QR limitation

The QR contains plain text that explicitly identifies itself as a demo and not a payment. Scanning it with a phone camera only reveals that text. The in-app mobile scan and receipt are simulations. They are not proof of payment, do not create an order and do not contact a supplier.

## Security notes

- Keep `backend/.env` private. Do not upload or commit environment files.
- Groq is called from the backend; the API key is not exposed to the browser.
- The normal vendor-selection endpoint records a selection only and explicitly reports `order_placed: false` and `payment_initiated: false`.
- Never use the fake receipt as proof of a real transaction.
- Web prices, inventory, MOQs and delivery details can change; verify directly with suppliers before making a purchase outside this demo.

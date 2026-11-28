# NyayVaani

**Your court case, explained in your language, by voice.**

NyayVaani is a voice-first multilingual assistant designed to help people understand court orders in simple Hindi and Marathi.

It aims to make legal information more accessible, especially for first-time litigants and people who may find complex legal language difficult.

> **Prototype notice:** This project is a hackathon prototype, not a legal-advice service. Explanations are limited to supported legal phrases and must not replace advice from a qualified legal professional.

## Core Features

- Voice-first interaction with typed input fallback.
- Hindi and Marathi language support.
- PDF court-order upload.
- Page-wise PDF text extraction.
- Simplified explanations of supported civil and criminal court terminology.
- Original text displayed alongside explanations.
- Page references for source verification.
- Text-to-speech for spoken explanations.

## Technology Stack

### Frontend
- React
- Vite
- CSS
- Web Speech API
- Browser Speech Synthesis API

### Backend
- Python
- FastAPI
- Pydantic
- PyMuPDF
- Uvicorn

## Project Structure

```text
NyayVaani/
├── frontend/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── routes/
│   │   │   └── orders.py
│   │   └── services/
│   │       ├── pdf_service.py
│   │       └── explanation_service.py
│   ├── create_demo_pdf.py
│   ├── demo_court_order.pdf
│   └── requirements.txt
├── .gitignore
└── README.md
```

## Backend Setup

### Requirements

- Python 3.14 (tested)
- Git
- VS Code or another code editor

### 1. Clone the repository

```bash
git clone https://github.com/ashnausmani1011/NyayVaani.git
cd NyayVaani
```

### 2. Open the backend directory

```bash
cd backend
```

### 3. Create a virtual environment

**Windows PowerShell:**

```powershell
python -m venv .venv
```

**macOS / Linux:**

```bash
python3 -m venv .venv
```

### 4. Activate the environment

**Windows PowerShell:**

```powershell
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
```

Then activate again.

**macOS / Linux:**

```bash
source .venv/bin/activate
```

### 5. Install dependencies

```bash
pip install -r requirements.txt
```

### 6. Start the backend server

```bash
uvicorn app.main:app --reload
```

The backend will run at:

`http://127.0.0.1:8000`

Interactive API documentation:

`http://127.0.0.1:8000/docs`

## Backend API Endpoints

### 1. Upload a Court Order

**POST** `/api/orders/upload`

Uploads a PDF and extracts its text page by page.

Request:
- Content type: `multipart/form-data`
- Field: `file`
- Accepted format: PDF
- Maximum file size: 10 MB

Response includes:
- Filename
- Total pages
- Extracted text
- Page numbers

### 2. Explain a Court Order

**POST** `/api/orders/explain`

Explains supported legal phrases in Hindi or Marathi.

Example request:

```json
{
  "language": "hi",
  "pages": [
    {
      "page_number": 1,
      "text": "The accused was present before the court."
    }
  ]
}
```

Supported language codes:

- `hi` — Hindi
- `mr` — Marathi

Response includes:
- Original sentence
- Matched legal phrases
- Simplified explanations
- Source page number

## Frontend Integration

The frontend communicates with the backend using:

`http://127.0.0.1:8000`

Recommended interaction flow:

1. Select Hindi or Marathi.
2. Ask a question using voice or typed input.
3. Upload a court-order PDF.
4. Send extracted pages to the explanation endpoint.
5. Display original text and simplified explanations.
6. Read explanations aloud using browser speech synthesis.

**Important:** When frontend and backend run on separate laptops, `localhost` refers to each laptop independently. Use a shared development server or a properly configured network address for cross-device testing.

## Current Limitations

- Only supported, predefined legal phrases are explained.
- The explanation engine uses curated phrase matching, not a generative legal AI model.
- Scanned PDFs without extractable text are not supported.
- Password-protected PDFs are not supported.
- Speech recognition and speech synthesis availability depends on the browser and installed language voices.
- Explanations are not legal advice.

## Demo Document

A fictional court-order PDF is included for testing.

**`backend/demo_court_order.pdf`**

It is explicitly marked as a demo and is not a real court order.

## Team

**Awaz Squad**

- Ashna Usmani
- Ayesha

## Project Purpose

NyayVaani aims to make court-related information easier to understand through accessible, multilingual and voice-first technology.
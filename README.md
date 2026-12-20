# talentLensATS_HR_evluation-system

**TalentLens AI** is a modern, responsive **HR Resume Evaluation & Candidate Screening Studio** built with Flask, PyMuPDF, GitHub REST API, and Google Gemini (**Arthi AI**). It combines deterministic ATS scoring rules with AI semantic understanding so HR teams can screen single or multiple candidates, verify GitHub project proof, and send selection or feedback emails in one streamlined workspace.

---

## ✨ Key Features

- **Multi-Resume Batch Evaluation & Leaderboard**
  - Upload **one or multiple PDF resumes** at once against a single Job Description (PDF or pasted plain text).
  - Automatically ranks candidates by ATS score so HR can switch between candidates across the Dashboard, Skills Matrix, GitHub Projects, HR Decision & Email, and Arthi AI Assistant.
- **Live Streaming Analysis Pipeline**
  - Real-time step-by-step streaming (`POST /analyze-stream`) showing PDF parsing, skill extraction, semantic matching, experience evaluation, and GitHub repository analysis as each stage runs.
- **Automatic GitHub Project Verification**
  - Extracts GitHub profile and repository URLs from **both clickable PDF hyperlink annotations and resume text** (plus optional manual GitHub URLs).
  - Fetches public repositories (languages, topics, stars, README excerpts) and scores project alignment against the Job Description.
- **Hybrid AI + Deterministic ATS Scoring**
  - **70%** Technical Skill Match (normalized + `SKILL_EQUIVALENCES` full/partial matching)
  - **20%** Experience Evaluation
  - **10%** Project Match (blending resume projects and GitHub repository score when available)
- **HR Decision & Candidate Email Workflow**
  - Auto-extracts candidate **Name** and **Email** from the resume PDF.
  - One-click **Select Candidate** (shortlist/interview invitation) or **Not Selected** (constructive rejection email listing specific missing skills and improvement areas).
  - Sends directly via **SMTP (`STARTTLS`)** when configured in `.env`, or provides a `mailto:` link and **Copy Email** fallback.
- **Arthi AI Screening Assistant**
  - Interactive Q&A chat scoped to the active candidate and Job Description, with full Markdown rendering.
- **Responsive Route-Based SaaS UI**
  - Non-scrolling, route-based application shell (`#/intake`, `#/analyzing`, `#/dashboard`, `#/skills`, `#/github`, `#/decision`, `#/assistant`) in a clean **White & Obsidian Black** theme, responsive across desktop, tablet, and mobile devices.

---

## 🗂️ Project Structure

```text
├── app.py                  # Flask server, streaming & batch endpoints, HR email & chat APIs
├── resume_parser.py        # PyMuPDF text, PDF hyperlink GitHub URLs, and contact extractor
├── gemini_utils.py         # Skill extraction, semantic matching, and Arthi AI chat
├── github_utils.py         # GitHub API repository fetcher and JD-matching scorer
├── email_utils.py          # HR decision email builder and SMTP / mailto sender
├── templates/
│   └── index.html          # Route-based HR Evaluation Studio UI
├── static/
│   ├── style.css           # White & Obsidian Black SaaS theme + responsive breakpoints
│   └── main.js             # Client-side routing, NDJSON streaming, Markdown & email UI
├── uploads/                # Runtime upload folder (gitignored)
└── requirements.txt        # Python dependencies
```

---

## 🚀 Setup & Installation

### 1. Clone the repository
```bash
git clone https://github.com/Esan-8055/talentLensATS_HR_evluation-system.git
cd talentLensATS_HR_evluation-system
```

### 2. Create a Virtual Environment
```bash
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS / Linux:
source venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables
Create a `.env` file in the project root:

```env
GEMINI_API_KEY=your_gemini_api_key_here

# Optional: Direct HR email sending via SMTP (STARTTLS)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your_email@gmail.com
SMTP_PASS=your_app_password
SMTP_FROM=your_email@gmail.com

# Optional: Higher GitHub API rate limits
GITHUB_TOKEN=your_github_token_here
```

### 5. Run the Application
```bash
python app.py
```

Open your browser at:
```text
http://127.0.0.1:5000
```

---

## 👤 Author

**By Jega**

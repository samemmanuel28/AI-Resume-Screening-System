# ResumeScreen frontend starter

A small React + Vite frontend for the deployed Resume Screening API.

## Requirements
- Node.js 18+ (Node 20 LTS recommended)
- npm

## Run locally
1. Extract this folder.
2. Open a terminal inside `resume-screening-frontend`.
3. Install packages:
   ```bash
   npm install
   ```
4. Create `.env` by copying `.env.example`.
5. Start the development server:
   ```bash
   npm run dev
   ```
6. Open the local URL Vite prints, usually `http://localhost:5173`.

## Backend connection
Default API base URL:
`https://ai-resume-screening-system-f30v.onrender.com`

The Overview page calls only:
- `GET /health`
- `GET /health/cleaning`

The frontend does **not** call `POST /jobs/{job_id}/rank`.

## Before wiring Jobs, Candidates, and Upload
Open the backend Swagger docs at:
`https://ai-resume-screening-system-f30v.onrender.com/docs`

Confirm the exact routes, HTTP methods, request fields, and response schemas. Then wire those routes in `src/main.jsx`. Jobs and Candidates currently show setup placeholders; Upload currently selects a file locally and does not send it to the API; Rankings is deliberately read-only and does not start a ranking job.

## CORS
If browser requests fail due to CORS, ask the backend developer to allow the exact local origin shown by Vite (commonly `http://localhost:5173`). If Vite selects another port, allow that origin too. Do not use `mode: "no-cors"` as a workaround.

## Build
```bash
npm run build
npm run preview
```

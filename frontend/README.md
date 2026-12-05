# Project Echo --- Frontend

React + Vite + Tailwind CSS SaaS interface for **Project Echo --- AI-Powered Organizational Memory System**.

## Tech Stack
- React 18 + Vite
- Tailwind CSS
- React Router DOM
- Axios
- Lucide React
- Recharts
- React Markdown
- Sonner

## Setup

1. Install dependencies:

   ```powershell
   cd frontend
   npm install
   ```

2. Configure environment variables:

   ```powershell
   Copy-Item .env.example .env
   ```

   Ensure `VITE_API_BASE_URL=http://localhost:8000` points to the FastAPI backend. Never put Adaption or database credentials in frontend env files.

3. Start the development server:

   ```powershell
   npm run dev
   ```

4. Build for production:

   ```powershell
   npm run build
   ```

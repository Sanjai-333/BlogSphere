# BlogSphere – Full-Stack Blogging Platform

A React + Flask + PostgreSQL blogging platform with JWT authentication, post management, and comments.

## Requirements
- Node.js 18+
- Python 3.10+
- PostgreSQL

## 1. Database setup
Create a PostgreSQL database named `blogsphere`, then run the SQL in `database/schema.sql` using pgAdmin or psql.

## 2. Backend setup
Open a terminal in `backend`:

```bash
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

pip install -r requirements.txt
```

Copy `.env.example` to `.env` and update your PostgreSQL username/password.

Start the backend:

```bash
python app.py
```

Backend runs at `http://127.0.0.1:5000`.

## 3. Frontend setup
Open another terminal in `frontend`:

```bash
npm install
npm run dev
```

Open the Vite URL shown in the terminal (usually `http://localhost:5173`).

## Features
- Register and log in using hashed passwords and JWT.
- Browse published posts and search by title.
- Create, edit, and delete your own posts.
- View a post and add/delete comments.
- Protected routes and ownership checks on the backend.

## Notes
- Never commit your real `.env` file or production secrets.
- This is a learning project. Before production deployment, add rate limiting, email verification, stronger validation, HTTPS, and managed secret storage.

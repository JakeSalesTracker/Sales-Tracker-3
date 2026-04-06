# FAS Sales Tracker

A self-contained sales tracking web app built with **Python / Flask + SQLite**.
Supports multiple users with **Admin** and **Sales Rep** roles, monthly goal tracking, call/cash logging, and a live dashboard.

---

## Quick Start

### 1. Prerequisites
- Python 3.8 or higher
- pip

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Run the app

```bash
python app.py
```

The app will automatically create the SQLite database (`tracker.db`) and seed a default admin account on first run.

Open your browser to: **http://localhost:5000**

---

## Default Login

| Username | Password  | Role  |
|----------|-----------|-------|
| admin    | admin123  | Admin |

> **Change the admin password immediately** after first login via Admin → Users → Reset Password.

---

## Features

### Sales Rep
- Log daily calls taken and cash collected
- Edit or delete log entries
- View monthly dashboard with goal progress bars
- Average cash per call calculated automatically

### Admin
- View all reps' stats on one screen with team totals
- Set monthly call and cash goals per user (or a global team goal)
- Manage users: add, edit, reset passwords, activate/deactivate
- Navigate to any past or future month

---

## Project Structure

```
FASSALESTRACKER/
├── app.py               ← Flask app (routes, DB helpers, auth)
├── requirements.txt
├── README.md
├── tracker.db           ← Auto-created on first run (SQLite)
├── templates/
│   ├── base.html
│   ├── login.html
│   ├── dashboard.html
│   ├── log_entry.html
│   ├── admin_panel.html
│   ├── admin_goals.html
│   └── admin_users.html
└── static/
    ├── style.css
    └── main.js
```

---

## Deploying to Production

For a public deployment (e.g. a VPS or Render.com):

1. Set a strong secret key via environment variable:
   ```bash
   export SECRET_KEY="your-very-long-random-string"
   ```
2. Use **gunicorn** instead of the built-in dev server:
   ```bash
   pip install gunicorn
   gunicorn app:app
   ```
3. Put **nginx** or **Caddy** in front as a reverse proxy.
4. Keep `tracker.db` in a persistent volume — it holds all your data.

---

## Uploading to GitHub

```bash
git init
git add .
git commit -m "Initial commit – FAS Sales Tracker"
git remote add origin https://github.com/JakeSalesTracker/FASSALESTRACKER.git
git push -u origin main
```

> The `.gitignore` below keeps the database and cache files out of version control.

### Recommended `.gitignore`
```
tracker.db
__pycache__/
*.pyc
.env
instance/
```

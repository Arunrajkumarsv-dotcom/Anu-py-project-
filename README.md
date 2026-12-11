# BookNest – Library Book Borrowing System

Flask + PostgreSQL library application. It supports catalog search, member selection,
borrowing, returns, loan status, overdue tracking, and fines.

## 1. Configure PostgreSQL

Start PostgreSQL. Copy `.env.example` to `.env` in this folder and put your own
PostgreSQL password in `DB_PASSWORD`. Never share `.env` or commit it to Git.

```bash
cp .env.example .env
```

The default connection settings are:
- Host: `localhost`
- Port: `5432`
- Database: `booknest`
- User: `postgres`

## 2. Install Python dependencies (Mac)

Open Terminal in this `booknest` folder:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## 3. Initialize the database

```bash
python init_db.py
```

This creates the database if it does not exist, creates missing tables, and inserts
demo data only when needed. It does not drop existing tables or delete existing loans.

## 4. Start BookNest

```bash
python app.py
```

Open http://127.0.0.1:5000 in your browser.

## 5. Test the database connection

Open http://127.0.0.1:5000/api/health. A successful connection returns:
`{"ok": true, "database": "connected"}`.

## Library rules

- Loan period: 14 days.
- Maximum active books per member: 3.
- Fine: Rs. 2 per day after the due date.

## Troubleshooting

If an API reports an error, read the detailed traceback in the terminal where
`python app.py` is running. The browser now displays a clearer error message.

"""BookNest - Library Book Borrowing System (Flask + PostgreSQL)."""
import logging
from datetime import date, datetime, timedelta

import psycopg2
from psycopg2 import IntegrityError, OperationalError
from psycopg2.extras import RealDictCursor
from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from config import DB_CONFIG, FINE_PER_DAY, LOAN_DAYS, MAX_ACTIVE_LOANS

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("booknest")

def get_connection():
    return psycopg2.connect(**DB_CONFIG)

def serialize(rows):
    result = []
    for row in rows:
        item = {}
        for key, value in row.items():
            item[key] = value.isoformat() if isinstance(value, (date, datetime)) else value
        result.append(item)
    return result

def fetch_all(query, params=()):
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query, params)
            return serialize(cur.fetchall())
    finally:
        conn.close()

def search_books(term="", genre="All", only_available=False):
    query = "SELECT * FROM books WHERE 1=1"
    params = []
    if term:
        query += " AND (title ILIKE %s OR author ILIKE %s)"
        params.extend([f"%{term}%", f"%{term}%"])
    if genre and genre != "All":
        query += " AND genre = %s"
        params.append(genre)
    if only_available:
        query += " AND available_copies > 0"
    query += " ORDER BY title"
    return fetch_all(query, params)

def get_records(status="all"):
    rows = fetch_all("""
        SELECT r.record_id, r.book_id, r.member_id, b.title, b.author,
               m.name AS member_name, r.borrow_date, r.due_date,
               r.return_date, r.fine_amount,
               CASE WHEN r.return_date IS NOT NULL THEN 'Returned'
                    WHEN r.due_date < CURRENT_DATE THEN 'Overdue'
                    ELSE 'Borrowed' END AS status,
               CASE WHEN r.return_date IS NULL AND r.due_date < CURRENT_DATE
                    THEN CURRENT_DATE - r.due_date ELSE 0 END AS days_overdue
        FROM borrow_records r
        JOIN books b ON b.book_id = r.book_id
        JOIN members m ON m.member_id = r.member_id
        ORDER BY r.return_date IS NOT NULL, r.due_date, r.record_id DESC
    """)
    for row in rows:
        if row["status"] == "Overdue":
            row["fine_amount"] = row["days_overdue"] * FINE_PER_DAY
    if status == "active":
        return [r for r in rows if r["status"] in ("Borrowed", "Overdue")]
    if status == "overdue":
        return [r for r in rows if r["status"] == "Overdue"]
    if status == "returned":
        return [r for r in rows if r["status"] == "Returned"]
    return rows

def borrow_book(book_id, member_id):
    conn = get_connection()
    try:
        with conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                # Lock both rows so simultaneous requests cannot over-lend.
                cur.execute("SELECT * FROM books WHERE book_id = %s FOR UPDATE", (book_id,))
                book = cur.fetchone()
                cur.execute("SELECT * FROM members WHERE member_id = %s FOR UPDATE", (member_id,))
                member = cur.fetchone()

                if book is None or member is None:
                    return {"message": "The selected book or member was not found."}, 404
                if book["available_copies"] <= 0:
                    return {"message": f"No copies of '{book['title']}' are available."}, 409

                cur.execute("""
                    SELECT book_id, due_date FROM borrow_records
                    WHERE member_id = %s AND return_date IS NULL
                """, (member_id,))
                open_loans = cur.fetchall()

                if len(open_loans) >= MAX_ACTIVE_LOANS:
                    return {"message": f"{member['name']} already holds {MAX_ACTIVE_LOANS} books. Return one first."}, 409
                if any(row["book_id"] == book_id for row in open_loans):
                    return {"message": f"{member['name']} already has this book."}, 409
                if any(row["due_date"] < date.today() for row in open_loans):
                    return {"message": f"{member['name']} has an overdue book. Return it before borrowing again."}, 409

                due_date = date.today() + timedelta(days=LOAN_DAYS)
                cur.execute("""
                    INSERT INTO borrow_records (book_id, member_id, borrow_date, due_date)
                    VALUES (%s, %s, CURRENT_DATE, %s)
                """, (book_id, member_id, due_date))
                cur.execute("""
                    UPDATE books SET available_copies = available_copies - 1
                    WHERE book_id = %s
                """, (book_id,))
        return {"message": f"{member['name']} borrowed '{book['title']}'. Due {due_date:%d %b %Y}."}, 201
    except IntegrityError:
        conn.rollback()
        return {"message": "This member already has an active loan for this book. Refresh the page and try again."}, 409
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def return_book(record_id):
    conn = get_connection()
    try:
        with conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT * FROM borrow_records WHERE record_id = %s FOR UPDATE", (record_id,))
                record = cur.fetchone()
                if record is None:
                    return {"message": "Borrow record not found."}, 404
                if record["return_date"] is not None:
                    return {"message": "This book has already been returned."}, 409

                days_late = max((date.today() - record["due_date"]).days, 0)
                fine = days_late * FINE_PER_DAY
                cur.execute("""
                    UPDATE borrow_records
                    SET return_date = CURRENT_DATE, fine_amount = %s
                    WHERE record_id = %s
                """, (fine, record_id))
                cur.execute("""
                    UPDATE books SET available_copies = LEAST(total_copies, available_copies + 1)
                    WHERE book_id = %s
                """, (record["book_id"],))
        message = (f"Returned {days_late} day(s) late. Fine: Rs. {fine}."
                   if days_late else "Returned on time. Thank you!")
        return {"message": message, "fine": fine}, 200
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def get_members():
    return fetch_all("""
        SELECT m.member_id, m.name, m.email, m.department, m.joined_on,
               COUNT(r.record_id) FILTER (WHERE r.return_date IS NULL) AS active_loans,
               COUNT(r.record_id) FILTER (
                   WHERE r.return_date IS NULL AND r.due_date < CURRENT_DATE
               ) AS overdue_loans
        FROM members m
        LEFT JOIN borrow_records r ON r.member_id = m.member_id
        GROUP BY m.member_id
        ORDER BY m.name
    """)

def get_stats():
    rows = fetch_all("""
        SELECT
          (SELECT COUNT(*) FROM books) AS titles,
          (SELECT COALESCE(SUM(available_copies), 0) FROM books) AS available_copies,
          (SELECT COUNT(*) FROM borrow_records WHERE return_date IS NULL) AS active_loans,
          (SELECT COUNT(*) FROM borrow_records
             WHERE return_date IS NULL AND due_date < CURRENT_DATE) AS overdue,
          (SELECT COUNT(*) FROM members) AS members
    """)
    return rows[0] if rows else {
        "titles": 0, "available_copies": 0, "active_loans": 0, "overdue": 0, "members": 0
    }

def parse_positive_int(value, field_name):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"Please choose a valid {field_name}.")
    if number <= 0:
        raise ValueError(f"Please choose a valid {field_name}.")
    return number

@app.get("/")
def home():
    return render_template("index.html", loan_days=LOAN_DAYS,
                           max_loans=MAX_ACTIVE_LOANS, fine=FINE_PER_DAY)

@app.get("/api/health")
def api_health():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
    return jsonify({"ok": True, "database": "connected"})

@app.get("/api/stats")
def api_stats():
    return jsonify(get_stats())

@app.get("/api/books")
def api_books():
    return jsonify(search_books(
        term=request.args.get("q", "").strip(),
        genre=request.args.get("genre", "All"),
        only_available=request.args.get("available") == "1"
    ))

@app.get("/api/genres")
def api_genres():
    rows = fetch_all("SELECT DISTINCT genre FROM books ORDER BY genre")
    return jsonify([row["genre"] for row in rows])

@app.get("/api/members")
def api_members():
    return jsonify(get_members())

@app.get("/api/records")
def api_records():
    return jsonify(get_records(request.args.get("status", "all")))

@app.post("/api/borrow")
def api_borrow():
    data = request.get_json(silent=True) or {}
    book_id = parse_positive_int(data.get("book_id"), "book")
    member_id = parse_positive_int(data.get("member_id"), "member")
    payload, status = borrow_book(book_id, member_id)
    return jsonify(payload), status

@app.post("/api/return")
def api_return():
    data = request.get_json(silent=True) or {}
    record_id = parse_positive_int(data.get("record_id"), "borrow record")
    payload, status = return_book(record_id)
    return jsonify(payload), status

@app.errorhandler(ValueError)
def invalid_request(error):
    return jsonify({"message": str(error)}), 400

@app.errorhandler(OperationalError)
def database_unavailable(error):
    logger.exception("PostgreSQL connection error: %s", error)
    return jsonify({
        "message": "BookNest cannot connect to PostgreSQL. Check that PostgreSQL is running and the .env username/password/database are correct."
    }), 503

@app.errorhandler(psycopg2.Error)
def database_error(error):
    logger.exception("PostgreSQL query error: %s", error)
    return jsonify({"message": "The database rejected this request. Check the VS Code terminal for the detailed PostgreSQL error."}), 500

@app.errorhandler(Exception)
def unexpected_error(error):
    if isinstance(error, HTTPException):
        return error
    logger.exception("Unexpected BookNest error: %s", error)
    return jsonify({"message": "BookNest hit an unexpected error. Check the VS Code terminal for details."}), 500

if __name__ == "__main__":
    app.run(debug=True)

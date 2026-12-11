-- BookNest database schema.
-- Safe to run more than once: this script does NOT drop existing tables or records.

CREATE TABLE IF NOT EXISTS members (
    member_id   SERIAL PRIMARY KEY,
    name        VARCHAR(100) NOT NULL,
    email       VARCHAR(120) NOT NULL UNIQUE,
    department  VARCHAR(80)  NOT NULL,
    joined_on   DATE NOT NULL DEFAULT CURRENT_DATE
);

CREATE TABLE IF NOT EXISTS books (
    book_id          SERIAL PRIMARY KEY,
    title            VARCHAR(160) NOT NULL,
    author           VARCHAR(120) NOT NULL,
    genre            VARCHAR(60)  NOT NULL,
    total_copies     INT NOT NULL CHECK (total_copies > 0),
    available_copies INT NOT NULL CHECK (available_copies >= 0),
    CHECK (available_copies <= total_copies)
);

CREATE TABLE IF NOT EXISTS borrow_records (
    record_id    SERIAL PRIMARY KEY,
    book_id      INT NOT NULL REFERENCES books(book_id) ON DELETE CASCADE,
    member_id    INT NOT NULL REFERENCES members(member_id) ON DELETE CASCADE,
    borrow_date  DATE NOT NULL DEFAULT CURRENT_DATE,
    due_date     DATE NOT NULL,
    return_date  DATE,
    fine_amount  INT NOT NULL DEFAULT 0,
    CHECK (due_date >= borrow_date)
);

CREATE UNIQUE INDEX IF NOT EXISTS one_active_loan_per_title
    ON borrow_records (book_id, member_id) WHERE return_date IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS books_title_author_unique
    ON books (title, author);

-- Seed members only when they do not already exist.
INSERT INTO members (name, email, department) VALUES
  ('Aarav Kumar', 'aarav.kumar@college.edu', 'Computer Science'),
  ('Priya Sharma', 'priya.sharma@college.edu', 'Information Technology'),
  ('Karthik Raja', 'karthik.raja@college.edu', 'Electronics'),
  ('Divya Lakshmi', 'divya.l@college.edu', 'Mechanical'),
  ('Mohammed Faiz', 'faiz.m@college.edu', 'Civil'),
  ('Sneha Reddy', 'sneha.reddy@college.edu', 'Computer Science')
ON CONFLICT (email) DO NOTHING;

INSERT INTO books (title, author, genre, total_copies, available_copies) VALUES
  ('Clean Code', 'Robert C. Martin', 'Technology', 3, 3),
  ('The Pragmatic Programmer', 'Andrew Hunt', 'Technology', 2, 2),
  ('Introduction to Algorithms', 'Thomas H. Cormen', 'Technology', 2, 2),
  ('Atomic Habits', 'James Clear', 'Self-Help', 4, 4),
  ('Wings of Fire', 'A.P.J. Abdul Kalam', 'Biography', 3, 3),
  ('The Alchemist', 'Paulo Coelho', 'Fiction', 3, 3),
  ('Sapiens', 'Yuval Noah Harari', 'History', 2, 2),
  ('Database System Concepts', 'Abraham Silberschatz', 'Technology', 2, 2),
  ('Ponniyin Selvan', 'Kalki Krishnamurthy', 'Fiction', 2, 2),
  ('A Brief History of Time', 'Stephen Hawking', 'Science', 1, 1),
  ('Python Crash Course', 'Eric Matthes', 'Technology', 2, 2),
  ('The Psychology of Money', 'Morgan Housel', 'Finance', 2, 2)
ON CONFLICT DO NOTHING;

-- Add demonstration loans only for a brand-new/empty loan table.
INSERT INTO borrow_records (book_id, member_id, borrow_date, due_date, return_date, fine_amount)
SELECT seed.book_id, seed.member_id, seed.borrow_date, seed.due_date, seed.return_date, seed.fine_amount
FROM (VALUES
  (10, 1, CURRENT_DATE - 20, CURRENT_DATE - 6,  NULL::date, 0),
  ( 1, 2, CURRENT_DATE - 18, CURRENT_DATE - 4,  NULL::date, 0),
  ( 4, 3, CURRENT_DATE - 5,  CURRENT_DATE + 9,  NULL::date, 0),
  ( 6, 4, CURRENT_DATE - 10, CURRENT_DATE + 4,  NULL::date, 0),
  ( 2, 1, CURRENT_DATE - 3,  CURRENT_DATE + 11, NULL::date, 0),
  ( 3, 6, CURRENT_DATE - 12, CURRENT_DATE + 2,  NULL::date, 0),
  (11, 3, CURRENT_DATE - 8,  CURRENT_DATE + 6,  NULL::date, 0),
  ( 7, 5, CURRENT_DATE - 30, CURRENT_DATE - 16, CURRENT_DATE - 14, 4),
  ( 5, 2, CURRENT_DATE - 25, CURRENT_DATE - 11, CURRENT_DATE - 12, 0),
  ( 8, 4, CURRENT_DATE - 40, CURRENT_DATE - 26, CURRENT_DATE - 27, 0)
) AS seed(book_id, member_id, borrow_date, due_date, return_date, fine_amount)
WHERE NOT EXISTS (SELECT 1 FROM borrow_records);

-- Recalculate inventory from the active loans, keeping copies consistent.
UPDATE books
SET available_copies = total_copies - (
    SELECT COUNT(*) FROM borrow_records r
    WHERE r.book_id = books.book_id AND r.return_date IS NULL
);

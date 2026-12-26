import os
from datetime import datetime, timedelta, timezone
from functools import wraps

import jwt
import pg8000
from dotenv import load_dotenv
from flask import Flask, jsonify, request, g
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash

load_dotenv()
app = Flask(__name__)
CORS(app, origins=[
    "http://localhost:5173",
    "http://127.0.0.1:5173"
])
JWT_SECRET = os.getenv("JWT_SECRET", "development_secret_change_me")

def get_connection():
    return pg8000.connect(
        host=os.getenv("DB_HOST", "localhost"),
        database=os.getenv("DB_NAME", "blogsphere"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", ""),
        port=int(os.getenv("DB_PORT", "5432"))
    )

def token_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        header = request.headers.get("Authorization", "")
        token = header.replace("Bearer ", "", 1) if header.startswith("Bearer ") else ""
        if not token:
            return jsonify({"error": "Authentication required"}), 401
        try:
            payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
            g.user_id = int(payload["user_id"])
            g.user_name = payload["name"]
        except (jwt.InvalidTokenError, KeyError, ValueError):
            return jsonify({"error": "Invalid or expired token"}), 401
        return fn(*args, **kwargs)
    return wrapper

def row_to_dict(cursor, row):
    return {desc[0]: (value.isoformat() if isinstance(value, datetime) else value)
            for desc, value in zip(cursor.description, row)}

@app.get("/")
def home():
    return jsonify({"message": "BlogSphere API is running"})

@app.post("/api/auth/register")
def register():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    if not name or not email or len(password) < 8:
        return jsonify({"error": "Enter your name, email, and a password with at least 8 characters"}), 400
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (%s, %s, %s) RETURNING id, name, email",
            (name, email, generate_password_hash(password))
        )
        user = row_to_dict(cur, cur.fetchone())
        conn.commit()
        return jsonify({"message": "Account created successfully", "user": user}), 201
    except pg8000.IntegrityError:
        conn.rollback()
        return jsonify({"error": "An account with this email already exists"}), 409
    finally:
        cur.close()
        conn.close()

@app.post("/api/auth/login")
def login():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, name, email, password_hash FROM users WHERE email = %s", (email,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    if not row or not check_password_hash(row[3], password):
        return jsonify({"error": "Invalid email or password"}), 401
    token = jwt.encode({
        "user_id": row[0], "name": row[1],
        "exp": datetime.now(timezone.utc) + timedelta(hours=12)
    }, JWT_SECRET, algorithm="HS256")
    return jsonify({"token": token, "user": {"id": row[0], "name": row[1], "email": row[2]}})

@app.get("/api/posts")
def get_posts():
    search = request.args.get("search", "").strip()
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT p.id, p.title, p.content, p.created_at, p.updated_at,
               u.id AS user_id, u.name AS author,
               (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comment_count
        FROM posts p JOIN users u ON u.id = p.user_id
        WHERE (%s = '' OR p.title ILIKE %s OR p.content ILIKE %s)
        ORDER BY p.created_at DESC
    """, (search, f"%{search}%", f"%{search}%"))
    posts = [row_to_dict(cur, row) for row in cur.fetchall()]
    cur.close()
    conn.close()
    return jsonify(posts)

@app.get("/api/posts/<int:post_id>")
def get_post(post_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT p.id, p.title, p.content, p.created_at, p.updated_at,
               u.id AS user_id, u.name AS author
        FROM posts p JOIN users u ON u.id = p.user_id WHERE p.id = %s
    """, (post_id,))
    row = cur.fetchone()
    if not row:
        cur.close()
        conn.close()
        return jsonify({"error": "Post not found"}), 404
    post = row_to_dict(cur, row)
    cur.execute("""
        SELECT c.id, c.content, c.created_at, u.id AS user_id, u.name AS author
        FROM comments c JOIN users u ON u.id = c.user_id
        WHERE c.post_id = %s ORDER BY c.created_at ASC
    """, (post_id,))
    post["comments"] = [row_to_dict(cur, item) for item in cur.fetchall()]
    cur.close()
    conn.close()
    return jsonify(post)

@app.post("/api/posts")
@token_required
def create_post():
    data = request.get_json(silent=True) or {}
    title = str(data.get("title", "")).strip()
    content = str(data.get("content", "")).strip()
    if not title or not content:
        return jsonify({"error": "Title and content are required"}), 400
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("INSERT INTO posts (user_id, title, content) VALUES (%s, %s, %s) RETURNING id",
                (g.user_id, title, content))
    post_id = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "Post published", "id": post_id}), 201

@app.put("/api/posts/<int:post_id>")
@token_required
def update_post(post_id):
    data = request.get_json(silent=True) or {}
    title = str(data.get("title", "")).strip()
    content = str(data.get("content", "")).strip()
    if not title or not content:
        return jsonify({"error": "Title and content are required"}), 400
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE posts SET title=%s, content=%s, updated_at=CURRENT_TIMESTAMP WHERE id=%s AND user_id=%s",
                (title, content, post_id, g.user_id))
    changed = cur.rowcount
    conn.commit()
    cur.close()
    conn.close()
    if not changed:
        return jsonify({"error": "Post not found or you do not own this post"}), 404
    return jsonify({"message": "Post updated"})

@app.delete("/api/posts/<int:post_id>")
@token_required
def delete_post(post_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM posts WHERE id=%s AND user_id=%s", (post_id, g.user_id))
    changed = cur.rowcount
    conn.commit()
    cur.close()
    conn.close()
    if not changed:
        return jsonify({"error": "Post not found or you do not own this post"}), 404
    return jsonify({"message": "Post deleted"})

@app.post("/api/posts/<int:post_id>/comments")
@token_required
def add_comment(post_id):
    data = request.get_json(silent=True) or {}
    content = str(data.get("content", "")).strip()
    if not content:
        return jsonify({"error": "Comment cannot be empty"}), 400
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id FROM posts WHERE id=%s", (post_id,))
    if not cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"error": "Post not found"}), 404
    cur.execute("INSERT INTO comments (post_id, user_id, content) VALUES (%s, %s, %s) RETURNING id",
                (post_id, g.user_id, content))
    comment_id = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "Comment added", "id": comment_id}), 201

@app.delete("/api/comments/<int:comment_id>")
@token_required
def delete_comment(comment_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM comments WHERE id=%s AND user_id=%s", (comment_id, g.user_id))
    changed = cur.rowcount
    conn.commit()
    cur.close()
    conn.close()
    if not changed:
        return jsonify({"error": "Comment not found or you do not own this comment"}), 404
    return jsonify({"message": "Comment deleted"})

if __name__ == "__main__":
    app.run(debug=True, port=5000)

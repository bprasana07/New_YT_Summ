"""
Authentication Module for YouTube Transcript Extractor
Handles user registration, login, logout, and session management
"""

from flask import session, redirect, url_for, flash
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import os
from datetime import datetime

# Database configuration
DB_PATH = 'users.db'

def init_db():
    """Initialize the user database"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Create users table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_login TIMESTAMP,
            is_active BOOLEAN DEFAULT 1
        )
    ''')
    
    # Create user_transcripts table to track user's transcript history
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS user_transcripts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            video_id TEXT NOT NULL,
            video_url TEXT,
            transcript_filename TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')
    
    conn.commit()
    conn.close()
    print("✓ Database initialized successfully")

def create_user(username, email, password):
    """
    Create a new user account
    Returns: (success: bool, message: str, user_id: int or None)
    """
    try:
        # Validate input
        if not username or len(username) < 3:
            return False, "Username must be at least 3 characters long", None
        
        if not email or '@' not in email:
            return False, "Invalid email address", None
        
        if not password or len(password) < 6:
            return False, "Password must be at least 6 characters long", None
        
        # Hash password
        password_hash = generate_password_hash(password)
        
        # Insert into database
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        cursor.execute(
            'INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)',
            (username, email, password_hash)
        )
        
        user_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        print(f"✓ User created: {username} (ID: {user_id})")
        return True, "Account created successfully!", user_id
        
    except sqlite3.IntegrityError as e:
        if 'username' in str(e):
            return False, "Username already exists", None
        elif 'email' in str(e):
            return False, "Email already registered", None
        else:
            return False, "Registration failed", None
    except Exception as e:
        print(f"Error creating user: {e}")
        return False, f"Registration error: {str(e)}", None

def verify_user(username, password):
    """
    Verify user credentials
    Returns: (success: bool, message: str, user_data: dict or None)
    """
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute(
            'SELECT * FROM users WHERE username = ? AND is_active = 1',
            (username,)
        )
        
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            return False, "Invalid username or password", None
        
        # Check password
        if check_password_hash(user['password_hash'], password):
            # Update last login
            cursor.execute(
                'UPDATE users SET last_login = ? WHERE id = ?',
                (datetime.now(), user['id'])
            )
            conn.commit()
            
            user_data = {
                'id': user['id'],
                'username': user['username'],
                'email': user['email'],
                'created_at': user['created_at']
            }
            
            conn.close()
            print(f"✓ User logged in: {username}")
            return True, "Login successful!", user_data
        else:
            conn.close()
            return False, "Invalid username or password", None
            
    except Exception as e:
        print(f"Error verifying user: {e}")
        return False, f"Login error: {str(e)}", None

def get_user_by_id(user_id):
    """Get user information by ID"""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute('SELECT * FROM users WHERE id = ?', (user_id,))
        user = cursor.fetchone()
        conn.close()
        
        if user:
            return {
                'id': user['id'],
                'username': user['username'],
                'email': user['email'],
                'created_at': user['created_at']
            }
        return None
    except Exception as e:
        print(f"Error getting user: {e}")
        return None

def save_user_transcript(user_id, video_id, video_url, transcript_filename):
    """Save transcript to user's history"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        cursor.execute(
            '''INSERT INTO user_transcripts 
               (user_id, video_id, video_url, transcript_filename) 
               VALUES (?, ?, ?, ?)''',
            (user_id, video_id, video_url, transcript_filename)
        )
        
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        print(f"Error saving transcript: {e}")
        return False

def get_user_transcripts(user_id, limit=20):
    """Get user's transcript history"""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute(
            '''SELECT * FROM user_transcripts 
               WHERE user_id = ? 
               ORDER BY created_at DESC 
               LIMIT ?''',
            (user_id, limit)
        )
        
        transcripts = cursor.fetchall()
        conn.close()
        
        return [dict(t) for t in transcripts]
    except Exception as e:
        print(f"Error getting transcripts: {e}")
        return []

# Decorator for protecting routes
def login_required(f):
    """Decorator to require login for routes"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login_page'))
        return f(*args, **kwargs)
    return decorated_function

def get_current_user():
    """Get current logged-in user from session"""
    if 'user_id' in session:
        return get_user_by_id(session['user_id'])
    return None

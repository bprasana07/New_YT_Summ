# YouTube Transcript Extractor with Authentication

A Flask-based web application that extracts YouTube video transcripts with user authentication, translation support, and AI-powered summarization.

## 🎯 Features

### Authentication System
- ✅ User registration with email validation
- ✅ Secure login/logout
- ✅ Password hashing (Werkzeug security)
- ✅ Session management
- ✅ Protected routes
- ✅ User profile with transcript history
- ✅ SQLite database for user management

### Core Features
- 📺 Extract transcripts from YouTube videos
- 🌍 Multi-language support with automatic translation
- 🤖 AI-powered summarization (OpenAI GPT)
- 💬 Q&A functionality using RAG
- 📊 User dashboard with transcript history
- 📁 Save and manage transcripts

## 🚀 Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Environment Variables

Create a `.env` file in the root directory:

```env
# Flask Configuration
SECRET_KEY=your-secret-key-here-change-this

# LLM Configuration
LLM_PROVIDER=openai
OPENAI_API_KEY=your-openai-api-key-here
OPENAI_MODEL=gpt-4o-mini
```

**Important**: 
- Replace `your-secret-key-here-change-this` with a random secret key
- Replace `your-openai-api-key-here` with your actual OpenAI API key
- You can generate a secret key using: `python -c "import os; print(os.urandom(24).hex())"`

### 3. Run the Application

```bash
python app_with_auth.py
```

The application will:
- Initialize the user database automatically
- Start on `http://localhost:5000`
- Require login to access the main features

## 📁 Project Structure

```
youtube-transcript-extractor/
├── app_with_auth.py          # Main Flask application with auth
├── auth.py                    # Authentication module
├── requirements.txt           # Python dependencies
├── .env                       # Environment variables (create this)
├── templates/
│   ├── index.html            # Main transcript extractor page
│   ├── login.html            # Login page
│   ├── register.html         # Registration page
│   └── profile.html          # User profile & history
├── transcripts/              # Saved transcripts (auto-created)
└── users.db                  # SQLite database (auto-created)
```

## 🔐 Authentication Flow

### Registration
1. Visit `/register-page`
2. Enter username (min 3 characters)
3. Enter valid email address
4. Create password (min 6 characters)
5. Confirm password
6. Auto-login after successful registration

### Login
1. Visit `/login-page` (or root `/` if not logged in)
2. Enter username and password
3. Click "Sign In"
4. Redirected to transcript extractor

### Protected Routes
All main application routes require authentication:
- `/` - Home/Main transcript extractor
- `/api/extract` - Extract transcript API
- `/api/summarize` - Summarize transcript API
- `/api/ask` - Q&A API
- `/profile` - User profile and history

## 📊 Database Schema

### Users Table
```sql
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_login TIMESTAMP,
    is_active BOOLEAN DEFAULT 1
)
```

### User Transcripts Table
```sql
CREATE TABLE user_transcripts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    video_id TEXT NOT NULL,
    video_url TEXT,
    transcript_filename TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id)
)
```

## 🛠️ API Endpoints

### Authentication Endpoints
- `GET /login-page` - Show login form
- `POST /login` - Process login
- `GET /register-page` - Show registration form
- `POST /register` - Process registration
- `GET /logout` - Logout user
- `GET /profile` - User profile (requires login)

### Application Endpoints
- `POST /api/extract` - Extract transcript (requires login)
- `POST /api/summarize` - Generate AI summary (requires login)
- `POST /api/ask` - Q&A with transcript (requires login)
- `GET /api/test-llm` - Test LLM configuration
- `GET /health` - Health check

## 🔧 Configuration Options

### LLM Providers
Currently supports:
- **OpenAI** (GPT-4, GPT-3.5-turbo, etc.)

Set in `.env`:
```env
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
```

## 🔒 Security Features

1. **Password Security**
   - Passwords are hashed using Werkzeug's `generate_password_hash`
   - Uses PBKDF2-SHA256 by default
   - Salted hashes prevent rainbow table attacks

2. **Session Management**
   - Flask sessions with secure secret key
   - Session-based authentication
   - Automatic session expiry

3. **Input Validation**
   - Username: min 3 characters
   - Email: format validation
   - Password: min 6 characters
   - XSS protection via Flask templates

4. **Route Protection**
   - `@login_required` decorator
   - Redirects to login if not authenticated
   - Preserves intended destination

## 📝 Usage Example

### 1. Register a New Account
```
1. Go to http://localhost:5000/register-page
2. Fill in the form:
   - Username: johndoe
   - Email: john@example.com
   - Password: securepass123
   - Confirm Password: securepass123
3. Click "Create Account"
```

### 2. Extract a Transcript
```
1. Login with your credentials
2. Paste YouTube URL (e.g., https://www.youtube.com/watch?v=VIDEO_ID)
3. Click "Extract Transcript"
4. View transcript, summary, or ask questions
5. Check your profile for history
```

### 3. View Your History
```
1. Click on your username or "Profile"
2. See all previously extracted transcripts
3. Click on video URLs to revisit videos
```

## 🐛 Troubleshooting

### Database Issues
If you encounter database errors:
```bash
# Delete existing database and restart
rm users.db
python app_with_auth.py
```

### Authentication Issues
- Ensure SECRET_KEY is set in .env
- Check that cookies are enabled in browser
- Clear browser cache and cookies

### LLM API Issues
- Verify OPENAI_API_KEY is valid
- Check API quota and billing
- Test with `/api/test-llm` endpoint

## 🚀 Deployment Tips

### Production Considerations
1. **Change SECRET_KEY**: Generate a strong random key
2. **Use PostgreSQL**: Replace SQLite with PostgreSQL for production
3. **Enable HTTPS**: Use SSL/TLS certificates
4. **Set DEBUG=False**: Disable debug mode
5. **Use Gunicorn**: Replace Flask dev server
6. **Add Rate Limiting**: Prevent abuse
7. **Regular Backups**: Backup user database

### Environment Variables for Production
```env
FLASK_ENV=production
SECRET_KEY=<strong-random-key>
DATABASE_URL=postgresql://user:pass@host/db
OPENAI_API_KEY=<your-key>
```

## 📄 License

MIT License - Feel free to use and modify!

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## 📧 Support

For issues and questions, please open an issue on GitHub.

---

**Note**: This is a demonstration application. For production use, consider additional security measures like:
- Email verification
- Password reset functionality
- Two-factor authentication (2FA)
- Rate limiting
- CAPTCHA for registration
- More robust session management
- Database migration tools (Alembic)

from flask import Flask, request, jsonify, render_template_string, session
from youtube_transcript_api import YouTubeTranscriptApi, NoTranscriptFound, TranscriptsDisabled
from deep_translator import GoogleTranslator, MyMemoryTranslator
from langdetect import detect, LangDetectException
import re
import os
from datetime import datetime
import traceback
import requests
import json
from functools import lru_cache
from dotenv import load_dotenv

import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# Load environment variables from .env file
load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY')


# Store transcripts in memory for Q&A (in production, use a database)
transcript_store = {}

# OpenAI Configuration from environment variables
LLM_PROVIDER = os.getenv('LLM_PROVIDER', 'openai') 
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
OPENAI_MODEL = os.getenv('OPENAI_MODEL')

# HTML Template
HTML_TEMPLATE = r"""
<!DOCTYPE html>
<html>
<head>
    <title>YouTube Transcript Extractor</title>
    <style>
        body {
            font-family: Arial, sans-serif;
            max-width: 1200px;
            margin: 50px auto;
            padding: 20px;
            background-color: #f5f5f5;
        }
        .container {
            background: white;
            padding: 30px;
            border-radius: 10px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }
        h1 {
            color: #FF0000;
            text-align: center;
        }
        input[type="text"], textarea {
            width: 100%;
            padding: 12px;
            margin: 10px 0;
            border: 2px solid #ddd;
            border-radius: 5px;
            box-sizing: border-box;
            font-size: 16px;
        }
        textarea {
            resize: vertical;
            min-height: 100px;
        }
        button {
            background-color: #FF0000;
            color: white;
            padding: 12px 30px;
            border: none;
            border-radius: 5px;
            cursor: pointer;
            font-size: 16px;
            width: 100%;
            margin-top: 10px;
        }
        button:hover {
            background-color: #cc0000;
        }
        .secondary-btn {
            background-color: #4CAF50;
        }
        .secondary-btn:hover {
            background-color: #45a049;
        }
        .result {
            margin-top: 20px;
            padding: 15px;
            background-color: #f9f9f9;
            border-left: 4px solid #FF0000;
            border-radius: 5px;
            display: none;
        }
        .error {
            color: #d32f2f;
            border-left-color: #d32f2f;
        }
        .success {
            color: #388e3c;
            border-left-color: #388e3c;
        }
        .loading {
            text-align: center;
            display: none;
        }
        .info {
            background-color: #e3f2fd;
            padding: 10px;
            border-radius: 5px;
            margin: 10px 0;
        }
        .translation-score {
            font-weight: bold;
            color: #1976d2;
        }
        .summary-section, .qa-section {
            margin-top: 30px;
            padding: 20px;
            background-color: #f0f7ff;
            border-radius: 10px;
            display: none;
        }
        .summary-content {
            background: white;
            padding: 15px;
            border-radius: 5px;
            margin-top: 10px;
            line-height: 1.6;
        }
        .summary-content ul {
            padding-left: 20px;
        }
        .summary-content li {
            margin: 8px 0;
        }
        .qa-history {
            max-height: 400px;
            overflow-y: auto;
            background: white;
            padding: 15px;
            border-radius: 5px;
            margin-bottom: 15px;
        }
        .qa-item {
            margin-bottom: 20px;
            padding-bottom: 15px;
            border-bottom: 1px solid #eee;
        }
        .question {
            font-weight: bold;
            color: #FF0000;
            margin-bottom: 8px;
        }
        .answer {
            color: #333;
            padding-left: 15px;
        }
        .tab-buttons {
            display: flex;
            gap: 10px;
            margin-top: 15px;
        }
        .tab-buttons button {
            flex: 1;
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>📹 YouTube Transcript Extractor & AI Analyzer</h1>
        <p style="text-align: center; color: #666;">Extract, translate, summarize, and ask questions about YouTube video transcripts</p>
        
        <form id="transcriptForm">
            <input type="text" id="videoUrl" placeholder="Enter YouTube URL (e.g., https://www.youtube.com/watch?v=VIDEO_ID)" required>
            <button type="submit">Extract Transcript</button>
        </form>
        
        <div class="loading" id="loading">
            <p>Processing... Please wait ⏳</p>
        </div>
        
        <div class="result" id="result"></div>
        
        <!-- Summary Section -->
        <div class="summary-section" id="summarySection">
            <h2>📝 AI Summary</h2>
            <div class="loading" id="summaryLoading">Generating summary...</div>
            <div class="summary-content" id="summaryContent"></div>
        </div>
        
        <!-- Q&A Section -->
        <div class="qa-section" id="qaSection">
            <h2>💬 Ask Questions</h2>
            <div class="qa-history" id="qaHistory">
                <p style="color: #999; text-align: center;">No questions yet. Ask something about the transcript!</p>
            </div>
            <form id="qaForm">
                <textarea id="questionInput" placeholder="Ask a question about the video content..." rows="3"></textarea>
                <button type="submit" class="secondary-btn">Ask Question</button>
            </form>
            <div class="loading" id="qaLoading">Getting answer...</div>
        </div>
    </div>

    <script>
        let currentVideoId = null;
        let currentTranscript = null;

        document.getElementById('transcriptForm').addEventListener('submit', async (e) => {
            e.preventDefault();
            
            const videoUrl = document.getElementById('videoUrl').value;
            const resultDiv = document.getElementById('result');
            const loadingDiv = document.getElementById('loading');
            const summarySection = document.getElementById('summarySection');
            const qaSection = document.getElementById('qaSection');
            
            loadingDiv.style.display = 'block';
            resultDiv.style.display = 'none';
            summarySection.style.display = 'none';
            qaSection.style.display = 'none';
            
            try {
                const response = await fetch('/api/extract', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({ video_url: videoUrl })
                });
                
                const data = await response.json();
                loadingDiv.style.display = 'none';
                resultDiv.style.display = 'block';
                
                if (data.success) {
                    currentVideoId = data.video_id;
                    currentTranscript = data.transcript;
                    
                    resultDiv.className = 'result success';
                    let html = `<h3>✅ Success!</h3>`;
                    html += `<div class="info"><strong>Video ID:</strong> ${data.video_id}</div>`;
                    html += `<div class="info"><strong>Original Language:</strong> ${data.original_language}</div>`;
                    html += `<div class="info"><strong>File Saved:</strong> ${data.filename}</div>`;
                    
                    if (data.was_translated) {
                        html += `<div class="info"><strong>Translation:</strong> Yes<br>`;
                        html += `<span class="translation-score">Confidence Score: ${data.translation_confidence}/10</span>`;
                        if (data.translator_used) {
                            html += `<br><strong>Translator:</strong> ${data.translator_used}`;
                        }
                        html += `</div>`;
                    } else {
                        html += `<div class="info"><strong>Translation:</strong> Not needed (already in English)</div>`;
                    }
                    
                    html += `<p><strong>Transcript Preview:</strong></p>`;
                    html += `<div style="max-height: 300px; overflow-y: auto; background: white; padding: 10px; border: 1px solid #ddd; border-radius: 5px;">`;
                    html += data.transcript.substring(0, 1000);
                    if (data.transcript.length > 1000) html += '...';
                    html += `</div>`;
                    
                    html += `<div class="tab-buttons">`;
                    html += `<button type="button" onclick="generateSummary()" class="secondary-btn">Generate AI Summary</button>`;
                    html += `<button type="button" onclick="showQA()" class="secondary-btn">Ask Questions</button>`;
                    html += `</div>`;
                    
                    resultDiv.innerHTML = html;
                } else {
                    resultDiv.className = 'result error';
                    resultDiv.innerHTML = `<h3>❌ Error</h3><p>${data.error}</p>`;
                }
            } catch (error) {
                loadingDiv.style.display = 'none';
                resultDiv.style.display = 'block';
                resultDiv.className = 'result error';
                resultDiv.innerHTML = `<h3>❌ Error</h3><p>Failed to process request: ${error.message}</p>`;
            }
        });

        async function generateSummary() {
            const summarySection = document.getElementById('summarySection');
            const summaryLoading = document.getElementById('summaryLoading');
            const summaryContent = document.getElementById('summaryContent');
            
            summarySection.style.display = 'block';
            summaryLoading.style.display = 'block';
            summaryContent.innerHTML = '';
            
            console.log('Generating summary for video:', currentVideoId);
            console.log('Transcript length:', currentTranscript.length);
            
            try {
                const response = await fetch('/api/summarize', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({ 
                        video_id: currentVideoId,
                        transcript: currentTranscript 
                    })
                });
                
                console.log('Summary response status:', response.status);
                const data = await response.json();
                console.log('Summary data:', data);
                
                summaryLoading.style.display = 'none';
                
                if (data.success) {
                    // Convert newlines to HTML breaks and format markdown
                    let formattedSummary = data.summary;
                    
                    // Convert **bold** to HTML
                    formattedSummary = formattedSummary.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
                    
                    // Convert newlines to breaks
                    formattedSummary = formattedSummary.replace(/\n/g, '<br>');
                    
                    summaryContent.innerHTML = formattedSummary;
                    console.log('Summary displayed successfully');
                } else {
                    summaryContent.innerHTML = `<p style="color: #d32f2f;"><strong>Error:</strong> ${data.error}</p>`;
                    console.error('Summary error:', data.error);
                }
            } catch (error) {
                summaryLoading.style.display = 'none';
                summaryContent.innerHTML = `<p style="color: #d32f2f;"><strong>Error:</strong> ${error.message}</p>`;
                console.error('Summary fetch error:', error);
            }
        }

        function showQA() {
            const qaSection = document.getElementById('qaSection');
            qaSection.style.display = 'block';
            qaSection.scrollIntoView({ behavior: 'smooth' });
        }

        document.getElementById('qaForm').addEventListener('submit', async (e) => {
            e.preventDefault();
            
            const questionInput = document.getElementById('questionInput');
            const question = questionInput.value.trim();
            
            if (!question || !currentVideoId) {
                alert('Please enter a question');
                return;
            }
            
            console.log('Asking question:', question);
            
            const qaLoading = document.getElementById('qaLoading');
            const qaHistory = document.getElementById('qaHistory');
            
            qaLoading.style.display = 'block';
            
            try {
                const response = await fetch('/api/ask', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({ 
                        video_id: currentVideoId,
                        transcript: currentTranscript,
                        question: question 
                    })
                });
                
                console.log('Q&A response status:', response.status);
                const data = await response.json();
                console.log('Q&A data:', data);
                
                qaLoading.style.display = 'none';
                
                if (data.success) {
                    // Clear placeholder if first question
                    if (qaHistory.children.length === 1 && qaHistory.children[0].tagName === 'P') {
                        qaHistory.innerHTML = '';
                    }
                    
                    const qaItem = document.createElement('div');
                    qaItem.className = 'qa-item';
                    qaItem.innerHTML = `
                        <div class="question">Q: ${escapeHtml(question)}</div>
                        <div class="answer">A: ${escapeHtml(data.answer)}</div>
                    `;
                    qaHistory.appendChild(qaItem);
                    qaHistory.scrollTop = qaHistory.scrollHeight;
                    
                    questionInput.value = '';
                    console.log('Answer displayed successfully');
                } else {
                    alert('Error: ' + data.error);
                    console.error('Q&A error:', data.error);
                }
            } catch (error) {
                qaLoading.style.display = 'none';
                alert('Error: ' + error.message);
                console.error('Q&A fetch error:', error);
            }
        });

        function escapeHtml(text) {
            const div = document.createElement('div');
            div.textContent = text;
            return div.innerHTML;
        }
    </script>
</body>
</html>
"""

def extract_video_id(url):
    """Extract video ID from YouTube URL"""
    patterns = [
        r'(?:youtube\.com\/watch\?v=|youtu\.be\/)([^&\n?#]+)',
        r'youtube\.com\/embed\/([^&\n?#]+)',
        r'youtube\.com\/v\/([^&\n?#]+)'
    ]
    
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    return None

def get_language_name(lang_code):
    """Convert language code to full language name"""
    language_names = {
        'en': 'English',
        'hi': 'Hindi',
        'ta': 'Tamil',
        'te': 'Telugu',
        'bn': 'Bengali',
        'mr': 'Marathi',
        'gu': 'Gujarati',
        'kn': 'Kannada',
        'ml': 'Malayalam',
        'pa': 'Punjabi',
        'or': 'Odia',
        'ur': 'Urdu',
        'as': 'Assamese',
        'es': 'Spanish',
        'fr': 'French',
        'de': 'German',
        'it': 'Italian',
        'pt': 'Portuguese',
        'ru': 'Russian',
        'ja': 'Japanese',
        'ko': 'Korean',
        'zh': 'Chinese',
        'zh-cn': 'Chinese (Simplified)',
        'zh-tw': 'Chinese (Traditional)',
        'ar': 'Arabic',
        'nl': 'Dutch',
        'pl': 'Polish',
        'tr': 'Turkish',
        'vi': 'Vietnamese',
        'th': 'Thai',
        'id': 'Indonesian',
        'ms': 'Malay',
        'fil': 'Filipino',
        'sv': 'Swedish',
        'no': 'Norwegian',
        'da': 'Danish',
        'fi': 'Finnish',
        'el': 'Greek',
        'he': 'Hebrew',
        'cs': 'Czech',
        'ro': 'Romanian',
        'hu': 'Hungarian',
        'uk': 'Ukrainian',
        'bg': 'Bulgarian',
        'sr': 'Serbian',
        'hr': 'Croatian',
        'sk': 'Slovak',
        'sl': 'Slovenian',
        'lt': 'Lithuanian',
        'lv': 'Latvian',
        'et': 'Estonian',
        'fa': 'Persian',
        'sw': 'Swahili',
        'af': 'Afrikaans',
        'sq': 'Albanian',
        'am': 'Amharic',
        'hy': 'Armenian',
        'az': 'Azerbaijani',
        'eu': 'Basque',
        'be': 'Belarusian',
        'bs': 'Bosnian',
        'ca': 'Catalan',
        'ceb': 'Cebuano',
        'ny': 'Chichewa',
        'co': 'Corsican',
        'eo': 'Esperanto',
        'tl': 'Filipino',
        'fy': 'Frisian',
        'gl': 'Galician',
        'ka': 'Georgian',
        'ht': 'Haitian Creole',
        'ha': 'Hausa',
        'haw': 'Hawaiian',
        'hmn': 'Hmong',
        'is': 'Icelandic',
        'ig': 'Igbo',
        'ga': 'Irish',
        'jw': 'Javanese',
        'kk': 'Kazakh',
        'km': 'Khmer',
        'ku': 'Kurdish',
        'ky': 'Kyrgyz',
        'lo': 'Lao',
        'la': 'Latin',
        'lb': 'Luxembourgish',
        'mk': 'Macedonian',
        'mg': 'Malagasy',
        'mt': 'Maltese',
        'mi': 'Maori',
        'mn': 'Mongolian',
        'my': 'Myanmar (Burmese)',
        'ne': 'Nepali',
        'ps': 'Pashto',
        'fa': 'Persian',
        'sm': 'Samoan',
        'gd': 'Scots Gaelic',
        'st': 'Sesotho',
        'sn': 'Shona',
        'sd': 'Sindhi',
        'si': 'Sinhala',
        'so': 'Somali',
        'su': 'Sundanese',
        'tg': 'Tajik',
        'tt': 'Tatar',
        'tk': 'Turkmen',
        'ug': 'Uyghur',
        'uz': 'Uzbek',
        'cy': 'Welsh',
        'xh': 'Xhosa',
        'yi': 'Yiddish',
        'yo': 'Yoruba',
        'zu': 'Zulu'
    }
    return language_names.get(lang_code.lower(), lang_code.upper())

def calculate_translation_confidence(original_lang, text_length):
    """Calculate translation confidence score (0-10)"""
    confidence_map = {
        'es': 9, 'fr': 9, 'de': 9, 'it': 9, 'pt': 9,
        'nl': 8, 'pl': 8, 'ru': 7, 'ja': 7, 'ko': 7,
        'zh-cn': 7, 'zh': 7, 'ar': 6, 'hi': 6, 'ta': 8
    }
    
    base_score = confidence_map.get(original_lang, 5)
    if text_length > 10000:
        base_score = max(base_score - 1, 1)
    
    return base_score

def translate_text_with_fallbacks(text, source_lang, target_lang='en'):
    """
    Try multiple translation services with fallbacks
    Returns: (translated_text, translator_used, success)
    """
    
    # Map language codes for MyMemoryTranslator compatibility
    mymemory_lang_map = {
        'hi': 'hindi',
        'ta': 'tamil india',
        'te': 'telugu',
        'bn': 'bengali',
        'mr': 'marathi',
        'gu': 'gujarati',
        'kn': 'kannada',
        'ml': 'malayalam',
        'pa': 'punjabi',
        'or': 'odia',
        'es': 'spanish',
        'fr': 'french',
        'de': 'german',
        'it': 'italian',
        'pt': 'portuguese',
        'ru': 'russian',
        'ja': 'japanese',
        'ko': 'korean',
        'zh': 'chinese simplified',
        'ar': 'arabic',
        'en': 'english'
    }
    
    # Method 1: Try GoogleTranslator
    try:
        print(f"  📡 Method 1: Trying GoogleTranslator...")
        translator = GoogleTranslator(source=source_lang, target=target_lang)
        translated = translator.translate(text)
        if translated and len(translated) > 10:
            print(f"  ✅ GoogleTranslator succeeded!")
            return translated, "GoogleTranslator", True
    except Exception as e:
        print(f"  ❌ GoogleTranslator failed: {str(e)[:100]}")
    
    # Method 2: Try direct Google Translate URL (moved up as it's more reliable)
    try:
        print(f"  📡 Method 2: Trying direct Google Translate URL...")
        url = "https://translate.googleapis.com/translate_a/single"
        
        # Ensure text is properly encoded and not too long
        text_to_translate = text[:4500] if len(text) > 4500 else text
        
        params = {
            'client': 'gtx',
            'sl': source_lang,
            'tl': target_lang,
            'dt': 't',
            'q': text_to_translate
        }
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Content-Type': 'application/x-www-form-urlencoded'
        }
        print(f"    Text length: {len(text_to_translate)}")
        response = requests.post(url, data=params, headers=headers, timeout=15)
        print(f"    Response status: {response.status_code}")
        
        if response.status_code == 200:
            result = response.json()
            print(f"    Got response, processing...")
            if result and len(result) > 0 and len(result[0]) > 0:
                translated = ''.join([item[0] for item in result[0] if item[0]])
                print(f"    Translated length: {len(translated)}")
                if translated and len(translated) > 10:
                    print(f"  ✅ Direct Google Translate succeeded!")
                    return translated, "DirectGoogleAPI", True
        else:
            print(f"    HTTP error: {response.status_code}")
            print(f"    Response: {response.text[:200]}")
    except Exception as e:
        print(f"  ❌ Direct Google Translate failed: {type(e).__name__}: {str(e)[:200]}")
    
    # Method 3: Try MyMemoryTranslator (with language mapping)
    try:
        print(f"  📡 Method 3: Trying MyMemoryTranslator...")
        # Convert language code to MyMemory format
        source_mapped = mymemory_lang_map.get(source_lang, source_lang)
        target_mapped = mymemory_lang_map.get(target_lang, target_lang)
        print(f"    Mapped: {source_lang} -> {source_mapped}")
        
        translator = MyMemoryTranslator(source=source_mapped, target=target_mapped)
        translated = translator.translate(text)
        if translated and len(translated) > 10:
            print(f"  ✅ MyMemoryTranslator succeeded!")
            return translated, "MyMemoryTranslator", True
    except Exception as e:
        print(f"  ❌ MyMemoryTranslator failed: {str(e)[:100]}")
    
    # Method 4: Try LibreTranslate
    try:
        print(f"  📡 Method 4: Trying LibreTranslate...")
        url = "https://libretranslate.com/translate"
        payload = {
            'q': text,
            'source': source_lang,
            'target': target_lang,
            'format': 'text'
        }
        headers = {'Content-Type': 'application/json'}
        print(f"    Making request to: {url}")
        print(f"    Payload: source={source_lang}, target={target_lang}, text_length={len(text)}")
        response = requests.post(url, json=payload, headers=headers, timeout=15)
        print(f"    Response status: {response.status_code}")
        
        if response.status_code == 200:
            result = response.json()
            print(f"    Response: {str(result)[:200]}")
            translated = result.get('translatedText', '')
            print(f"    Translated length: {len(translated)}")
            if translated and len(translated) > 10:
                print(f"  ✅ LibreTranslate succeeded!")
                return translated, "LibreTranslate", True
            else:
                print(f"    Translation too short or empty")
        else:
            print(f"    HTTP error: {response.status_code}, Response: {response.text[:200]}")
    except Exception as e:
        print(f"  ❌ LibreTranslate failed: {type(e).__name__}: {str(e)[:200]}")
        print(f"    Full error: {traceback.format_exc()[:300]}")
    
    print(f"  ⛔ All 4 translation methods failed!")
    return None, None, False

def save_transcript(video_id, transcript, original_lang, was_translated, confidence, translator_used=None):
    """Save transcript to a file"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"transcript_{video_id}_{timestamp}.txt"
    
    os.makedirs('transcripts', exist_ok=True)
    filepath = os.path.join('transcripts', filename)
    
    lang_full_name = get_language_name(original_lang)
    
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(f"YouTube Video ID: {video_id}\n")
        f.write(f"Original Language: {lang_full_name} ({original_lang})\n")
        f.write(f"Translated: {'Yes' if was_translated else 'No'}\n")
        if was_translated:
            f.write(f"Translation Confidence: {confidence}/10\n")
            if translator_used:
                f.write(f"Translator Used: {translator_used}\n")
        f.write(f"Timestamp: {timestamp}\n")
        f.write("="*80 + "\n\n")
        f.write(transcript)
    
    return filename

def get_youtube_transcript(video_id):
    """
    Get transcript - compatible with both old and new versions of youtube-transcript-api
    Returns: (plain_text_transcript, language_code, needs_translation)
    """
    try:
        # Check which methods are available
        has_static_methods = hasattr(YouTubeTranscriptApi, 'get_transcript')
        
        if has_static_methods:
            # NEW API (version 0.5.0+)
            print("Using new API methods...")
            
            # Method 1: Try English first
            try:
                print("Attempting to fetch English transcript...")
                transcript_list = YouTubeTranscriptApi.get_transcript(video_id, languages=['en'])
                print(f"✓ Successfully fetched English transcript ({len(transcript_list)} segments)")
                
                # IMPORTANT: Extract text from each segment
                if isinstance(transcript_list, list):
                    plain_text = ' '.join([
                        entry['text'] if isinstance(entry, dict) 
                        else getattr(entry, 'text', str(entry)) 
                        for entry in transcript_list
                    ])
                else:
                    # Handle FetchedTranscript object
                    if hasattr(transcript_list, 'snippets'):
                        plain_text = ' '.join([snippet.text for snippet in transcript_list.snippets])
                    else:
                        plain_text = str(transcript_list)
                
                print(f"Extracted {len(plain_text)} characters of text")
                return plain_text, 'en', False
            except Exception as e:
                print(f"English fetch failed: {e}")
            
            # Method 2: Try any language
            try:
                print("Attempting to fetch transcript in any language...")
                transcript_list = YouTubeTranscriptApi.get_transcript(video_id)
                print(f"✓ Successfully fetched transcript")
                
                # Extract text properly
                if isinstance(transcript_list, list):
                    plain_text = ' '.join([
                        entry['text'] if isinstance(entry, dict) 
                        else getattr(entry, 'text', str(entry)) 
                        for entry in transcript_list
                    ])
                else:
                    # Handle FetchedTranscript object
                    if hasattr(transcript_list, 'snippets'):
                        plain_text = ' '.join([snippet.text for snippet in transcript_list.snippets])
                    else:
                        plain_text = str(transcript_list)
                
                print(f"Extracted {len(plain_text)} characters of text")
                
                try:
                    detected_lang = detect(plain_text[:1000])
                    print(f"Detected language: {detected_lang}")
                    needs_translation = (detected_lang != 'en')
                except:
                    detected_lang = 'unknown'
                    needs_translation = True
                
                return plain_text, detected_lang, needs_translation
            except Exception as e:
                print(f"Any language fetch failed: {e}")
            
            # Method 3: List transcripts
            try:
                print("Listing all available transcripts...")
                transcript_list_obj = YouTubeTranscriptApi.list_transcripts(video_id)
                
                try:
                    transcript = transcript_list_obj.find_transcript(['en'])
                    transcript_data = transcript.fetch()
                    print(f"✓ Found English transcript")
                    
                    # Extract text from FetchedTranscript
                    if hasattr(transcript_data, 'snippets'):
                        plain_text = ' '.join([snippet.text for snippet in transcript_data.snippets])
                    elif isinstance(transcript_data, list):
                        plain_text = ' '.join([
                            entry['text'] if isinstance(entry, dict) 
                            else getattr(entry, 'text', str(entry)) 
                            for entry in transcript_data
                        ])
                    else:
                        plain_text = str(transcript_data)
                    
                    print(f"Extracted {len(plain_text)} characters of text")
                    return plain_text, 'en', False
                except:
                    pass
                
                for transcript in transcript_list_obj:
                    try:
                        transcript_data = transcript.fetch()
                        lang_code = transcript.language_code
                        print(f"✓ Using transcript in language: {lang_code}")
                        
                        # Extract text from FetchedTranscript
                        if hasattr(transcript_data, 'snippets'):
                            plain_text = ' '.join([snippet.text for snippet in transcript_data.snippets])
                        elif isinstance(transcript_data, list):
                            plain_text = ' '.join([
                                entry['text'] if isinstance(entry, dict) 
                                else getattr(entry, 'text', str(entry)) 
                                for entry in transcript_data
                            ])
                        else:
                            plain_text = str(transcript_data)
                        
                        print(f"Extracted {len(plain_text)} characters of text")
                        needs_translation = (lang_code != 'en')
                        return plain_text, lang_code, needs_translation
                    except Exception as e:
                        print(f"Failed to process transcript: {e}")
                        continue
            except Exception as e:
                print(f"List transcripts failed: {e}")
        
        else:
            # OLD API (version < 0.5.0) - Use instance methods
            print("Using old API methods (instance-based)...")
            
            try:
                # Try direct retrieval with language preference
                transcript_list = YouTubeTranscriptApi().list(video_id)
                
                # Look for English transcript first
                english_transcript = None
                fallback_transcript = None
                
                for transcript in transcript_list:
                    lang = getattr(transcript, 'language_code', getattr(transcript, 'language', ''))
                    print(f"Found transcript in language: {lang}")
                    
                    if lang == 'en':
                        english_transcript = transcript
                        break
                    elif fallback_transcript is None:
                        fallback_transcript = transcript
                
                # Use English if available, otherwise use first available
                selected_transcript = english_transcript or fallback_transcript
                
                if selected_transcript:
                    # Fetch the transcript data
                    if hasattr(selected_transcript, 'fetch'):
                        transcript_data = selected_transcript.fetch()
                    else:
                        transcript_data = selected_transcript
                    
                    lang_code = getattr(selected_transcript, 'language_code', 
                                      getattr(selected_transcript, 'language', 'unknown'))
                    
                    # Extract text - handle FetchedTranscript object
                    if hasattr(transcript_data, 'snippets'):
                        plain_text = ' '.join([snippet.text for snippet in transcript_data.snippets])
                    elif isinstance(transcript_data, list):
                        plain_text = ' '.join([
                            entry.get('text', str(entry)) if isinstance(entry, dict) 
                            else getattr(entry, 'text', str(entry)) 
                            for entry in transcript_data
                        ])
                    else:
                        plain_text = str(transcript_data)
                    
                    print(f"✓ Successfully fetched transcript in {lang_code} ({len(plain_text)} chars)")
                    needs_translation = (lang_code != 'en')
                    return plain_text, lang_code, needs_translation
                    
            except Exception as e:
                print(f"Old API method failed: {e}")
                print(f"Traceback: {traceback.format_exc()}")
        
        raise Exception("No transcript available for this video")
            
    except Exception as e:
        print(f"✗ All transcript fetch methods failed: {e}")
        print(f"Traceback: {traceback.format_exc()}")
        raise

@app.route('/')
def home():
    """Render the web interface"""
    return render_template_string(HTML_TEMPLATE)

@app.route('/api/extract', methods=['POST'])
def extract_transcript():
    """API endpoint to extract and translate transcript"""
    try:
        data = request.get_json()
        video_url = data.get('video_url', '')
        
        if not video_url:
            return jsonify({
                'success': False,
                'error': 'No video URL provided'
            }), 400
        
        # Extract video ID
        video_id = extract_video_id(video_url)
        if not video_id:
            return jsonify({
                'success': False,
                'error': 'Invalid YouTube URL. Please provide a valid YouTube video link.'
            }), 400
        
        print(f"\n{'='*60}")
        print(f"Processing video ID: {video_id}")
        print(f"{'='*60}")
        
        # Get transcript
        try:
            full_transcript, detected_lang, needs_translation = get_youtube_transcript(video_id)
            
            if not full_transcript:
                return jsonify({
                    'success': False,
                    'error': 'No transcript available for this video. The video may not have captions or subtitles.'
                }), 404
            
            print(f"Transcript length: {len(full_transcript)} characters")
            print(f"Preview: {full_transcript[:200]}...")
            
            # If language was unknown, try to detect it again from full text
            if detected_lang == 'unknown' or needs_translation:
                try:
                    detected_lang = detect(full_transcript[:2000])
                    print(f"Detected language: {detected_lang}")
                    needs_translation = (detected_lang != 'en')
                except LangDetectException as e:
                    print(f"Language detection failed: {e}")
                    if detected_lang == 'unknown':
                        detected_lang = 'unknown'
            
            was_translated = False
            translation_confidence = 10
            translator_used = None
            
            # Translate if needed
            if needs_translation and detected_lang != 'en' and detected_lang != 'unknown':
                print(f"🔄 Translation from {detected_lang} to English...")
                try:
                    max_chunk_size = 4500
                    chunks = [full_transcript[i:i+max_chunk_size] 
                             for i in range(0, len(full_transcript), max_chunk_size)]
                    
                    print(f"📦 Split into {len(chunks)} chunks")
                    translated_chunks = []
                    successful_translations = 0
                    
                    for idx, chunk in enumerate(chunks):
                        if chunk.strip():
                            print(f"\n📝 Chunk {idx+1}/{len(chunks)}")
                            translated, method_used, success = translate_text_with_fallbacks(
                                chunk, detected_lang, 'en'
                            )
                            
                            if success and translated:
                                translated_chunks.append(translated)
                                if translator_used is None:
                                    translator_used = method_used
                                successful_translations += 1
                                print(f"  ✅ Success using {method_used}!")
                            else:
                                print(f"  ⛔ Failed, keeping original")
                                translated_chunks.append(chunk)
                    
                    if successful_translations > 0:
                        full_transcript = ' '.join(translated_chunks)
                        was_translated = (successful_translations == len(chunks))
                        translation_confidence = calculate_translation_confidence(
                            detected_lang, len(full_transcript)
                        )
                        print(f"\n✅ Translation complete! {successful_translations}/{len(chunks)} chunks")
                        print(f"Translator used: {translator_used}")
                    else:
                        print(f"\n❌ No chunks translated")
                        was_translated = False
                    
                except Exception as trans_error:
                    print(f"❌ Translation error: {trans_error}")
                    print(traceback.format_exc())
                    was_translated = False
                    translation_confidence = 0
            else:
                print("✓ No translation needed")
            
            # Save to file
            filename = save_transcript(
                video_id, 
                full_transcript, 
                detected_lang,
                was_translated,
                translation_confidence,
                translator_used
            )
            print(f"✓ Transcript saved to: {filename}")
            print(f"{'='*60}\n")
            
            # Get full language name for response
            lang_full_name = get_language_name(detected_lang)
            
            return jsonify({
                'success': True,
                'video_id': video_id,
                'transcript': full_transcript,
                'original_language': lang_full_name,
                'original_language_code': detected_lang,
                'was_translated': was_translated,
                'translation_confidence': translation_confidence,
                'translator_used': translator_used,
                'filename': filename
            })
            
        except TranscriptsDisabled:
            print("✗ Transcripts are disabled for this video")
            return jsonify({
                'success': False,
                'error': 'Transcripts are disabled for this video. The video owner has not enabled subtitles/captions.'
            }), 404
            
        except NoTranscriptFound:
            print("✗ No transcript found for this video")
            return jsonify({
                'success': False,
                'error': 'No transcript available for this video. The video may not have captions or subtitles.'
            }), 404
            
        except Exception as e:
            error_msg = str(e).lower()
            print(f"✗ Error: {e}")
            print(f"Traceback: {traceback.format_exc()}")
            
            # Check for specific error types
            if 'disabled' in error_msg:
                return jsonify({
                    'success': False,
                    'error': 'Transcripts are disabled for this video. The video owner has not enabled subtitles/captions.'
                }), 404
            elif 'no transcript' in error_msg or 'not available' in error_msg:
                return jsonify({
                    'success': False,
                    'error': 'No transcript available for this video. The video may not have captions or subtitles.'
                }), 404
            elif 'unavailable' in error_msg:
                return jsonify({
                    'success': False,
                    'error': 'This video is unavailable or does not exist.'
                }), 404
            else:
                return jsonify({
                    'success': False,
                    'error': f'Failed to extract transcript: {str(e)}'
                }), 500
            
    except Exception as e:
        print(f"✗ General error: {traceback.format_exc()}")
        return jsonify({
            'success': False,
            'error': f'An unexpected error occurred: {str(e)}'
        }), 500

def call_llm_api(prompt, system_message="You are a helpful assistant.", max_tokens=2000):
    """
    Call LLM API based on LLM_PROVIDER environment variable
    Supports: OpenAI, Anthropic Claude, Ollama (local)
    """
    
    print(f"Using LLM Provider: {LLM_PROVIDER}")  # pyright: ignore[reportUndefinedVariable]
    
    # OpenAI API
    if LLM_PROVIDER == 'openai':  # pyright: ignore[reportUndefinedVariable]
        if not OPENAI_API_KEY:
            return "Error: OPENAI_API_KEY not set in .env file. Please add your OpenAI API key."
        
        if OPENAI_API_KEY == 'your-openai-api-key-here':
            return "Error: Please replace 'your-openai-api-key-here' with your actual OpenAI API key in the .env file"
        
        try:
            print(f"Calling OpenAI API with model: {OPENAI_MODEL}")
            print(f"Prompt length: {len(prompt)} characters")
            
            response = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {OPENAI_API_KEY}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": OPENAI_MODEL,
                    "messages": [
                        {"role": "system", "content": system_message},
                        {"role": "user", "content": prompt}
                    ],
                    "temperature": 0.7,
                    "max_tokens": max_tokens
                },
                timeout=90
            )
            
            print(f"OpenAI Response Status: {response.status_code}")
            
            if response.status_code == 200:
                result = response.json()['choices'][0]['message']['content']
                print(f"✅ OpenAI response received: {len(result)} characters")
                return result
            elif response.status_code == 401:
                return "Error: Invalid OpenAI API key. Please check your OPENAI_API_KEY in the .env file"
            elif response.status_code == 429:
                return "Error: OpenAI rate limit exceeded. Please wait a moment and try again, or upgrade your OpenAI plan"
            elif response.status_code == 400:
                error_detail = response.json().get('error', {}).get('message', 'Bad request')
                return f"Error: OpenAI API error - {error_detail}"
            else:
                return f"OpenAI Error: {response.status_code} - {response.text[:200]}"
        except requests.exceptions.Timeout:
            return "Error: Request to OpenAI timed out. Please try again."
        except requests.exceptions.ConnectionError:
            return "Error: Cannot connect to OpenAI API. Please check your internet connection."
        except Exception as e:
            return f"Error calling OpenAI: {str(e)}"
    
    
    else:
        return f"Error: Unknown LLM_PROVIDER '{LLM_PROVIDER}'. Please set to 'openai', 'anthropic', or 'ollama' in .env file"  # pyright: ignore[reportUndefinedVariable]

def generate_summary(transcript, video_id):
    """Generate AI summary of the transcript"""
    
    print(f"\n{'='*60}")
    print(f"SUMMARY GENERATION START")
    print(f"{'='*60}")
    print(f"Video ID: {video_id}")
    print(f"Transcript length: {len(transcript)} characters")
    
    # Truncate if too long (adjust based on your LLM's context window)
    max_length = 12000  # Reduced for better reliability
    if len(transcript) > max_length:
        print(f"⚠️ Transcript too long, truncating to {max_length} chars")
        transcript = transcript[:max_length] + "... (truncated for analysis)"
    
    prompt = f"""Please analyze this YouTube video transcript and provide a comprehensive summary with the following structure:

**Key Themes:**
- List the main topics and themes discussed

**Main Takeaways:**
- Highlight the most important points and insights
- Include any actionable advice or conclusions

**Speaker Insights:**
- Note any notable quotes or unique perspectives
- Identify the speaker's main arguments or positions

Transcript:
{transcript}

Please format your response with clear sections and bullet points."""

    system_message = "You are an expert at analyzing video content and creating concise, insightful summaries. Focus on extracting the most valuable information."
    
    print(f"📝 Calling LLM for summary generation...")
    print(f"Prompt length: {len(prompt)} characters")
    
    try:
        summary = call_llm_api(prompt, system_message, max_tokens=2000)
        
        if not summary:
            print("❌ Error: LLM returned empty response")
            return "Error: No summary generated. The LLM returned an empty response."
        
        if summary.startswith("Error:"):
            print(f"❌ Error from LLM: {summary}")
            return summary
        
        print(f"✅ Summary generated successfully: {len(summary)} characters")
        print(f"Preview: {summary[:200]}...")
        print(f"{'='*60}\n")
        return summary
        
    except Exception as e:
        error_msg = f"Error generating summary: {str(e)}\n{traceback.format_exc()}"
        print(f"❌ {error_msg}")
        return error_msg

def answer_question(transcript, question, video_id):
    """Answer a question based on the transcript using RAG"""
    
    print(f"\n{'='*60}")
    print(f"Q&A GENERATION START")
    print(f"{'='*60}")
    print(f"Video ID: {video_id}")
    print(f"Question: {question}")
    print(f"Transcript length: {len(transcript)} characters")
    
    # Truncate if too long
    max_length = 12000
    if len(transcript) > max_length:
        # Try to find relevant section (simple keyword matching)
        keywords = question.lower().split()
        paragraphs = transcript.split('. ')
        relevant_parts = []
        
        print(f"🔍 Searching for relevant sections with keywords: {keywords[:5]}")
        
        for para in paragraphs:
            if any(kw in para.lower() for kw in keywords if len(kw) > 3):
                relevant_parts.append(para)
        
        if relevant_parts:
            transcript = '. '.join(relevant_parts[:50])
            print(f"✓ Found {len(relevant_parts)} relevant paragraphs, using first 50")
        else:
            transcript = transcript[:max_length]
            print(f"⚠️ No specific matches found, using first {max_length} chars")
    
    prompt = f"""Based on the following video transcript, please answer this question accurately and concisely:

Question: {question}

Transcript:
{transcript}

Instructions:
- Answer based ONLY on the information provided in the transcript
- If the answer is not in the transcript, say "I cannot find this information in the transcript"
- Be specific and quote relevant parts if helpful
- Keep the answer clear and concise"""

    system_message = "You are a helpful assistant that answers questions based strictly on the provided transcript. Always cite or reference specific parts of the transcript when answering."
    
    print(f"📝 Calling LLM for Q&A...")
    print(f"Prompt length: {len(prompt)} characters")
    
    try:
        answer = call_llm_api(prompt, system_message, max_tokens=1000)
        
        if not answer:
            print("❌ Error: LLM returned empty response")
            return "Error: No answer generated. The LLM returned an empty response."
        
        if answer.startswith("Error:"):
            print(f"❌ Error from LLM: {answer}")
            return answer
        
        print(f"✅ Answer generated successfully: {len(answer)} characters")
        print(f"Preview: {answer[:200]}...")
        print(f"{'='*60}\n")
        return answer
        
    except Exception as e:
        error_msg = f"Error answering question: {str(e)}\n{traceback.format_exc()}"
        print(f"❌ {error_msg}")
        return error_msg

@app.route('/api/summarize', methods=['POST'])
def summarize_transcript():
    """API endpoint to generate AI summary"""
    print("\n" + "="*60)
    print("SUMMARIZE ENDPOINT CALLED")
    print("="*60)
    
    try:
        data = request.get_json()
        print(f"Received data keys: {data.keys() if data else 'None'}")
        
        video_id = data.get('video_id')
        transcript = data.get('transcript')
        
        print(f"Video ID: {video_id}")
        print(f"Transcript length: {len(transcript) if transcript else 0}")
        
        if not video_id or not transcript:
            error_msg = 'Missing video_id or transcript'
            print(f"❌ Error: {error_msg}")
            return jsonify({
                'success': False,
                'error': error_msg
            }), 400
        
        # Check if summary already exists in store
        cache_key = f"summary_{video_id}"
        if cache_key in transcript_store:
            print(f"✓ Using cached summary for {video_id}")
            return jsonify({
                'success': True,
                'summary': transcript_store[cache_key],
                'cached': True
            })
        
        # Generate new summary
        print("Calling generate_summary function...")
        summary = generate_summary(transcript, video_id)
        
        print(f"Summary result length: {len(summary) if summary else 0}")
        print(f"Summary preview: {summary[:100] if summary else 'Empty'}...")
        
        # Store summary
        transcript_store[cache_key] = summary
        transcript_store[f"transcript_{video_id}"] = transcript
        print(f"✓ Stored summary in cache")
        
        print("="*60 + "\n")
        
        return jsonify({
            'success': True,
            'summary': summary,
            'cached': False
        })
        
    except Exception as e:
        print(f"❌ EXCEPTION in summarize_transcript:")
        print(f"Error: {str(e)}")
        print(f"Traceback:\n{traceback.format_exc()}")
        print("="*60 + "\n")
        
        return jsonify({
            'success': False,
            'error': str(e),
            'traceback': traceback.format_exc()
        }), 500

@app.route('/api/ask', methods=['POST'])
def ask_question():
    """API endpoint for Q&A using RAG"""
    print("\n" + "="*60)
    print("ASK ENDPOINT CALLED")
    print("="*60)
    
    try:
        data = request.get_json()
        print(f"Received data keys: {data.keys() if data else 'None'}")
        
        video_id = data.get('video_id')
        transcript = data.get('transcript')
        question = data.get('question')
        
        print(f"Video ID: {video_id}")
        print(f"Transcript length: {len(transcript) if transcript else 0}")
        print(f"Question: {question}")
        
        if not video_id or not transcript or not question:
            error_msg = 'Missing required parameters'
            print(f"❌ Error: {error_msg}")
            return jsonify({
                'success': False,
                'error': error_msg
            }), 400
        
        # Store transcript if not already stored
        if f"transcript_{video_id}" not in transcript_store:
            transcript_store[f"transcript_{video_id}"] = transcript
            print(f"✓ Stored transcript in cache")
        
        # Generate answer
        print("Calling answer_question function...")
        answer = answer_question(transcript, question, video_id)
        
        print(f"Answer result length: {len(answer) if answer else 0}")
        print(f"Answer preview: {answer[:100] if answer else 'Empty'}...")
        print("="*60 + "\n")
        
        return jsonify({
            'success': True,
            'answer': answer,
            'question': question
        })
        
    except Exception as e:
        print(f"❌ EXCEPTION in ask_question:")
        print(f"Error: {str(e)}")
        print(f"Traceback:\n{traceback.format_exc()}")
        print("="*60 + "\n")
        
        return jsonify({
            'success': False,
            'error': str(e),
            'traceback': traceback.format_exc()
        }), 500

@app.route('/api/test-llm', methods=['GET'])
def test_llm():
    """Test endpoint to verify LLM configuration"""
    try:
        print("\n" + "="*60)
        print("TESTING LLM CONNECTION")
        print("="*60)
        
        # Check configuration
        config_status = {
            'llm_provider': LLM_PROVIDER,  # pyright: ignore[reportUndefinedVariable]
            'api_key_set': False,
            'model': None
        }
        
        if LLM_PROVIDER == 'openai':  # pyright: ignore[reportUndefinedVariable]
            config_status['api_key_set'] = bool(OPENAI_API_KEY and OPENAI_API_KEY != 'your-openai-api-key-here')
            config_status['model'] = OPENAI_MODEL
        
        print(f"Provider: {config_status['llm_provider']}")
        print(f"API Key Set: {config_status['api_key_set']}")
        print(f"Model: {config_status['model']}")
        
        if not config_status['api_key_set'] and LLM_PROVIDER != 'ollama':  # pyright: ignore[reportUndefinedVariable]
            return jsonify({
                'success': False,
                'error': f'{LLM_PROVIDER.upper()} API key not configured in .env file',  # pyright: ignore[reportUndefinedVariable]
                'config': config_status
            }), 400
        
        # Test with simple prompt
        test_prompt = "Say 'Hello! LLM is working correctly.' and nothing else."
        test_system = "You are a helpful assistant."
        
        print("Sending test request to LLM...")
        response = call_llm_api(test_prompt, test_system, max_tokens=100)
        
        print(f"Response: {response[:200]}")
        print("="*60 + "\n")
        
        if response and not response.startswith("Error:"):
            return jsonify({
                'success': True,
                'message': 'LLM is configured correctly and responding',
                'response': response,
                'config': config_status
            })
        else:
            return jsonify({
                'success': False,
                'error': response or 'Empty response from LLM',
                'config': config_status
            }), 500
            
    except Exception as e:
        print(f"Test failed: {traceback.format_exc()}")
        return jsonify({
            'success': False,
            'error': str(e),
            'traceback': traceback.format_exc()
        }), 500

@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'service': 'YouTube Transcript Extractor',
        'version': '3.0'
    })

if __name__ == '__main__':
    os.makedirs('transcripts', exist_ok=True)
    print("\n" + "="*60)
    print("🚀 YouTube Transcript Extractor Starting...")
    print("="*60)
    print("📍 Web Interface: http://localhost:5000")
    print("📍 API Endpoint: http://localhost:5000/api/extract")
    print("📍 Health Check: http://localhost:5000/health")
    print(f"🤖 LLM Provider: {LLM_PROVIDER}")  # pyright: ignore[reportUndefinedVariable]
    if LLM_PROVIDER == 'openai':  # pyright: ignore[reportUndefinedVariable]
        print(f"   Model: {OPENAI_MODEL}")
        print(f"   API Key: {'✓ Set' if OPENAI_API_KEY else '✗ Missing'}")
    print("="*60 + "\n")
    app.run(debug=True, host='0.0.0.0', port=5000)
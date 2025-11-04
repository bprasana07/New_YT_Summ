from flask import Flask, request, jsonify, render_template_string
from youtube_transcript_api import YouTubeTranscriptApi, NoTranscriptFound, TranscriptsDisabled
from deep_translator import GoogleTranslator, MyMemoryTranslator
from langdetect import detect, LangDetectException
import re
import os
from datetime import datetime
import traceback
import requests

import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

app = Flask(__name__)

# HTML Template
HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <title>YouTube Transcript Extractor</title>
    <style>
        body {
            font-family: Arial, sans-serif;
            max-width: 800px;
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
        input[type="text"] {
            width: 100%;
            padding: 12px;
            margin: 10px 0;
            border: 2px solid #ddd;
            border-radius: 5px;
            box-sizing: border-box;
            font-size: 16px;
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
    </style>
</head>
<body>
    <div class="container">
        <h1>📹 YouTube Transcript Extractor</h1>
        <p style="text-align: center; color: #666;">Extract and translate YouTube video transcripts</p>
        
        <form id="transcriptForm">
            <input type="text" id="videoUrl" placeholder="Enter YouTube URL (e.g., https://www.youtube.com/watch?v=VIDEO_ID)" required>
            <button type="submit">Extract Transcript</button>
        </form>
        
        <div class="loading" id="loading">
            <p>Processing... Please wait ⏳</p>
        </div>
        
        <div class="result" id="result"></div>
    </div>

    <script>
        document.getElementById('transcriptForm').addEventListener('submit', async (e) => {
            e.preventDefault();
            
            const videoUrl = document.getElementById('videoUrl').value;
            const resultDiv = document.getElementById('result');
            const loadingDiv = document.getElementById('loading');
            
            loadingDiv.style.display = 'block';
            resultDiv.style.display = 'none';
            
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
    
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(f"YouTube Video ID: {video_id}\n")
        f.write(f"Original Language: {original_lang}\n")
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
            
            return jsonify({
                'success': True,
                'video_id': video_id,
                'transcript': full_transcript,
                'original_language': detected_lang,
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
    print("="*60 + "\n")
    app.run(debug=True, host='0.0.0.0', port=5000)
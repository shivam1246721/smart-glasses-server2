# server.py - Smart Glasses Server (Bulletproof Edition)
from flask import Flask, request, jsonify, send_file
import google.generativeai as genai
import json
import os
import threading
import telebot
import time
from PIL import Image
import gtts
from datetime import datetime

app = Flask(__name__)

# ==========================================
# 🔑 CONFIGURATION
# ==========================================
GOOGLE_API_KEY = "AIzaSyBL0zvqwEF-Vo6Aq0TRvoBK8FKhgmOPnbw"
TELEGRAM_BOT_TOKEN = "8461538388:AAHHFKBG-CnazvcBM_kEvWljN5CkHEBIDbg"
SECRET_KEY = "smart_glasses_12345"

bot = telebot.TeleBot(TELEGRAM_BOT_TOKEN)
os.makedirs("audio", exist_ok=True)
os.makedirs("uploads", exist_ok=True)

# ==========================================
# 🧠 AI & NETWORK UTILS
# ==========================================
def get_model():
    try:
        genai.configure(api_key=GOOGLE_API_KEY)
        priorities = ['models/gemini-2.5-flash', 'models/gemini-2.0-flash', 'models/gemini-1.5-flash']
        my_models = [m.name for m in genai.list_models()]
        for p in priorities:
            if p in my_models: 
                print(f"✅ AI Model: {p}")
                return genai.GenerativeModel(p)
        return genai.GenerativeModel('gemini-1.5-flash')
    except: return None

model = get_model()

def send_with_retry(func, *args, **kwargs):
    """Retries network actions safely"""
    for attempt in range(3):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            print(f"⚠️ Network retry {attempt+1}/3: {e}")
            time.sleep(2)
    print("❌ Action failed after 3 retries")
    return None

# ==========================================
# 🔊 ROBUST TTS
# ==========================================
def generate_tts(text):
    if not text: return None
    try:
        # Clean text completely to avoid errors
        clean_text = text.replace('*', '').replace('_', '').strip()[:600]
        if not clean_text: return None

        filename = f"audio/tts_{datetime.now().strftime('%H%M%S')}.mp3"
        
        # Generate
        tts = gtts.gTTS(text=clean_text, lang='en', slow=False)
        tts.save(filename)
        
        # CRITICAL: Verify file is valid
        if os.path.getsize(filename) == 0:
            print("❌ TTS Error: File is empty (0 bytes).")
            os.remove(filename)
            return None
            
        return filename
    except Exception as e:
        print(f"❌ TTS Failed: {e}")
        return None

# ==========================================
# 🧠 ANALYSIS
# ==========================================
def analyze_image(image_path):
    if not model: return {"ocr": "Offline", "desc": "Error", "access": "AI Error"}
    try:
        img = Image.open(image_path)
        prompt = "Analyze for blind user. JSON: ocr_text, description, accessibility."
        
        response = send_with_retry(model.generate_content, [prompt, img])
        if not response: return {"ocr": "Net Error", "desc": "Failed", "access": "Check internet"}
        
        text = response.text.replace('```json', '').replace('```', '').strip()
        try: return json.loads(text)
        except: return {"ocr_text": "Text error", "description": text[:200], "accessibility": text[:100]}
    except Exception as e:
        return {"ocr": "Error", "desc": str(e), "access": "Error"}

# ==========================================
# 📱 TELEGRAM HANDLERS
# ==========================================
@bot.message_handler(commands=['start'])
def welcome(message):
    bot.reply_to(message, "👓 *Bulletproof Server*\nSend a photo!", parse_mode='Markdown')

@bot.message_handler(content_types=['photo'])
def handle_photo(message):
    try:
        bot.reply_to(message, "👀 *Analyzing...*", parse_mode='Markdown')
        
        file_info = bot.get_file(message.photo[-1].file_id)
        downloaded = bot.download_file(file_info.file_path)
        path = "uploads/tg_temp.jpg"
        with open(path, 'wb') as f: f.write(downloaded)
        
        result = analyze_image(path)
        
        # 1. Send Text (PLAIN TEXT ONLY - NO CRASHES)
        # We disabled Markdown here because it was causing the "Can't parse entities" error
        reply = f"📝 TEXT:\n{result.get('ocr_text', '-')[:300]}\n\n👁️ SCENE:\n{result.get('description', '-')}"
        send_with_retry(bot.reply_to, message, reply) # No parse_mode = Safe
        
        # 2. Send Audio (Only if file is valid)
        audio_file = generate_tts(result.get('accessibility', 'Done'))
        
        if audio_file and os.path.getsize(audio_file) > 0:
            print(f"🔊 Sending audio: {audio_file}")
            with open(audio_file, 'rb') as audio:
                send_with_retry(bot.send_audio, message.chat.id, audio)
        else:
            bot.reply_to(message, "⚠️ Audio failed (Internet unstable).")
                
    except Exception as e:
        print(f"Bot Error: {e}")

# ==========================================
# 🔌 API ENDPOINTS
# ==========================================
@app.route('/gemini/analyze', methods=['POST'])
def api_analyze():
    if request.headers.get('Authorization') != f"Bearer {SECRET_KEY}":
        return jsonify({"error": "Unauthorized"}), 401
    
    try:
        path = "uploads/esp_temp.jpg"
        with open(path, 'wb') as f: f.write(request.data)
        
        result = analyze_image(path)
        audio_file = generate_tts(result.get('accessibility', 'Processed'))
        
        return jsonify({
            "text": result.get('accessibility', ''),
            "audio_url": f"/audio/{os.path.basename(audio_file)}" if audio_file else None
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/audio/<path:filename>')
def serve_audio(filename):
    return send_file(f"audio/{filename}")

if __name__ == '__main__':
    print("🚀 Server Running (Bulletproof Mode)...")
    threading.Thread(target=bot.polling, daemon=True).start()
    app.run(host='0.0.0.0', port=5000, debug=False)

import os
import io
import zipfile
import random
import string
import re
from collections import Counter
from flask import Flask, request, jsonify, send_from_directory, send_file

app = Flask(__name__, static_folder='../public', static_url_path='')

VERSION = "3.0.0"
MAX_COUNT = 100000

WATERMARK = (
    "========================================\n"
    "               SMTH©2026\n"
    "            PROPERTY OF SMTH\n"
    "========================================\n\n"
)

FALLBACK_WORDS = [
    "artoria", "gilgamesh", "emiya", "mash", "okita", "jeanne", "cu", "medusa",
    "saber", "archer", "lancer", "rider", "caster", "assassin", "berserker",
    "alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel",
    "india", "juliet", "kilo", "lima", "mike", "november", "oscar", "papa",
    "quebec", "romeo", "sierra", "tango", "uniform", "victor", "whiskey", "xray",
    "yankee", "zulu", "aria", "bima", "citra", "dewi", "fajar", "gita", "indah"
]

# REGION EXPANSION
VALID_REGIONS = (
    "indonesia", "philippines", "malaysia", "singapore", "global",
    "brazil", "turkey", "russia", "japan", "korea", "vietnam", 
    "thailand", "usa", "uk", "germany", "france", "mexico", "india"
)

_WORD_CACHE = {}

def _read_words_file(filename):
    base_dir = os.path.dirname(__file__)
    path = os.path.join(base_dir, "data", filename)
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = [line.strip().lower() for line in f if line.strip()]
        # FILTER: HANYA HURUF A-Z (dikonversi ke lower) dan ANGKA 0-9
        clean_words = []
        for w in raw:
            w_clean = re.sub(r'[^a-z0-9]', '', w)
            if 4 <= len(w_clean) <= 15:
                clean_words.append(w_clean)
        return clean_words
    except Exception:
        return []

def get_word_pool(region):
    region = (region or "global").lower().strip()
    if region not in VALID_REGIONS:
        region = "global"

    if region in _WORD_CACHE:
        return _WORD_CACHE[region]

    # Coba baca file region, kalau ga ada pake global
    words = _read_words_file(f"words_{region}.txt")
    if not words:
        words = _read_words_file("words_global.txt") or FALLBACK_WORDS

    _WORD_CACHE[region] = words
    return words

@app.route('/api/generate', methods=['POST'])
def generate():
    try:
        data = request.json or {}
        mode = data.get('mode', 'mix')
        region = data.get('region', 'indonesia')
        name_length = data.get('nameLength', 'both')

        try:
            count = int(data.get('count', 10))
        except (TypeError, ValueError):
            return jsonify({"status": "error", "msg": "Count tidak valid"})

        if count <= 0 or count > MAX_COUNT:
            return jsonify({"status": "error", "msg": f"Jumlah harus 1-{MAX_COUNT}"})

        pool_words = get_word_pool(region)

        if name_length == "long":
            pool_words = [w for w in pool_words if len(w) >= 7] or pool_words
        elif name_length == "short":
            pool_words = [w for w in pool_words if len(w) <= 6] or pool_words

        if not pool_words:
            pool_words = FALLBACK_WORDS

        generated = set()
        attempts = 0
        max_attempts = count * 40

        while len(generated) < count and attempts < max_attempts:
            attempts += 1
            base = random.choice(pool_words).capitalize() # Force lowercase
            
            # LOGIKA VARIASI MODE
            if mode == "plain":
                u = base
            elif mode == "2digit":
                u = f"{base}{random.randint(10, 99)}"
            elif mode == "3digit":
                u = f"{base}{random.randint(100, 999)}"
            elif mode == "4digit":
                u = f"{base}{random.randint(1000, 9999)}"
            elif mode == "random":
                # Full acak string a-z0-9
                length = random.randint(6, 12)
                u = random.choice(string.ascii_uppercase) + ''.join(random.choices(string.ascii_lowercase + string.digits, k=length-1))
            elif mode == "num_word":
                u = f"{random.randint(1, 999)}{base}"
            elif mode == "word_num_word":
                base2 = random.choice(pool_words).lower()
                u = f"{base}{random.randint(10, 99)}{base2}"
            elif mode == "mix":
                pick = random.choice(["plain", "2digit", "3digit", "4digit", "num_word", "word_num_word", "random"])
                if pick == "plain": u = base
                elif pick == "2digit": u = f"{base}{random.randint(10, 99)}"
                elif pick == "3digit": u = f"{base}{random.randint(100, 999)}"
                elif pick == "4digit": u = f"{base}{random.randint(1000, 9999)}"
                elif pick == "num_word": u = f"{random.randint(1, 99)}{base}"
                elif pick == "word_num_word": u = f"{base}{random.randint(10,99)}{random.choice(pool_words)}"
                else: u = ''.join(random.choices(string.ascii_lowercase + string.digits, k=random.randint(6, 10)))
            else:
                u = base

            # VALIDASI AKHIR: hanya a-z dan 0-9, min 6 max 20
            u = re.sub(r'[^a-zA-Z0-9]', '', u)
            
            if len(u) < 6:
                u += ''.join(random.choices(string.ascii_lowercase + string.digits, k=6 - len(u)))
            elif len(u) > 20:
                u = u[:20]

            if 6 <= len(u) <= 20:
                generated.add(f"{u}:{u}")

        result = list(generated)
        random.shuffle(result)

        return jsonify({
            "status": "success",
            "total": len(result),
            "requested": count,
            "short_by": max(0, count - len(result)),
            "region": region,
            "mode": mode,
            "data": result,
        })

    except Exception as e:
        return jsonify({"status": "error", "msg": str(e)})

@app.route('/api/check-duplicates', methods=['POST'])
def check_duplicates():
    try:
        data = request.json or {}
        text = data.get('text', '')
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        counts = Counter(lines)
        dupes = {k: v for k, v in counts.items() if v > 1}
        extra = sum(v - 1 for v in dupes.values())
        return jsonify({
            "status": "success",
            "total_lines": len(lines),
            "unique": len(counts),
            "dupes": len(dupes),
            "extra": extra,
            "duplicate_list": [{"item": k, "count": v} for k, v in dupes.items()]
        })
    except Exception as e:
        return jsonify({"status": "error", "msg": str(e)})

@app.route('/api/split', methods=['POST'])
def split_file():
    try:
        data = request.json or {}
        text = data.get('text', '')
        base_name = (data.get('filename') or 'split_result').strip()

        try:
            chunk_size = int(data.get('chunkSize', 100))
        except (TypeError, ValueError):
            return jsonify({"status": "error", "msg": "Chunk size tidak valid"})

        if chunk_size < 1:
            return jsonify({"status": "error", "msg": "Chunk size harus > 0"})

        lines = text.splitlines(keepends=True)
        if not lines:
            return jsonify({"status": "error", "msg": "File kosong!"})

        total_parts = (len(lines) + chunk_size - 1) // chunk_size
        safe = "".join(c for c in base_name if c.isalnum() or c in "-_") or "split_result"

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
            pad = max(3, len(str(total_parts)))
            for i in range(total_parts):
                chunk = lines[i * chunk_size:(i + 1) * chunk_size]
                part = f"{safe}_part_{i + 1:0{pad}d}.txt"
                zf.writestr(part, WATERMARK + "".join(chunk))
        buf.seek(0)

        resp = send_file(buf, mimetype='application/zip', as_attachment=True,
                         download_name=f"{safe}.zip")
        resp.headers['X-Total-Lines'] = str(len(lines))
        resp.headers['X-Total-Files'] = str(total_parts)
        return resp

    except Exception as e:
        return jsonify({"status": "error", "msg": str(e)})

@app.route('/')
def index():
    return send_from_directory('../public', 'index.html')

def handler(request):
    return app(request.environ, request.start_response)

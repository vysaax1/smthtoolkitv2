import os
import io
import zipfile
import random
import string
from collections import Counter
from flask import Flask, request, jsonify, send_from_directory, send_file

app = Flask(__name__, static_folder='../public', static_url_path='')

VERSION = "2.6.1"
MAX_COUNT = 100000
MIN_BASE_LEN = 5      # base minimal; output min 6 (padding kalau perlu)
MAX_BASE_LEN = 15

WATERMARK = (
    "========================================\n"
    "               SMTH©2026\n"
    "            PROPERTY OF SMTH\n"
    "========================================\n\n"
)

FALLBACK_WORDS = [
    "alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf",
    "hotel", "india", "juliet", "kilo", "lima", "mike", "november",
    "oscar", "papa", "quebec", "romeo", "sierra", "tango", "uniform",
    "victor", "whiskey", "xray", "yankee", "zulu", "aria", "bima",
    "citra", "dewi", "fajar", "gita", "indah", "joko", "kartika",
    "lina", "maya", "nanda", "putri", "raka", "sari", "vino", "wati",
    "yudi", "zahra", "nabil", "rafi", "zaki", "nadia", "dian", "senja",
    "bintang", "awan", "hujan", "matahari", "gunung", "pantai", "angin",
    "tanah", "langit", "cahaya", "pelangi", "embun", "pulau", "hutan",
    "sungai", "danau", "lembah", "puncak", "tebing",
]

VALID_REGIONS = ("indonesia", "philippines", "malaysia", "singapore", "global")
_WORD_CACHE = {}


def _read_words_file(filename):
    base_dir = os.path.dirname(__file__)
    path = os.path.join(base_dir, "data", filename)
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = [line.strip().lower() for line in f if line.strip()]
        return [w for w in raw if MIN_BASE_LEN <= len(w) <= MAX_BASE_LEN and w.isalnum()]
    except Exception:
        return []


def get_word_pool(region):
    region = (region or "indonesia").lower().strip()
    if region not in VALID_REGIONS:
        region = "indonesia"

    if region in _WORD_CACHE:
        return _WORD_CACHE[region]

    words = _read_words_file(f"words_{region}.txt")
    if not words:
        words = _read_words_file("words_global.txt") or FALLBACK_WORDS

    _WORD_CACHE[region] = words
    return words


@app.route('/api/generate', methods=['POST'])
def generate():
    try:
        data = request.json or {}
        mode = data.get('mode', 'plain')
        region = data.get('region', 'indonesia')
        name_length = data.get('nameLength', 'both')

        try:
            count = int(data.get('count', 10))
        except (TypeError, ValueError):
            return jsonify({"status": "error", "msg": "Count tidak valid"})

        if count <= 0 or count > MAX_COUNT:
            return jsonify({"status": "error",
                            "msg": f"Jumlah harus 1-{MAX_COUNT}"})

        if mode not in ("plain", "2digit", "3digit", "4digit", "mix"):
            mode = "plain"

        pool_words = get_word_pool(region)

        if name_length == "long":
            pool_words = [w for w in pool_words if len(w) >= 8] or pool_words
        elif name_length == "short":
            pool_words = [w for w in pool_words if len(w) <= 7] or pool_words

        if not pool_words:
            pool_words = FALLBACK_WORDS

        generated = set()
        attempts = 0
        max_attempts = count * 30

        while len(generated) < count and attempts < max_attempts:
            attempts += 1
            base = random.choice(pool_words).capitalize()

            if mode == "plain":
                u = base
            elif mode == "2digit":
                u = f"{base}{random.randint(10, 99)}"
            elif mode == "3digit":
                u = f"{base}{random.randint(100, 999)}"
            elif mode == "4digit":
                u = f"{base}{random.randint(1000, 9999)}"
            elif mode == "mix":
                pick = random.choice(["plain", "2digit", "3digit", "4digit"])
                if pick == "plain":
                    u = base
                elif pick == "2digit":
                    u = f"{base}{random.randint(10, 99)}"
                elif pick == "3digit":
                    u = f"{base}{random.randint(100, 999)}"
                else:
                    u = f"{base}{random.randint(1000, 9999)}"
            else:
                u = base

            if len(u) < 6:
                u += ''.join(random.choices(string.ascii_lowercase + string.digits,
                                            k=6 - len(u)))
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
        resp.headers['X-Zip-Name'] = f"{safe}.zip"
        return resp

    except Exception as e:
        return jsonify({"status": "error", "msg": str(e)})


@app.route('/api/regions', methods=['GET'])
def list_regions():
    return jsonify({
        "status": "success",
        "regions": {r: len(get_word_pool(r)) for r in VALID_REGIONS}
    })


@app.route('/')
def index():
    return send_from_directory('../public', 'index.html')


def handler(request):
    return app(request.environ, request.start_response)

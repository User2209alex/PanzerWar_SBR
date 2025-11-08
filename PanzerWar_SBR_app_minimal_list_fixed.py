"""
Panzer War — Система Боевого Рейтинга (СБР PW) — версия с фоновым изображением и анимацией
Файл: PanzerWar_SBR_app.py
Инструкция:
  1) Помести background.jpg в папку static рядом с этим .py (или используй встроённый файл, если он уже скопирован).
  2) Установи зависимости: pip install flask
  3) Запусти: python PanzerWar_SBR_app.py
  4) Открой: http://127.0.0.1:5000
"""

import os
import sqlite3
from datetime import datetime
from flask import Flask, g, render_template_string, request, redirect, url_for, send_from_directory, flash, make_response
from werkzeug.utils import secure_filename

# --- Конфигурация ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_FOLDER = os.path.join(BASE_DIR, 'static')
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
DB_PATH = os.path.join(BASE_DIR, 'sbr.db')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}
ADMIN_PASSWORD = os.environ.get('SBR_ADMIN_PW', 'changeme')  # можно изменить через переменную окружения

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(STATIC_FOLDER, exist_ok=True)

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['SECRET_KEY'] = os.environ.get('SBR_SECRET', 'you-should-change-this')

# --- Система рангов ---
RANKS = [
    (0, 50, 'Новобранец'),
    (51, 150, 'Рядовой'),
    (151, 300, 'Сержант'),
    (301, 500, 'Младший Лейтенант'),
    (501, 800, 'Капитан'),
    (801, 1200, 'Майор'),
    (1201, 1800, 'Полковник'),
    (1801, 2500, 'Генерал'),
    (2501, 10**9, 'Маршал Panzer War'),
]

# --- Вспомогательные функции ---

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def compute_or(result: str, kills: int, assists: int, deaths: int) -> int:
    """Вычисляет ОР по правилам из ТЗ."""
    total = 0
    if result.lower() == 'победа' or result.lower()=='victory' or result.lower()=='победа ':
        total += 15
    elif result.lower() == 'поражение' or result.lower()=='defeat':
        total += -5
    # ничья +0
    total += kills * 3
    total += assists * 1
    total += deaths * -2
    return total

def rank_for(score: int) -> str:
    for lo, hi, name in RANKS:
        if lo <= score <= hi:
            return name
    return 'Неизвестно'

# --- БД ---

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DB_PATH)
        db.row_factory = sqlite3.Row
    return db

def init_db():
    db = sqlite3.connect(DB_PATH)
    cur = db.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS players (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nick TEXT UNIQUE,
        total_or INTEGER DEFAULT 0,
        matches_count INTEGER DEFAULT 0,
        last_update TEXT
    )
    """)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nick TEXT,
        result TEXT,
        kills INTEGER,
        deaths INTEGER,
        assists INTEGER,
        computed_or INTEGER,
        screenshot TEXT,
        submitted_at TEXT,
        verified INTEGER DEFAULT 0,
        verified_at TEXT,
        verifier TEXT,
        note TEXT
    )
    """)
    db.commit()
    db.close()

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

# --- Рендер шаблонов (встраиваем для простоты) ---

INDEX_HTML = """
<!doctype html>
<html lang="ru">
  <head>
    <meta charset="utf-8">
    <title>Panzer War SBR 2.0 — Отправить отчёт</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <link href="https://fonts.googleapis.com/css2?family=Roboto+Mono:wght@400;700&display=swap" rel="stylesheet">
    <style>
      :root{
        --accent: #d6b84a;
        --panel: rgba(10,14,18,0.65);
        --panel-strong: rgba(6,8,10,0.75);
        --text: #f6f6f6;
      }
      html,body{height:100%;margin:0;font-family:'Roboto Mono', monospace;color:var(--text)}
      body{
        background: url('/static/background.jpg') no-repeat center center fixed;
        background-size: cover;
        -webkit-font-smoothing:antialiased;
        -moz-osx-font-smoothing:grayscale;
      }
      .overlay{
        background: linear-gradient(rgba(0,0,0,0.45), rgba(0,0,0,0.45));
        min-height:100vh;
        padding:30px;
        box-sizing:border-box;
        display:flex;
        flex-direction:column;
        gap:20px;
      }
      .container{
        max-width:1000px;
        margin:0 auto;
        width:100%;
        animation:fadeInUp .6s ease both;
      }
      header{
        display:flex;
        align-items:center;
        gap:16px;
      }
      h1{margin:0;font-size:28px;letter-spacing:1px;color:var(--accent)}
      .panel{
        background:var(--panel);
        padding:18px;
        border-radius:12px;
        box-shadow:0 8px 30px rgba(0,0,0,0.6);
        backdrop-filter: blur(4px);
      }
      form input, form select{
        width:100%;padding:10px;border-radius:8px;border:1px solid rgba(255,255,255,0.06);background:transparent;color:var(--text);box-sizing:border-box;
      }
      label{display:block;margin-top:8px;font-size:13px;color:rgba(255,255,255,0.9)}
      .row{display:flex;gap:10px}
      .col{flex:1}
      .btn{margin-top:12px;padding:10px 14px;border:none;background:var(--accent);color:#081017;border-radius:8px;font-weight:700;cursor:pointer}
      .hint{font-size:0.9em;color:rgba(255,255,255,0.8)}
      .flash{background:#2b2b2b;padding:8px;border-left:4px solid var(--accent);margin:10px 0;border-radius:6px}
      a.leader{float:right;color:var(--text);text-decoration:none}
      table{width:100%;border-collapse:collapse;margin-top:10px;color:var(--text)}
      th,td{padding:10px;border-bottom:1px solid rgba(255,255,255,0.04);text-align:left;font-size:14px}
      th{color:rgba(255,255,255,0.9);font-weight:700}
      .thumb{height:36px;border-radius:6px}
      footer{color:rgba(255,255,255,0.6);font-size:13px;margin-top:8px;text-align:center}

      /* animation */
      @keyframes fadeInUp {
        from{opacity:0;transform:translateY(18px)}
        to{opacity:1;transform:translateY(0)}
      }

      /* responsive */
      @media (max-width:720px){
        .row{flex-direction:column}
        h1{font-size:22px}
      }
    </style>
  </head>
  <body>
    <div class="overlay">
      <div class="container">
        <header>
          <h1>Panzer War SBR 2.0</h1>
        </header>

        {% with messages = get_flashed_messages() %}
          {% if messages %}
            {% for m in messages %}
              <div class="flash">{{ m }}</div>
            {% endfor %}
          {% endif %}
        {% endwith %}

        <div class="panel">
          <form method="post" enctype="multipart/form-data" action="{{ url_for('submit_report') }}">
            <label>Ник в игре
              <input required name="nick" placeholder="Ваш_Никнейм">
            </label>
            <label>Результат
              <select name="result">
                <option>Победа</option>
                <option>Поражение</option>
                <option>Ничья</option>
              </select>
            </label>
            <div class="row">
              <div class="col">
                <label>Kills
                  <input required type="number" min="0" name="kills" value="0">
                </label>
              </div>
              <div class="col">
                <label>Deaths
                  <input required type="number" min="0" name="deaths" value="0">
                </label>
              </div>
              <div class="col">
                <label>Assists
                  <input required type="number" min="0" name="assists" value="0">
                </label>
              </div>
            </div>

            <label>Скриншот (обязательно, png/jpg/webp)
              <input type="file" name="screenshot" accept="image/*" required>
            </label>

            <div class="hint">Отчёт будет добавлен в очередь на проверку модератором. После подтверждения очки начислятся в таблицу лидеров.</div>
            <div style="display:flex;gap:10px;align-items:center;margin-top:12px">
              <button class="btn" type="submit">Отправить отчёт</button>
              <a class="admin" href="{{ url_for('admin_login') }}">🔑 Войти администратору</a>
              <a class="leader" href="{{ url_for('leaderboard') }}">🏆 Таблица лидеров</a>
            </div>
          </form>
        </div>

        <div style="height:14px"></div>

        <div class="panel" style="animation:fadeInUp .75s both">
          <h3 style="margin:0 0 10px 0;color:var(--accent)">Информация</h3>
          <p class="hint" style="margin:0">Система начисления ОР: +15 за победу, -5 за поражение, +3 за килл, +1 за ассист, -2 за смерть. Скриншот обязателен.</p>
        </div>

        <footer>© Panzer War — Система Боевого Рейтинга</footer>
      </div>
    </div>
  </body>
</html>
"""



LEADER_HTML = """
<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <title>Лидеры — СБР Panzer War</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link href="https://fonts.googleapis.com/css2?family=Roboto+Mono:wght@400;700&display=swap" rel="stylesheet">
  <style>
    :root {
      --accent: #d6b84a;
      --panel: rgba(10,14,18,0.7);
      --text: #f6f6f6;
    }
    body {
      background:url('/static/background.jpg') no-repeat center center fixed;
      background-size:cover;
      font-family:'Roboto Mono', monospace;
      color:var(--text);
      margin:0;
    }
    .overlay {
      background:rgba(0,0,0,0.55);
      min-height:100vh;
      padding:30px;
      box-sizing:border-box;
    }
    .container {
      max-width:600px;
      margin:0 auto;
      background:var(--panel);
      padding:20px;
      border-radius:16px;
      box-shadow:0 8px 30px rgba(0,0,0,0.6);
      backdrop-filter:blur(6px);
    }
    h1 {
      color:var(--accent);
      text-align:center;
      margin:0 0 20px 0;
    }
    .player {
      padding:10px 0;
      border-bottom:1px solid rgba(255,255,255,0.1);
      font-size:17px;
      display:flex;
      justify-content:space-between;
    }
    .rank {
      color:var(--accent);
      font-weight:bold;
      margin-right:8px;
    }
    a.back {
      color:var(--text);
      text-decoration:none;
      display:inline-block;
      margin-bottom:10px;
    }
    footer {
      color:rgba(255,255,255,0.6);
      font-size:13px;
      margin-top:16px;
      text-align:center;
    }
  </style>
</head>
<body>
  <div class="overlay">
    <div class="container">
      <h1>Лидеры</h1>
      <a class="back" href="{{ url_for('index') }}">‹ Назад</a>
      {% for p in players %}
        <div class="player">
          <div><span class="rank">{{ loop.index }}.</span> {{ p['nick'] }}</div>
          <div>{{ p['total_or'] }} очков</div>
        </div>
      {% endfor %}
      <footer>© Panzer War — СБР</footer>
    </div>
  </div>
</body>
</html>
"""


ADMIN_LOGIN_HTML = """
<!doctype html>
<html lang="ru">
  <head><meta charset="utf-8"><title>Вход — Панель модерации</title></head>
  <body style="background:#0b0b0b;color:#fff;font-family:monospace">
    <h2>Вход модератора</h2>
    {% with messages = get_flashed_messages() %}
      {% if messages %}
        {% for m in messages %}<div style="color:red">{{ m }}</div>{% endfor %}
      {% endif %}
    {% endwith %}
    <form method="post">
      <label>Пароль: <input type="password" name="pw"></label>
      <button type="submit">Войти</button>
    </form>
  </body>
</html>
"""

ADMIN_PANEL_HTML = """
<!doctype html>
<html lang="ru">
  <head>
    <meta charset="utf-8">
    <title>Панель модерации — СБР</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>body{font-family:monospace;background:#050505;color:#fff;padding:20px}table{width:100%;border-collapse:collapse}th,td{padding:8px;border-bottom:1px solid #222}</style>
  </head>
  <body>
    <h1>Панель модерации — Ожидающие отчёты</h1>
    <p><a href="{{ url_for('index') }}">‹ Назад</a></p>
    <table>
      <thead><tr><th>#</th><th>Ник</th><th>Дата</th><th>Результат</th><th>K/D/A</th><th>ОР</th><th>Скрин</th><th>Действия</th></tr></thead>
      <tbody>
        {% for r in reports %}
        <tr>
          <td>{{ r['id'] }}</td>
          <td>{{ r['nick'] }}</td>
          <td>{{ r['submitted_at'] }}</td>
          <td>{{ r['result'] }}</td>
          <td>{{ r['kills'] }}/{{ r['deaths'] }}/{{ r['assists'] }}</td>
          <td>{{ r['computed_or'] }}</td>
          <td>{% if r['screenshot'] %}<a href="{{ url_for('uploaded_file', filename=r['screenshot']) }}" target="_blank">Открыть</a>{% endif %}</td>
          <td>
            <form method="post" action="{{ url_for('verify_report', report_id=r['id']) }}" style="display:inline">
              <input type="hidden" name="action" value="accept">
              <button type="submit">Подтвердить</button>
            </form>
            <form method="post" action="{{ url_for('verify_report', report_id=r['id']) }}" style="display:inline">
              <input type="hidden" name=\"action\" value=\"reject\">
              <button type="submit">Отклонить</button>
            </form>
          </td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
  </body>
</html>
"""

# --- Маршруты ---

@app.route('/')
def index():
    return render_template_string(INDEX_HTML)

@app.route('/submit', methods=['POST'])
def submit_report():
    nick = request.form.get('nick', '').strip()
    result = request.form.get('result', 'Ничья')
    try:
        kills = int(request.form.get('kills', 0))
        deaths = int(request.form.get('deaths', 0))
        assists = int(request.form.get('assists', 0))
    except ValueError:
        flash('Числовые поля заполнены неверно')
        return redirect(url_for('index'))

    if 'screenshot' not in request.files:
        flash('Скриншот обязателен')
        return redirect(url_for('index'))
    file = request.files['screenshot']
    if file.filename == '':
        flash('Файл не выбран')
        return redirect(url_for('index'))
    if not allowed_file(file.filename):
        flash('Недопустимый формат файла')
        return redirect(url_for('index'))

    filename = secure_filename(f"{nick}_{int(datetime.utcnow().timestamp())}_{file.filename}")
    save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(save_path)

    computed = compute_or(result, kills, assists, deaths)
    submitted_at = datetime.utcnow().isoformat()

    db = get_db()
    cur = db.cursor()
    cur.execute(
        'INSERT INTO reports (nick,result,kills,deaths,assists,computed_or,screenshot,submitted_at) VALUES (?,?,?,?,?,?,?,?)',
        (nick, result, kills, deaths, assists, computed, filename, submitted_at)
    )
    db.commit()

    flash('Отчёт принят в очередь на проверку модератором')
    return redirect(url_for('index'))

@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

@app.route('/leaderboard')
def leaderboard():
    db = get_db()
    cur = db.cursor()
    # Собираем статистику из players
    cur.execute('SELECT * FROM players ORDER BY total_or DESC, matches_count DESC')
    players = cur.fetchall()
    enriched = []
    for p in players:
        # найти последний скрин у игрока
        cur.execute('SELECT screenshot FROM reports WHERE nick=? AND verified=1 ORDER BY verified_at DESC LIMIT 1', (p['nick'],))
        last = cur.fetchone()
        enriched.append({
            'nick': p['nick'],
            'total_or': p['total_or'],
            'matches_count': p['matches_count'],
            'last_update': p['last_update'],
            'rank': rank_for(p['total_or']),
            'last_screenshot': last['screenshot'] if last else None
        })
    return render_template_string(LEADER_HTML, players=enriched)

@app.route('/admin', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        pw = request.form.get('pw', '')
        if pw == ADMIN_PASSWORD:
            # простая "сессия" через куку (небезопасно для продакшна)
            resp = make_response(redirect(url_for('admin_panel')))
            resp.set_cookie('sbr_admin', '1')
            return resp
        else:
            flash('Неверный пароль')
            return redirect(url_for('admin_login'))
    return render_template_string(ADMIN_LOGIN_HTML)

def admin_required(fn):
    def wrapper(*a, **kw):
        if request.cookies.get('sbr_admin') == '1':
            return fn(*a, **kw)
        flash('Доступ запрещён — авторизуйтесь')
        return redirect(url_for('admin_login'))
    wrapper.__name__ = fn.__name__
    return wrapper

@app.route('/admin/panel')
@admin_required
def admin_panel():
    db = get_db()
    cur = db.cursor()
    cur.execute('SELECT * FROM reports WHERE verified=0 ORDER BY submitted_at ASC')
    reports = cur.fetchall()
    return render_template_string(ADMIN_PANEL_HTML, reports=reports)

@app.route('/admin/verify/<int:report_id>', methods=['POST'])
@admin_required
def verify_report(report_id):
    action = request.form.get('action')
    db = get_db()
    cur = db.cursor()
    cur.execute('SELECT * FROM reports WHERE id=?', (report_id,))
    rep = cur.fetchone()
    if not rep:
        flash('Отчёт не найден')
        return redirect(url_for('admin_panel'))

    if action == 'accept':
        # пометить как верифицированный
        verified_at = datetime.utcnow().isoformat()
        verifier = 'moderator'
        cur.execute('UPDATE reports SET verified=1, verified_at=?, verifier=? WHERE id=?', (verified_at, verifier, report_id))
        # обновить или создать игрока
        cur.execute('SELECT * FROM players WHERE nick=?', (rep['nick'],))
        p = cur.fetchone()
        if p:
            new_total = p['total_or'] + rep['computed_or']
            new_matches = p['matches_count'] + 1
            cur.execute('UPDATE players SET total_or=?, matches_count=?, last_update=? WHERE nick=?',
                        (new_total, new_matches, verified_at, rep['nick']))
        else:
            cur.execute('INSERT INTO players (nick, total_or, matches_count, last_update) VALUES (?,?,?,?)',
                        (rep['nick'], rep['computed_or'], 1, verified_at))
        db.commit()
        flash(f'Отчёт #{report_id} подтверждён, ОР начислены')
    else:
        # отклонить — удалить запись
        cur.execute('DELETE FROM reports WHERE id=?', (report_id,))
        db.commit()
        flash(f'Отчёт #{report_id} отклонён и удалён')
    return redirect(url_for('admin_panel'))

# --- Инициализация БД при старте ---
if __name__ == '__main__':
    init_db()
    print('Запуск SBR Panzer War — приложение доступно по http://127.0.0.1:5000')
    app.run(debug=True)

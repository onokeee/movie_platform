"""手順ナビゲーション（Flask）

利用者: 画面のボタンを選んでいくと、最終的に「動画手順書」にたどり着く。
管理者: 選択肢のワークフロー（ツリー）を組み、動画手順書の各ステップに、
        動画フォルダ（共有ファイルサーバーのマウント先など）の中の動画や画像を割り当てる。

ファイルは 2 つ:
    app.py     サーバー本体（このファイル）
    assets.py  画面のテンプレート（HTML）・CSS・JavaScript

このファイルの並び:
    1. 設定            4. 動画フォルダ          7. 管理画面
    2. アプリ本体      5. ステップと動画・画像  8. 管理画面の API
    3. データベース    6. 利用者画面            9. エラー / サンプル動画 / 起動

起動（このフォルダで）:  flask run --host 0.0.0.0 --port 5000
    --host 0.0.0.0 … ほかの PC からも開けるようにする（自分の PC だけで使うなら省略）
    --port         … 待ち受けるポート番号
サンプル動画を作る:      flask sample-videos
"""
import hashlib
import json
import os
import re
import secrets
import sqlite3
from datetime import datetime
from functools import wraps
from pathlib import Path

import click
from flask import (Flask, Response, abort, flash, g, jsonify, redirect, render_template,
                   request, send_file, send_from_directory, session, url_for)
from jinja2 import DictLoader

import assets


# =============================================================================
# 1. 設定（環境変数で変えられるもの）
# =============================================================================
def _env_flag(name, default):
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on")


def _abs(text):
    return Path(os.path.abspath(os.path.expanduser(str(text).strip().strip('"'))))


def split_dirs(raw):
    """複数フォルダの指定を分ける。

    開発は Windows・本番は Linux のマウント先、という使い分けを想定して、
    区切りは環境によらず ";" と改行。Linux では ":" も使える
    （Windows で ":" を区切りにすると "C:\\..." のドライブレターと衝突するため使わない）。
      Windows: VIDEO_DIRS=C:\\shared\\動画;D:\\movies
      Linux  : VIDEO_DIRS=/mnt/share/動画手順;/mnt/share2/movies
    """
    parts = re.split(r"[;\n]" if os.name == "nt" else r"[;:\n]", raw or "")
    return [_abs(p) for p in parts if p.strip()]


BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"            # 設定データの置き場（消すと初期状態に戻る）
DB_PATH = INSTANCE_DIR / "navi.db"
UPLOAD_DIR = INSTANCE_DIR / "uploads"           # 旧バージョンでアップロードした動画（再生専用で残す）

APP_TITLE = os.getenv("APP_TITLE", "手順ナビゲーション")    # 管理画面で変更するとそちらが優先
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin")
DEFAULT_HOME_QUESTION = "表示したい手順を選んでください"
KINDS = ("branch", "manual")                    # 項目の種類: 分岐 / 動画手順書

# ステップに割り当てられるファイル（拡張子 → ブラウザに伝える種類）。動画フォルダの中の、これらだけを扱う
VIDEO_TYPES = {".mp4": "video/mp4", ".webm": "video/webm", ".ogg": "video/ogg", ".ogv": "video/ogg",
               ".mov": "video/quicktime", ".m4v": "video/mp4"}
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
               ".webp": "image/webp", ".bmp": "image/bmp"}
MEDIA_TYPES = {**VIDEO_TYPES, **IMAGE_TYPES}
# env で決めた動画フォルダ（動画・画像の置き場所）。画面からは外せない（管理者が決めた土台として残す）。
# 広いフォルダ（C:\ や / やユーザーフォルダ直下など）を指定しないこと。
# 未指定のときは、アプリのフォルダ内の videos/ を使う（共有フォルダが無い環境でもそのまま動く）。
DEFAULT_VIDEO_DIR = BASE_DIR / "videos"
ENV_DIRS = split_dirs(os.getenv("VIDEO_DIRS") or str(DEFAULT_VIDEO_DIR))
# 画面からフォルダを追加できるようにするか。false なら env の指定だけになる。
DIRS_EDITABLE = _env_flag("VIDEO_DIRS_EDITABLE", "true")
# 1 フォルダの一覧に出す最大件数（共有フォルダが巨大なときの保険）
MAX_LIST = int(os.getenv("VIDEO_MAX_LIST", "2000") or 2000)

INSTANCE_DIR.mkdir(exist_ok=True)
if not os.getenv("VIDEO_DIRS"):
    # 既定のフォルダだけは無ければ作る。env で指定されたフォルダは作らない
    # （マウント先を勝手に作ると「マウントされていない」ことに気付けなくなる）
    DEFAULT_VIDEO_DIR.mkdir(exist_ok=True)


# =============================================================================
# 2. アプリ本体（テンプレート・CSS・JS は assets.py から読む）
# =============================================================================
def _load_secret_key():
    """セッションの署名鍵。環境変数が無ければ instance/secret_key に作って使い回す。"""
    if os.getenv("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = INSTANCE_DIR / "secret_key"
    if not path.exists():
        path.write_text(secrets.token_hex(32), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip()


app = Flask(__name__, static_folder=None)
app.jinja_loader = DictLoader(assets.TEMPLATES)
app.config.update(
    SECRET_KEY=_load_secret_key(),
    MAX_CONTENT_LENGTH=4 * 1024 * 1024,  # 送られてくるのは文字の入力だけ（ファイルは受け取らない）
)

ASSET_TYPES = {".css": "text/css", ".js": "text/javascript"}
# URL に内容のハッシュを付け、変更後に古い CSS / JS がブラウザに残らないようにする
ASSET_VERSIONS = {name: hashlib.md5(text.encode("utf-8")).hexdigest()[:10] for name, text in assets.FILES.items()}


@app.route("/assets/<name>")
def asset(name):
    if name not in assets.FILES:
        abort(404)
    response = Response(assets.FILES[name], mimetype=ASSET_TYPES[os.path.splitext(name)[1]])
    response.headers["Cache-Control"] = "public, max-age=31536000, immutable"  # 内容が変われば URL が変わる
    return response


def asset_url(name):
    return url_for("asset", name=name, v=ASSET_VERSIONS[name])


def natural_key(text):
    """「2_」が「10_」より前に来る並び順（数字の部分を数として比べる）。"""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", text)]


def is_xhr():
    return request.headers.get("X-Requested-With") == "XMLHttpRequest"


def api_error(message, code=400):
    return jsonify(error=message), code


# ---- CSRF / ログイン --------------------------------------------------------
def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


@app.before_request
def check_csrf():
    if request.method == "POST":
        token = request.headers.get("X-CSRF-Token") or request.form.get("_csrf")
        if not token or not secrets.compare_digest(token, session.get("_csrf", "")):
            abort(400, "フォームの有効期限が切れました。画面を再読み込みしてやり直してください。")


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("is_admin"):
            if is_xhr():
                return api_error("ログインの有効期限が切れました。再ログインしてください。", 401)
            return redirect(url_for("admin_login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


@app.context_processor
def inject_globals():
    """すべてのテンプレートで使える値。"""
    return {
        **get_settings(),
        "default_home_question": DEFAULT_HOME_QUESTION,
        "is_admin": session.get("is_admin", False),
        "default_password": ADMIN_PASSWORD == "admin",
        "media_ext": "動画（%s）と画像（%s）" % (" ".join(VIDEO_TYPES), " ".join(IMAGE_TYPES)),
        "asset_url": asset_url,
        "csrf_token": csrf_token,
    }


# =============================================================================
# 3. データベース（SQLite）
# =============================================================================
SCHEMA = """
CREATE TABLE IF NOT EXISTS nodes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_id   INTEGER REFERENCES nodes(id) ON DELETE CASCADE,
    label       TEXT    NOT NULL,              -- ボタンに表示する文言
    title       TEXT    NOT NULL DEFAULT '',   -- 動画手順書: 画面上部に出す全体タイトル
    question    TEXT    NOT NULL DEFAULT '',   -- 分岐: 選択肢の上に表示する質問文
    description TEXT    NOT NULL DEFAULT '',   -- ボタン下・画面上部に出す補足
    kind        TEXT    NOT NULL DEFAULT 'branch' CHECK (kind IN ('branch', 'manual')),
    sort_order  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS steps (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    node_id        INTEGER NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    title          TEXT    NOT NULL,
    comment        TEXT    NOT NULL DEFAULT '',
    media_path     TEXT,                       -- 動画フォルダの中の動画・画像（アプリ内は相対パス、それ以外はサーバー上の絶対パス）
    video_filename TEXT,                       -- 旧バージョンでアップロードした動画（instance/uploads）
    sort_order     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_nodes_parent ON nodes(parent_id);
CREATE INDEX IF NOT EXISTS idx_steps_node ON steps(node_id);
"""


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(str(DB_PATH))
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """テーブルを用意する。旧バージョンの DB には足りない列を足し、空ならサンプルを入れる。"""
    with app.app_context():
        db = get_db()
        db.executescript(SCHEMA)

        def columns(table):
            return [r[1] for r in db.execute(f"PRAGMA table_info({table})")]

        if "title" not in columns("nodes"):
            db.execute("ALTER TABLE nodes ADD COLUMN title TEXT NOT NULL DEFAULT ''")
        if "media_path" not in columns("steps"):
            db.execute("ALTER TABLE steps ADD COLUMN media_path TEXT")
            if "video_path" in columns("steps"):  # 動画だけを扱っていた頃の列。中身を引き継ぐ
                db.execute("UPDATE steps SET media_path = video_path")
        if db.execute("SELECT COUNT(*) FROM nodes").fetchone()[0] == 0:
            seed_sample(db)
        db.commit()


def seed_sample(db):
    """初回起動時のサンプルデータ（出張申請システム）。"""
    head = [
        ("システムにログイン", "社内ポータルから「出張申請システム」を開き、社員番号とパスワードでログインします。"),
        ("新規申請を作成", "画面左のメニューから「新規申請」をクリックします。"),
    ]
    tail = [
        ("内容を確認して申請", "入力内容を確認し、「申請する」ボタンを押します。\n承認者にメールで通知されます。"),
    ]

    def manual(label, title, steps, description=""):
        return {"label": label, "kind": "manual", "title": title, "description": description,
                "steps": head + steps + tail}

    tree = [{
        "label": "出張申請システム", "question": "出張の種類を選んでください", "description": "出張申請の登録方法",
        "children": [
            {"label": "国内出張", "question": "日帰りですか？宿泊を伴いますか？", "children": [
                manual("日帰り", "国内出張（日帰り）の申請手順", [
                    ("出張情報を入力", "区分で「国内・日帰り」を選び、日付・行き先・目的を入力します。"),
                    ("交通費を入力", "経路検索ボタンから経路を選択すると運賃が自動入力されます。"),
                ], description="宿泊を伴わない国内出張"),
                {"label": "宿泊", "question": "宿泊数を選んでください", "children": [
                    manual("1泊", "国内出張（1泊）の申請手順", [
                        ("出張情報を入力", "区分で「国内・宿泊」を選び、宿泊数に「1」を入力します。"),
                        ("宿泊先を入力", "宿泊先のホテル名と宿泊費を入力します。\n上限額を超える場合は理由欄の記入が必要です。"),
                    ]),
                    manual("2泊以上", "国内出張（2泊以上）の申請手順", [
                        ("出張情報を入力", "区分で「国内・宿泊」を選び、宿泊数を入力します。"),
                        ("日程表を添付", "2泊以上の場合は日程表（PDF/Excel）の添付が必須です。"),
                        ("宿泊先を入力", "宿泊ごとに「行を追加」でホテル名と宿泊費を入力します。"),
                    ]),
                ]},
            ]},
            {"label": "海外出張", "question": "渡航先の地域を選んでください", "description": "事前に渡航届の提出が必要です",
             "children": [
                 manual(region, "海外出張（%s）の申請手順" % region, [
                     ("出張情報を入力", "区分で「海外」を選び、渡航先（%s）と日程を入力します。" % region),
                     ("渡航届を添付", "危機管理部へ提出済みの渡航届を添付します。"),
                 ]) for region in ("アジア", "北米・欧州", "その他の地域")
             ]},
        ],
    }]

    def insert(parent_id, items):
        for order, item in enumerate(items):
            node_id = db.execute(
                "INSERT INTO nodes (parent_id, label, title, question, description, kind, sort_order)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (parent_id, item["label"], item.get("title", ""), item.get("question", ""),
                 item.get("description", ""), item.get("kind", "branch"), order)).lastrowid
            db.executemany("INSERT INTO steps (node_id, title, comment, sort_order) VALUES (?, ?, ?, ?)",
                           [(node_id, title, comment, i) for i, (title, comment) in enumerate(item.get("steps", []))])
            insert(node_id, item.get("children", []))

    insert(None, tree)


# ---- 設定（settings テーブル）------------------------------------------------
def set_setting(key, value):
    """設定を保存する。空の値を渡すと消す（＝既定値に戻る）。"""
    db = get_db()
    if value:
        db.execute("INSERT INTO settings (key, value) VALUES (?, ?)"
                   " ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))
    else:
        db.execute("DELETE FROM settings WHERE key = ?", (key,))


def get_settings():
    """管理画面で変更できる表示用の設定。未設定の項目は既定値（タイトルは環境変数 APP_TITLE）。"""
    if "settings" not in g:
        saved = {r["key"]: r["value"] for r in get_db().execute("SELECT key, value FROM settings")}
        g.settings = {
            "app_title": saved.get("app_title") or APP_TITLE,
            "home_question": saved.get("home_question") or DEFAULT_HOME_QUESTION,
        }
    return g.settings


# ---- 項目（nodes）とステップ（steps）----------------------------------------
def next_sort(table, column, value):
    """同じ親の中で、末尾に追加するときの並び順。"""
    row = get_db().execute(f"SELECT MAX(sort_order) FROM {table} WHERE {column} IS ?", (value,)).fetchone()
    return 0 if row[0] is None else row[0] + 1


def fetch_node(node_id):
    node = get_db().execute("SELECT * FROM nodes WHERE id = ?", (node_id,)).fetchone()
    if node is None:
        abort(404)
    return node


def fetch_children(parent_id):
    """parent_id の直下の項目。None ならトップ画面の項目。"""
    return get_db().execute("SELECT * FROM nodes WHERE parent_id IS ? ORDER BY sort_order, id",
                            (parent_id,)).fetchall()


def fetch_step(step_id):
    step = get_db().execute("SELECT * FROM steps WHERE id = ?", (step_id,)).fetchone()
    if step is None:
        abort(404)
    return step


def fetch_steps(node_id):
    return get_db().execute("SELECT * FROM steps WHERE node_id = ? ORDER BY sort_order, id",
                            (node_id,)).fetchall()


def node_path(node):
    """最初の入り口から node までの項目の並び。"""
    db = get_db()
    path, seen = [node], {node["id"]}
    while path[0]["parent_id"] is not None:
        parent = db.execute("SELECT * FROM nodes WHERE id = ?", (path[0]["parent_id"],)).fetchone()
        if parent is None or parent["id"] in seen:
            break
        path.insert(0, parent)
        seen.add(parent["id"])
    return path


def descendant_ids(node_id):
    """node_id 自身を含む、配下すべての項目の id。"""
    db = get_db()
    result, queue = {node_id}, [node_id]
    while queue:
        for row in db.execute("SELECT id FROM nodes WHERE parent_id = ?", (queue.pop(),)):
            if row["id"] not in result:
                result.add(row["id"])
                queue.append(row["id"])
    return result


def auto_title(path):
    """動画手順書のタイトルが未入力のときに使う、選択経路から組み立てたタイトル。"""
    return " / ".join(n["label"] for n in path) + " の手順"


# =============================================================================
# 4. 動画フォルダ（共有ファイルサーバーのマウント先など）
#
#   - 動画・画像は「登録された動画フォルダ」の中にあるものだけを扱う
#     （env の VIDEO_DIRS ＋ 管理画面から追加した分）
#   - 画面からはフォルダを 1 階層ずつ辿って選ぶ。登録フォルダの外は、パスを直接渡されても開かない
#   - シンボリックリンクや .. で登録フォルダの外に出ようとしたら拒否（実パスで比べる）
#   - 「ファイルが無い」のか「マウントされていない・権限がない」のかを画面で切り分けられるよう、
#     フォルダごとの状態を返す
#   - 動画フォルダの中身は **読むだけ**。作成・変更・削除はしない
#
#   ここの関数は Flask に依存しない。引数は
#     extra … 管理画面から追加したフォルダのパス一覧（文字列）
#     roots … allowed_dirs(extra) の結果（実際に読んでよいフォルダ）
# =============================================================================
class FolderError(Exception):
    """画面にそのまま出せる日本語メッセージつきのエラー。"""


def is_noise(name):
    """共有フォルダに必ず混ざる、開いても意味の無いファイル・フォルダ。

    ~$xxx … Office で開いている間だけできるロックファイル
    .DS_Store / desktop.ini / Thumbs.db … OS が勝手に作るもの
    """
    return (name.startswith("~$") or name.startswith(".")
            or name.lower() in ("desktop.ini", "thumbs.db", "$recycle.bin", "system volume information"))


def configured_dirs(extra):
    """登録されている動画フォルダ（どこで設定されたかつき）。"""
    out = [{"path": d, "key": "", "source": "env", "removable": False} for d in ENV_DIRS]
    # key … 保存してある文字列そのもの（画面から外すときの目印）
    out += [{"path": _abs(s), "key": s, "source": "ui", "removable": True} for s in extra]
    return out


def allowed_dirs(extra):
    """実際に読み込みを許可するフォルダ（実パス。重複は除く）。"""
    out = []
    for entry in configured_dirs(extra):
        try:
            real = entry["path"].resolve()
        except (OSError, RuntimeError):
            continue
        if real not in out:
            out.append(real)
    return out


def dir_status(extra):
    """登録フォルダごとの状態。

    本番ではネットワークマウント（/mnt/... など）を指すため、
    「マウントされていない」「権限がない」を画面で見分けられるようにする。
    """
    rows = []
    for entry in configured_dirs(extra):
        info = {"path": str(entry["path"]), "key": entry["key"], "real": "", "status": "", "ok": False,
                "source": entry["source"], "removable": entry["removable"]}
        try:
            real = entry["path"].resolve()
            info["real"] = str(real)
            if not real.exists():
                info["status"] = "見つかりません（マウントされていない可能性があります）"
            elif not real.is_dir():
                info["status"] = "フォルダではありません"
            else:
                next(real.iterdir(), None)  # 読めるかどうかを実際に試す
                info["status"] = "利用できます"
                info["ok"] = True
        except PermissionError:
            info["status"] = "読み取り権限がありません"
        except (OSError, RuntimeError) as e:
            info["status"] = "アクセスできません（%s）" % (getattr(e, "strerror", None) or e)
        rows.append(info)
    return rows


def check_new_dir(raw, extra):
    """画面から追加しようとしているフォルダを確かめ、登録する実パスを返す。"""
    if not DIRS_EDITABLE:
        raise FolderError("画面からのフォルダ追加は無効化されています（VIDEO_DIRS_EDITABLE）。")
    text = (raw or "").strip().strip('"')
    if not text:
        raise FolderError("フォルダのパスを入力してください。")
    try:
        real = _abs(text).resolve(strict=True)
    except (OSError, RuntimeError):
        raise FolderError("見つかりません: %s（マウントされているか確認してください）" % text) from None
    if not real.is_dir():
        raise FolderError("フォルダではありません: %s" % real)
    if real.parent == real:  # ルートを丸ごと許可すると、読める範囲が広すぎて事故のもとになる
        raise FolderError("ドライブ/ファイルシステムのルートは指定できません。動画用のフォルダを指定してください。")
    try:
        next(real.iterdir(), None)
    except PermissionError:
        raise FolderError("読み取り権限がありません: %s" % real) from None
    except OSError as e:
        raise FolderError("アクセスできません: %s（%s）" % (real, e.strerror or e)) from None
    if real in allowed_dirs(extra):
        raise FolderError("そのフォルダは既に登録されています。")
    return real


def _root_of(real, roots):
    """real を含む登録フォルダ。どの登録フォルダの中でもなければ None。"""
    return next((d for d in roots if real == d or d in real.parents), None)


def media_kind(name):
    """ファイル名から "video" か "image"。"""
    return "image" if os.path.splitext(name)[1].lower() in IMAGE_TYPES else "video"


def real_media(path, roots):
    """登録フォルダの中にある動画・画像ファイルなら、その実パス（文字列）。そうでなければ None。"""
    try:
        real = Path(path).resolve(strict=True)
        if not real.is_file() or is_noise(real.name):
            return None
    except (OSError, RuntimeError, ValueError, TypeError):
        return None
    if real.suffix.lower() not in MEDIA_TYPES:  # 大小は無視（.MP4 と .mp4 が混在しうる）
        return None
    return str(real) if _root_of(real, roots) else None


def display_name(path, roots):
    """画面に出す短い名前（登録フォルダ名からの位置）。例: 動画手順/出張申請/01_ログイン.mp4"""
    path = Path(path)
    root = _root_of(path, roots)
    if root is None:
        return path.name
    return "/".join((root.name or str(root),) + path.relative_to(root).parts)


def browse(path, roots):
    """フォルダを 1 階層ぶん開く。path を省略すると登録フォルダの一覧を返す。"""
    if not path:
        dirs = []
        for d in roots:
            try:
                if d.is_dir():
                    dirs.append({"path": str(d), "name": str(d)})
            except OSError:
                continue
        return {"path": "", "parent": None, "dirs": dirs, "files": [], "crumbs": [], "truncated": False}

    try:
        here = Path(path).resolve(strict=True)
        root = _root_of(here, roots) if here.is_dir() else None
    except (OSError, RuntimeError, ValueError, TypeError):
        root = None
    if root is None:
        raise FolderError("そのフォルダは開けません（登録された動画フォルダの外か、見つかりません）。")

    try:
        entries = sorted(here.iterdir(), key=lambda p: natural_key(p.name))
    except PermissionError:
        raise FolderError("読み取り権限がありません: %s" % here) from None
    except OSError as e:
        raise FolderError("開けませんでした: %s（%s）" % (here, e.strerror or e)) from None

    dirs, files, truncated = [], [], False
    for p in entries:
        try:
            if is_noise(p.name):
                continue
            if p.is_dir():
                dirs.append({"path": str(p), "name": p.name})
            elif p.suffix.lower() in MEDIA_TYPES:
                if len(files) >= MAX_LIST:
                    truncated = True
                    continue
                st = p.stat()
                files.append({"path": str(p), "name": p.name, "kind": media_kind(p.name), "size": st.st_size,
                              "mtime": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")})
        except OSError:
            continue  # 権限の無いもの・壊れたリンクは飛ばす

    # パンくず。登録フォルダより上には遡らせない（登録フォルダ自身の「上」は登録フォルダの一覧＝空文字）
    crumbs, cur = [{"path": str(root), "name": str(root)}], root
    for part in here.relative_to(root).parts:
        cur = cur / part
        crumbs.append({"path": str(cur), "name": part})
    return {"path": str(here), "parent": "" if here == root else str(here.parent),
            "dirs": dirs, "files": files, "crumbs": crumbs, "truncated": truncated}


# =============================================================================
# 5. ステップと動画・画像の結び付け
# =============================================================================
def video_dirs_extra():
    """管理画面から追加した動画フォルダ（settings の video_dirs に JSON で保存）。"""
    if "video_dirs_extra" not in g:
        row = get_db().execute("SELECT value FROM settings WHERE key = 'video_dirs'").fetchone()
        try:
            items = json.loads(row["value"]) if row else []
        except ValueError:
            items = []
        g.video_dirs_extra = [str(x) for x in items if str(x).strip()] if isinstance(items, list) else []
    return g.video_dirs_extra


def save_video_dirs(items):
    set_setting("video_dirs", json.dumps(items, ensure_ascii=False))
    get_db().commit()
    g.pop("video_dirs_extra", None)
    g.pop("video_roots", None)


def video_roots():
    """読んでよい動画フォルダ。1 リクエストで 1 回だけ求める。"""
    if "video_roots" not in g:
        g.video_roots = allowed_dirs(video_dirs_extra())
    return g.video_roots


def video_dirs_payload():
    return {"dirs": dir_status(video_dirs_extra()), "editable": DIRS_EDITABLE}


def stored_path(real):
    """DB に保存する形。アプリのフォルダの中（videos/ など）は相対パスにしておく。

    こうしておくと、アプリのフォルダごと別の場所や別の OS（Windows → Linux）へ移しても
    そのまま表示できる。共有フォルダなど外の場所は、サーバー上の絶対パスのまま保存する。
    """
    try:
        return Path(real).relative_to(BASE_DIR).as_posix()
    except ValueError:  # アプリのフォルダの外
        return real


def full_path(stored):
    """stored_path の逆。相対パスはアプリのフォルダから数える。"""
    return stored if os.path.isabs(stored) else str(BASE_DIR.joinpath(*stored.split("/")))


def checked_media_path(raw):
    """画面から送られてきたファイルのパスを確かめ、保存する形にして返す。選べないものなら ValueError。"""
    real = real_media(raw, video_roots())
    if real is None:
        raise ValueError("そのファイルは選べません（登録された動画フォルダの外にあるか、動画・画像ではないか、見つかりません）。")
    return stored_path(real)


def step_media(step):
    """ステップの動画・画像の状態。

    url（表示できるとき）/ kind（"video" か "image"）/ name（画面に出す場所）/ missing（登録済みだが開けない）
    """
    if step["media_path"]:
        path = full_path(step["media_path"])
        kind = media_kind(path)
        real = real_media(path, video_roots())
        if real:
            return {"url": url_for("step_file", step_id=step["id"]), "kind": kind,
                    "name": display_name(real, video_roots()), "path": real, "missing": False}
        return {"url": None, "kind": kind, "name": os.path.basename(path.replace("\\", "/")),
                "path": path, "missing": True}
    if step["video_filename"]:  # 旧バージョンでアップロードした動画
        return {"url": url_for("uploaded_video", filename=step["video_filename"]), "kind": "video",
                "name": "以前アップロードした動画", "path": "", "missing": False}
    return {"url": None, "kind": None, "name": "", "path": "", "missing": False}


def delete_uploaded(filename):
    """旧バージョンでアップロードした動画（instance/uploads）を消す。動画フォルダのファイルには触らない。"""
    if not filename:
        return
    try:
        os.remove(os.path.join(str(UPLOAD_DIR), os.path.basename(filename)))
    except FileNotFoundError:
        pass
    except OSError as e:  # 使用中などで消せなくても、設定の変更は止めない
        app.logger.warning("アップロード済みの動画を削除できませんでした: %s（%s）", filename, e)


# =============================================================================
# 6. 利用者画面
# =============================================================================
@app.route("/")
def home():
    return render_template("nav.html", node=None, children=fetch_children(None))


@app.route("/n/<int:node_id>")
def view_node(node_id):
    node = fetch_node(node_id)
    path = node_path(node)  # path[0] が最初の入り口。画面に常時表示する
    if node["kind"] == "branch":
        return render_template("nav.html", node=node, entry=path[0], flow=path[1:],
                               children=fetch_children(node_id))

    steps = []
    for s in fetch_steps(node_id):
        media = step_media(s)
        steps.append({"id": s["id"], "title": s["title"], "comment": s["comment"], "media_url": media["url"],
                      "media_kind": media["kind"], "media_missing": media["missing"]})
    # 最初のステップで「前へ」を押したときに戻る、直前の選択画面
    back_url = url_for("view_node", node_id=path[-2]["id"]) if len(path) > 1 else url_for("home")
    return render_template("manual.html", node=node, entry=path[0], steps=steps, back_url=back_url,
                           title=node["title"] or auto_title(path))


@app.route("/file/<int:step_id>")
def step_file(step_id):
    """ステップに割り当てた動画・画像を、動画フォルダから直接配信する（コピーは持たない）。

    URL にはパスを出さず、ステップ番号で引く。配信のたびに「登録された動画フォルダの中か」を
    確かめるので、フォルダの登録を外した後や、リンクで外へ出る細工をされたファイルは配信しない。
    conditional=True により、動画のシーク（Range 要求）と、差し替え後の再取得（更新日時の確認）に対応する。
    """
    stored = fetch_step(step_id)["media_path"]
    real = real_media(full_path(stored), video_roots()) if stored else None
    if real is None:
        abort(404)
    return send_file(real, mimetype=MEDIA_TYPES[os.path.splitext(real)[1].lower()], conditional=True)


@app.route("/media/<path:filename>")
def uploaded_video(filename):
    """旧バージョンでアップロードした動画。"""
    return send_from_directory(str(UPLOAD_DIR), filename, conditional=True)


# =============================================================================
# 7. 管理画面（1 画面エディタ。左: フロー全体 / 右: 選択中の項目）
# =============================================================================
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        if secrets.compare_digest(request.form.get("password", ""), ADMIN_PASSWORD):
            session["is_admin"] = True
            flash("ログインしました")
            # ログイン後の戻り先は管理画面の中だけ（外部サイトへ飛ばされないように）
            target = request.args.get("next") or ""
            if not target.startswith("/admin") or target.startswith("//"):
                target = url_for("admin_index")
            return redirect(target)
        flash("パスワードが違います", "error")
    return render_template("admin/login.html")


@app.post("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    flash("ログアウトしました")
    return redirect(url_for("home"))


@app.route("/admin")
@admin_required
def admin_index():
    return render_editor(None)


@app.route("/admin/nodes/<int:node_id>")
@admin_required
def admin_node(node_id):
    return render_editor(fetch_node(node_id))


def render_editor(node):
    """node を編集対象にしたエディタ画面。None ならトップ画面（ホーム）の編集。"""
    db = get_db()
    tree = {}  # 親の id → 子の項目（左のツリー用）
    for n in db.execute("SELECT * FROM nodes ORDER BY sort_order, id"):
        tree.setdefault(n["parent_id"], []).append(n)
    # 手順書ごとのステップ数と、動画・画像が付いているステップ数（未完成の「!」を出すため）
    stats = {r["node_id"]: r for r in db.execute(
        "SELECT node_id, COUNT(*) AS cnt,"
        " SUM(media_path IS NOT NULL OR video_filename IS NOT NULL) AS filled"
        " FROM steps GROUP BY node_id")}
    node_id = node["id"] if node else None
    path = node_path(node) if node else []
    is_manual = bool(node) and node["kind"] == "manual"
    return render_template(
        "admin/editor.html", node=node, path=path, tree=tree, stats=stats,
        children=[] if is_manual else tree.get(node_id, []),
        steps=[dict(s, media=step_media(s)) for s in fetch_steps(node_id)] if is_manual else [],
        parent_options=branch_options(descendant_ids(node_id)) if node else [],
        fallback_title=auto_title(path) if is_manual else "",
        video_dirs=None if node else video_dirs_payload())


def branch_options(exclude_ids):
    """移動先として選べる分岐の (id, 「A → B」形式の場所) 一覧。"""
    nodes = {n["id"]: n for n in get_db().execute("SELECT id, parent_id, label, kind FROM nodes")}

    def location(n):
        parts, seen = [], set()
        while n is not None and n["id"] not in seen:
            seen.add(n["id"])
            parts.insert(0, n["label"])
            n = nodes.get(n["parent_id"])
        return " → ".join(parts)

    options = [(n["id"], location(n)) for n in nodes.values()
               if n["kind"] == "branch" and n["id"] not in exclude_ids]
    return sorted(options, key=lambda o: natural_key(o[1]))


# =============================================================================
# 8. 管理画面の API（すべて POST。成功は JSON、失敗は {"error": メッセージ}）
# =============================================================================
# ---- 項目 --------------------------------------------------------------------
@app.post("/admin/api/nodes")
@admin_required
def api_node_create():
    parent_id = request.form.get("parent_id", type=int)
    label = request.form.get("label", "").strip()
    kind = request.form.get("kind", "branch")
    if parent_id is not None and fetch_node(parent_id)["kind"] != "branch":
        return api_error("動画手順書の下には選択肢を追加できません")
    if kind not in KINDS:
        return api_error("種類が不正です")
    if not label:
        return api_error("ボタン名を入力してください")
    db = get_db()
    node_id = db.execute("INSERT INTO nodes (parent_id, label, kind, sort_order) VALUES (?, ?, ?, ?)",
                         (parent_id, label, kind, next_sort("nodes", "parent_id", parent_id))).lastrowid
    db.commit()
    return jsonify(id=node_id, url=url_for("admin_node", node_id=node_id))


@app.post("/admin/api/nodes/<int:node_id>")
@admin_required
def api_node_update(node_id):
    """送られてきた項目だけを更新する（文言 / 種類 / 移動）。"""
    db = get_db()
    node = fetch_node(node_id)
    form = request.form
    updates = {key: form[key].strip() for key in ("label", "question", "description", "title") if key in form}
    if "label" in updates and not updates["label"]:
        return api_error("ボタン名は空にできません")

    if "kind" in form and form["kind"] != node["kind"]:
        if form["kind"] not in KINDS:
            return api_error("種類が不正です")
        if form["kind"] == "manual" and fetch_children(node_id):
            return api_error("選択肢が残っているため「動画手順書」に変更できません")
        if form["kind"] == "branch" and fetch_steps(node_id):
            return api_error("ステップが残っているため「分岐」に変更できません")
        updates["kind"] = form["kind"]

    if "parent_id" in form:  # 配下ごと別の場所へ移動（空ならトップ画面へ）
        parent_id = int(form["parent_id"]) if form["parent_id"].isdigit() else None
        if parent_id != node["parent_id"]:
            if parent_id is not None:
                if parent_id in descendant_ids(node_id):
                    return api_error("自分自身や配下の項目の中には移動できません")
                parent = db.execute("SELECT kind FROM nodes WHERE id = ?", (parent_id,)).fetchone()
                if parent is None or parent["kind"] != "branch":
                    return api_error("移動先には「分岐」の項目を指定してください")
            updates["parent_id"] = parent_id
            updates["sort_order"] = next_sort("nodes", "parent_id", parent_id)

    if updates:
        columns = ", ".join(f"{k} = ?" for k in updates)  # 列名は上で決めた固定のものだけ
        db.execute(f"UPDATE nodes SET {columns} WHERE id = ?", list(updates.values()) + [node_id])
        db.commit()
    return jsonify(ok=True)


@app.post("/admin/api/nodes/<int:node_id>/delete")
@admin_required
def api_node_delete(node_id):
    """項目を配下ごと削除する。動画フォルダの中のファイルは消さない。"""
    db = get_db()
    node = fetch_node(node_id)
    ids = list(descendant_ids(node_id))
    marks = ",".join("?" * len(ids))
    uploaded = [r["video_filename"] for r in db.execute(
        f"SELECT video_filename FROM steps WHERE node_id IN ({marks})", ids)]
    db.execute(f"DELETE FROM steps WHERE node_id IN ({marks})", ids)
    db.execute("DELETE FROM nodes WHERE id = ?", (node_id,))  # 配下は ON DELETE CASCADE で消える
    db.commit()
    for filename in uploaded:
        delete_uploaded(filename)
    if node["parent_id"] is not None:
        return jsonify(redirect=url_for("admin_node", node_id=node["parent_id"]))
    return jsonify(redirect=url_for("admin_index"))


def apply_order(table, current_rows):
    """フォームの ids（カンマ区切り）の順に sort_order を振り直す。"""
    try:
        ids = [int(x) for x in request.form.get("ids", "").split(",") if x]
    except ValueError:
        return api_error("並び順が不正です")
    if sorted(ids) != sorted(r["id"] for r in current_rows):
        return api_error("他の画面で内容が変更されています。再読み込みしてください", 409)
    db = get_db()
    db.executemany(f"UPDATE {table} SET sort_order = ? WHERE id = ?", list(enumerate(ids)))
    db.commit()
    return jsonify(ok=True)


@app.post("/admin/api/nodes/order")
@admin_required
def api_node_order():
    return apply_order("nodes", fetch_children(request.form.get("parent_id", type=int)))


# ---- ステップ ----------------------------------------------------------------
@app.post("/admin/api/nodes/<int:node_id>/steps")
@admin_required
def api_step_create(node_id):
    """ステップを追加する。media_path を複数渡すと、ファイル 1 つ = 1 ステップでまとめて追加する。"""
    if fetch_node(node_id)["kind"] != "manual":
        return api_error("ステップは「動画手順書」にだけ追加できます")
    form = request.form
    try:
        paths = [checked_media_path(p) for p in form.getlist("media_path") if p.strip()]
    except ValueError as e:
        return api_error(str(e))

    if paths:  # タイトルはファイル名。ファイル名順（01_, 02_, …）に並べる
        paths.sort(key=lambda p: natural_key(os.path.basename(p)))
        new_steps = [(os.path.splitext(os.path.basename(p))[0], "", p) for p in paths]
    else:      # 動画・画像なしのステップを 1 つ
        title = form.get("title", "").strip() or f"ステップ {len(fetch_steps(node_id)) + 1}"
        new_steps = [(title, form.get("comment", "").strip(), None)]

    db = get_db()
    first = next_sort("steps", "node_id", node_id)
    ids = [db.execute("INSERT INTO steps (node_id, title, comment, media_path, sort_order) VALUES (?, ?, ?, ?, ?)",
                      (node_id, title, comment, path, first + offset)).lastrowid
           for offset, (title, comment, path) in enumerate(new_steps)]
    db.commit()
    return jsonify(ids=ids)


@app.post("/admin/api/steps/<int:step_id>")
@admin_required
def api_step_update(step_id):
    """送られてきた項目だけを更新する（タイトル / コメント / 動画・画像の割り当て・解除）。"""
    step = fetch_step(step_id)
    form = request.form
    title = form["title"].strip() if "title" in form else step["title"]
    comment = form["comment"].strip() if "comment" in form else step["comment"]
    if not title:
        return api_error("ステップのタイトルは空にできません")

    path, uploaded = step["media_path"], step["video_filename"]
    if form.get("media_path"):
        try:
            path = checked_media_path(form["media_path"])
        except ValueError as e:
            return api_error(str(e))
    elif form.get("remove_media"):
        path = None
    if path != step["media_path"] or form.get("remove_media"):
        delete_uploaded(uploaded)  # 旧バージョンの動画が付いていたら入れ替える
        uploaded = None

    db = get_db()
    db.execute("UPDATE steps SET title = ?, comment = ?, media_path = ?, video_filename = ? WHERE id = ?",
               (title, comment, path, uploaded, step_id))
    db.commit()
    return jsonify(ok=True)


@app.post("/admin/api/steps/<int:step_id>/delete")
@admin_required
def api_step_delete(step_id):
    step = fetch_step(step_id)
    db = get_db()
    db.execute("DELETE FROM steps WHERE id = ?", (step_id,))
    db.commit()
    delete_uploaded(step["video_filename"])
    return jsonify(ok=True)


@app.post("/admin/api/steps/order")
@admin_required
def api_step_order():
    node_id = request.form.get("node_id", type=int)
    if node_id is None:
        return api_error("手順書が指定されていません")
    return apply_order("steps", fetch_steps(node_id))


# ---- 動画フォルダ ------------------------------------------------------------
@app.get("/admin/api/video-dirs")
@admin_required
def api_video_dirs():
    return jsonify(video_dirs_payload())


@app.post("/admin/api/video-dirs")
@admin_required
def api_video_dirs_edit():
    """動画フォルダの追加・削除（読める範囲が変わる操作）。"""
    action, raw = request.form.get("action"), request.form.get("path", "")
    extra = list(video_dirs_extra())
    try:
        if action == "remove":
            if not DIRS_EDITABLE:
                raise FolderError("画面からのフォルダ変更は無効化されています。")
            if raw not in extra:
                raise FolderError("このフォルダは外せませんでした（環境変数で決めたフォルダ、または一覧にありません）。")
            extra.remove(raw)
        else:
            extra.append(str(check_new_dir(raw, extra)))
    except FolderError as e:
        return api_error(str(e))
    save_video_dirs(extra)
    return jsonify(ok=True, **video_dirs_payload())


@app.post("/admin/api/video-dirs/browse")
@admin_required
def api_video_dirs_browse():
    """動画フォルダを 1 階層ぶん開く（フォルダを辿って動画・画像を選ぶ画面用）。"""
    path = request.form.get("path") or None
    try:
        data = browse(path, video_roots())
    except FolderError as e:
        return api_error(str(e))
    if not path:  # 一覧に出せないフォルダ（マウントされていない等）は理由を添える
        data["problems"] = [d for d in dir_status(video_dirs_extra()) if not d["ok"]]
    return jsonify(data)


# ---- 設定（アプリのタイトル・トップ画面の質問文）------------------------------
@app.post("/admin/api/settings")
@admin_required
def api_settings_update():
    for key in ("app_title", "home_question"):
        if key not in request.form:
            continue
        value = request.form[key].strip()
        if key == "app_title" and not value:
            return api_error("アプリのタイトルは空にできません")
        set_setting(key, value)  # 質問文は、空にすると既定の文言に戻る
    get_db().commit()
    g.pop("settings", None)
    return jsonify(ok=True, **get_settings())


# =============================================================================
# 9. エラー / サンプル動画 / 起動
# =============================================================================
def error_response(code, message):
    if is_xhr():
        return api_error(message, code)
    return render_template("error.html", code=code, message=message), code


@app.errorhandler(400)
def bad_request(e):
    return error_response(400, e.description)


@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", code=404,
                           message="ページが見つかりません。項目が削除された可能性があります。"), 404


@app.errorhandler(413)
def too_large(e):
    return error_response(413, "送信されたデータが大きすぎます")


@app.cli.command("sample-videos")
@click.option("--all", "redo", is_flag=True, help="動画・画像が登録済みのステップも作り直す")
def make_sample_videos(redo):
    """動画・画像が未登録のステップすべてに、サンプル動画を作って割り当てる。

    使い方:  flask sample-videos        （--all を付けると、登録済みのステップも作り直す）

    架空の申請画面を操作している風の 6 秒のアニメーション。videos/サンプル動画/<手順書名>/ に
    「01_ステップ名.mp4」の形で作る（共有フォルダなど、ほかの動画フォルダには書き込まない）。
    必要なライブラリ: pillow, numpy, imageio, imageio-ffmpeg
    """
    import imageio
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    W, H, FPS, SECONDS = 1280, 720, 12, 6
    font_dir = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts")

    def font(size, bold=False):
        for name in (("meiryob.ttc", "YuGothB.ttc") if bold else ("meiryo.ttc", "YuGothM.ttc")):
            if os.path.exists(os.path.join(font_dir, name)):
                return ImageFont.truetype(os.path.join(font_dir, name), size)
        return ImageFont.load_default()

    f_bar, f_menu, f_step, f_title = font(24, True), font(20), font(20, True), font(40, True)
    f_label, f_btn, f_mark = font(20), font(22, True), font(26, True)
    navy, side, bg, card, line = (43, 76, 126), (236, 240, 247), (246, 248, 252), (255, 255, 255), (218, 224, 234)
    text, muted, blue, fill = (40, 48, 62), (130, 140, 155), (52, 120, 220), (196, 214, 245)
    menu = ["ホーム", "新規申請", "申請一覧", "承認待ち", "設定"]
    fields = ["申請区分", "日付", "行き先", "目的"]

    def base_frame(entry, manual, step_no, total, title):
        """動かない部分（架空の申請システムの画面）を描く。"""
        img = Image.new("RGB", (W, H), bg)
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, W, 60], fill=navy)
        d.text((24, 15), f"{entry}（サンプル画面）", font=f_bar, fill="white")
        d.rectangle([0, 60, 220, H], fill=side)
        for i, item in enumerate(menu):
            y = 90 + i * 52
            if i == 1:
                d.rounded_rectangle([12, y - 8, 208, y + 36], 8, fill=(214, 226, 246))
            d.text((32, y), item, font=f_menu, fill=navy if i == 1 else text)
        d.rounded_rectangle([250, 86, W - 30, H - 30], 16, fill=card, outline=line, width=2)
        d.rounded_rectangle([282, 112, 282 + 150, 148], 18, fill=blue)
        d.text((300, 117), f"STEP {step_no} / {total}", font=f_step, fill="white")
        d.text((282, 164), title, font=f_title, fill=text)
        d.text((284, 222), manual, font=f_label, fill=muted)
        for i, label in enumerate(fields):
            y = 280 + i * 74
            d.text((284, y + 12), label, font=f_label, fill=text)
            d.rounded_rectangle([420, y, 1000, y + 50], 10, fill=(250, 251, 253), outline=line, width=2)
        d.text((W - 220, H - 76), "サンプル動画", font=f_mark, fill=(205, 212, 224))
        return img

    def ease(t):
        t = max(0.0, min(1.0, t))
        return t * t * (3 - 2 * t)

    def draw_cursor(d, x, y):
        pts = [(x, y), (x, y + 30), (x + 8, y + 23), (x + 14, y + 36), (x + 19, y + 34), (x + 13, y + 21), (x + 23, y + 21)]
        d.polygon(pts, fill="white", outline=(20, 20, 20))
        d.line(pts + [pts[0]], fill=(20, 20, 20), width=2)

    def render(path, entry, manual, step_no, total, title):
        base = base_frame(entry, manual, step_no, total, title)
        button = (1010, 590, 1190, 646)  # 「次へ」ボタン
        start, target = (330 + (step_no * 97) % 500, 640), (1100, 618)
        frames = FPS * SECONDS
        writer = imageio.get_writer(path, fps=FPS, codec="libx264", quality=6, pixelformat="yuv420p",
                                    macro_block_size=16, ffmpeg_params=["-movflags", "+faststart"])
        try:
            for f in range(frames):
                t = f / (frames - 1)
                img = base.copy()
                d = ImageDraw.Draw(img)
                for i in range(len(fields)):  # 入力欄が順に埋まっていく
                    p = ease((t - 0.08 - i * 0.13) / 0.14)
                    if p > 0:
                        y = 280 + i * 74
                        d.rounded_rectangle([434, y + 14, 434 + int((300 + i * 60) * p), y + 36], 8, fill=fill)
                move = ease((t - 0.62) / 0.22)  # 最後にカーソルが「次へ」へ動いてクリック
                clicked = t > 0.88
                d.rounded_rectangle(button, 12, fill=(36, 92, 180) if clicked else blue)
                d.text((button[0] + 62, button[1] + 13), "次へ", font=f_btn, fill="white")
                cx = start[0] + (target[0] - start[0]) * move
                cy = start[1] + (target[1] - start[1]) * move
                if clicked:
                    r = 14 + int((t - 0.88) / 0.12 * 26)
                    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(255, 255, 255), width=3)
                draw_cursor(d, int(cx), int(cy))
                d.rectangle([250, H - 12, 250 + int((W - 280) * t), H - 6], fill=blue)  # 下端の進捗バー
                writer.append_data(np.asarray(img))
        finally:
            writer.close()

    def safe_name(name):
        """ファイル名・フォルダ名に使えない文字を置き換える。"""
        return re.sub(r'[\\/:*?"<>|]', "_", name).strip(" .") or "名称未設定"

    made = 0
    db = get_db()  # flask コマンドの中では、アプリのコンテキストが用意されている
    for node in db.execute("SELECT * FROM nodes WHERE kind = 'manual' ORDER BY id").fetchall():
        manual = node["title"] or node["label"]
        folder = DEFAULT_VIDEO_DIR / "サンプル動画" / safe_name(f"{node['id']:02d}_{manual}")
        steps = fetch_steps(node["id"])
        for no, step in enumerate(steps, 1):
            if (step["media_path"] or step["video_filename"]) and not redo:
                continue
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / safe_name(f"{no:02d}_{step['title']}.mp4")
            render(str(path), node_path(node)[0]["label"], manual, no, len(steps), step["title"])
            db.execute("UPDATE steps SET media_path = ? WHERE id = ?",
                       (stored_path(str(path.resolve())), step["id"]))
            db.commit()
            made += 1
            print(f"[{made}] {node['label']} / STEP {no} {step['title']} -> {path.relative_to(BASE_DIR)}", flush=True)
    print(f"{made} 本のサンプル動画を作りました")
    if made and DEFAULT_VIDEO_DIR.resolve() not in [d.resolve() for d in ENV_DIRS]:
        print(f"※ videos/ が動画フォルダに登録されていません。管理画面の「動画フォルダ」で {DEFAULT_VIDEO_DIR} を追加してください。")


init_db()

if __name__ == "__main__":  # python app.py でも、自分の PC だけで試せる（http://127.0.0.1:5000/）
    app.run()

"""手順ナビゲーション - Flask アプリケーション

利用者: ボタンを選んでいくと最終的に「動画手順書」にたどり着く。
管理者: 選択肢のワークフロー（ツリー）を組み、動画手順書の各ステップに
        動画フォルダ（共有ファイルサーバーのマウント先など）の中の動画を割り当てる。
"""
import json
import os
import re
import secrets
import sqlite3
from functools import wraps
from pathlib import Path

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template,
                   request, send_file, send_from_directory, session, url_for)

import videostore

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
UPLOAD_DIR = os.path.join(INSTANCE_DIR, "uploads")  # 旧バージョンでアップロードした動画（再生専用で残す）
DB_PATH = os.path.join(INSTANCE_DIR, "navi.db")
KINDS = ("branch", "manual")

os.makedirs(INSTANCE_DIR, exist_ok=True)


def _load_secret_key():
    env = os.environ.get("SECRET_KEY")
    if env:
        return env
    path = os.path.join(INSTANCE_DIR, "secret_key")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    key = secrets.token_hex(32)
    with open(path, "w", encoding="utf-8") as f:
        f.write(key)
    return key


app = Flask(__name__)
app.config.update(
    SECRET_KEY=_load_secret_key(),
    APP_TITLE=os.environ.get("APP_TITLE", "手順ナビゲーション"),
    ADMIN_PASSWORD=os.environ.get("ADMIN_PASSWORD", "admin"),
)
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024  # 送られてくるのは文字の入力だけ（動画は受け取らない）


# ---------------------------------------------------------------------------
# データベース
# ---------------------------------------------------------------------------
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
    video_path     TEXT,                       -- 動画フォルダの中の動画ファイル（サーバー上のパス）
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
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def seed_sample(db):
    """初回起動時のサンプルデータ（出張申請システム）。"""

    def node(parent, label, kind="branch", question="", description="", title=""):
        order = next_sort("nodes", "parent_id", parent, db)
        cur = db.execute(
            "INSERT INTO nodes (parent_id, label, title, question, description, kind, sort_order)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (parent, label, title, question, description, kind, order))
        return cur.lastrowid

    def steps(node_id, items):
        for i, (title, comment) in enumerate(items):
            db.execute("INSERT INTO steps (node_id, title, comment, sort_order) VALUES (?, ?, ?, ?)",
                       (node_id, title, comment, i))

    common_head = [
        ("システムにログイン", "社内ポータルから「出張申請システム」を開き、社員番号とパスワードでログインします。"),
        ("新規申請を作成", "画面左のメニューから「新規申請」をクリックします。"),
    ]
    common_tail = [
        ("内容を確認して申請", "入力内容を確認し、「申請する」ボタンを押します。\n承認者にメールで通知されます。"),
    ]

    root = node(None, "出張申請システム", question="出張の種類を選んでください",
                description="出張申請の登録方法")
    dom = node(root, "国内出張", question="日帰りですか？宿泊を伴いますか？")
    day = node(dom, "日帰り", "manual", description="宿泊を伴わない国内出張",
               title="国内出張（日帰り）の申請手順")
    steps(day, common_head + [
        ("出張情報を入力", "区分で「国内・日帰り」を選び、日付・行き先・目的を入力します。"),
        ("交通費を入力", "経路検索ボタンから経路を選択すると運賃が自動入力されます。"),
    ] + common_tail)
    stay = node(dom, "宿泊", question="宿泊数を選んでください")
    one = node(stay, "1泊", "manual", title="国内出張（1泊）の申請手順")
    steps(one, common_head + [
        ("出張情報を入力", "区分で「国内・宿泊」を選び、宿泊数に「1」を入力します。"),
        ("宿泊先を入力", "宿泊先のホテル名と宿泊費を入力します。\n上限額を超える場合は理由欄の記入が必要です。"),
    ] + common_tail)
    multi = node(stay, "2泊以上", "manual", title="国内出張（2泊以上）の申請手順")
    steps(multi, common_head + [
        ("出張情報を入力", "区分で「国内・宿泊」を選び、宿泊数を入力します。"),
        ("日程表を添付", "2泊以上の場合は日程表（PDF/Excel）の添付が必須です。"),
        ("宿泊先を入力", "宿泊ごとに「行を追加」でホテル名と宿泊費を入力します。"),
    ] + common_tail)
    ovs = node(root, "海外出張", question="渡航先の地域を選んでください",
               description="事前に渡航届の提出が必要です")
    for region in ("アジア", "北米・欧州", "その他の地域"):
        r = node(ovs, region, "manual", title="海外出張（%s）の申請手順" % region)
        steps(r, common_head + [
            ("出張情報を入力", "区分で「海外」を選び、渡航先（%s）と日程を入力します。" % region),
            ("渡航届を添付", "危機管理部へ提出済みの渡航届を添付します。"),
        ] + common_tail)


def init_db():
    with app.app_context():
        db = get_db()
        db.executescript(SCHEMA)
        columns = [r[1] for r in db.execute("PRAGMA table_info(nodes)")]
        if "title" not in columns:  # 旧バージョンの DB からの移行
            db.execute("ALTER TABLE nodes ADD COLUMN title TEXT NOT NULL DEFAULT ''")
        if "video_path" not in [r[1] for r in db.execute("PRAGMA table_info(steps)")]:
            db.execute("ALTER TABLE steps ADD COLUMN video_path TEXT")
        if db.execute("SELECT COUNT(*) FROM nodes").fetchone()[0] == 0:
            seed_sample(db)
        db.commit()


# ---------------------------------------------------------------------------
# ヘルパー
# ---------------------------------------------------------------------------
DEFAULT_HOME_QUESTION = "表示したい手順を選んでください"


def get_settings():
    """管理画面で変更できる設定。未設定の項目は既定値（タイトルは環境変数 APP_TITLE）。"""
    if "settings" not in g:
        saved = {r["key"]: r["value"] for r in get_db().execute("SELECT key, value FROM settings")}
        g.settings = {
            "app_title": saved.get("app_title") or app.config["APP_TITLE"],
            "home_question": saved.get("home_question") or DEFAULT_HOME_QUESTION,
        }
    return g.settings


def next_sort(table, column, value, db=None):
    db = db or get_db()
    if value is None:
        row = db.execute(f"SELECT MAX(sort_order) FROM {table} WHERE {column} IS NULL").fetchone()
    else:
        row = db.execute(f"SELECT MAX(sort_order) FROM {table} WHERE {column} = ?", (value,)).fetchone()
    return 0 if row[0] is None else row[0] + 1


def fetch_node(node_id):
    node = get_db().execute("SELECT * FROM nodes WHERE id = ?", (node_id,)).fetchone()
    if node is None:
        abort(404)
    return node


def fetch_children(parent_id):
    db = get_db()
    if parent_id is None:
        return db.execute("SELECT * FROM nodes WHERE parent_id IS NULL ORDER BY sort_order, id").fetchall()
    return db.execute("SELECT * FROM nodes WHERE parent_id = ? ORDER BY sort_order, id",
                      (parent_id,)).fetchall()


def fetch_steps(node_id):
    return get_db().execute("SELECT * FROM steps WHERE node_id = ? ORDER BY sort_order, id",
                            (node_id,)).fetchall()


def fetch_step(step_id):
    step = get_db().execute("SELECT * FROM steps WHERE id = ?", (step_id,)).fetchone()
    if step is None:
        abort(404)
    return step


def node_path(node):
    """ルートから node までのノード列。"""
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
    """node_id 自身を含む子孫ノードの id 集合。"""
    db = get_db()
    result, queue = {node_id}, [node_id]
    while queue:
        current = queue.pop()
        for row in db.execute("SELECT id FROM nodes WHERE parent_id = ?", (current,)):
            if row["id"] not in result:
                result.add(row["id"])
                queue.append(row["id"])
    return result


def build_crumbs(path):
    crumbs = [{"id": 0, "label": "ホーム", "url": url_for("home")}]
    crumbs += [{"id": n["id"], "label": n["label"], "url": url_for("view_node", node_id=n["id"])}
               for n in path]
    return crumbs


def manual_title(node, path):
    """動画手順書の全体タイトル。未設定なら選択経路から自動で組み立てる。"""
    return node["title"] or auto_title(path)


def auto_title(path):
    return " / ".join(n["label"] for n in path) + " の手順"


# ---- 動画フォルダ（共有ファイルサーバーのマウント先など）-------------------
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
    db = get_db()
    db.execute("INSERT INTO settings (key, value) VALUES ('video_dirs', ?)"
               " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
               (json.dumps(items, ensure_ascii=False),))
    db.commit()
    g.pop("video_dirs_extra", None)
    g.pop("video_roots", None)


def video_roots():
    """読んでよい動画フォルダ（env の VIDEO_DIRS ＋ 画面から追加した分）。1 リクエストで 1 回だけ求める。"""
    if "video_roots" not in g:
        g.video_roots = videostore.allowed_dirs(video_dirs_extra())
    return g.video_roots


def video_dirs_payload():
    return {"dirs": videostore.dir_status(video_dirs_extra()), "editable": videostore.DIRS_EDITABLE}


def stored_video_path(real):
    """DB に保存する形。アプリのフォルダの中（videos/ など）は相対パスにしておく。

    こうしておくと、アプリのフォルダごと別の場所や別の OS（Windows → Linux）へ移しても
    そのまま再生できる。共有フォルダなど外の場所は、サーバー上の絶対パスのまま保存する。
    """
    try:
        return Path(real).relative_to(Path(BASE_DIR).resolve()).as_posix()
    except ValueError:  # アプリのフォルダの外
        return real


def full_video_path(stored):
    """stored_video_path の逆。相対パスはアプリのフォルダから数える。"""
    return stored if os.path.isabs(stored) else os.path.join(BASE_DIR, *stored.split("/"))


def step_video(step):
    """ステップの動画の状態: url（再生できるとき）/ name（画面に出す場所）/ missing（登録済みだが開けない）。"""
    path = full_video_path(step["video_path"]) if step["video_path"] else None
    if path:
        real = videostore.real_video(path, video_roots())
        if real:
            return {"url": url_for("step_video_file", step_id=step["id"]),
                    "name": videostore.display_name(real, video_roots()), "path": real, "missing": False}
        return {"url": None, "name": os.path.basename(path.replace("\\", "/")), "path": path, "missing": True}
    if step["video_filename"]:  # 旧バージョンでアップロードした動画
        return {"url": url_for("media", filename=step["video_filename"]),
                "name": "以前アップロードした動画", "path": "", "missing": False}
    return {"url": None, "name": "", "path": "", "missing": False}


def checked_video_path(raw):
    """画面から送られてきた動画のパスを確かめる。動画フォルダの中の動画でなければ ValueError。"""
    real = videostore.real_video(raw, video_roots())
    if real is None:
        raise ValueError("その動画は選べません（登録された動画フォルダの外か、見つかりません）。")
    return stored_video_path(real)


def delete_uploaded(filename):
    """旧バージョンでアップロードした動画（instance/uploads）を消す。動画フォルダのファイルには触らない。"""
    if not filename:
        return
    try:
        os.remove(os.path.join(UPLOAD_DIR, os.path.basename(filename)))
    except FileNotFoundError:
        pass


def natural_key(text):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", text)]


def is_xhr():
    return request.headers.get("X-Requested-With") == "XMLHttpRequest"


def safe_return(value):
    if value and value.startswith("/admin") and not value.startswith("//"):
        return value
    return None


def branch_options(exclude_ids=()):
    """親として選べる分岐ノードの (id, フルパス表示) 一覧。"""
    nodes = get_db().execute("SELECT id, parent_id, label, kind, sort_order FROM nodes").fetchall()
    by_id = {n["id"]: n for n in nodes}

    def full(n):
        parts, cur, seen = [], n, set()
        while cur is not None and cur["id"] not in seen:
            seen.add(cur["id"])
            parts.insert(0, cur["label"])
            cur = by_id.get(cur["parent_id"])
        return " → ".join(parts)

    opts = [(n["id"], full(n)) for n in nodes if n["kind"] == "branch" and n["id"] not in exclude_ids]
    return sorted(opts, key=lambda o: natural_key(o[1]))


# ---------------------------------------------------------------------------
# CSRF / 認証
# ---------------------------------------------------------------------------
def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


app.jinja_env.globals["csrf_token"] = csrf_token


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
                return jsonify(error="ログインの有効期限が切れました。再ログインしてください。"), 401
            return redirect(url_for("admin_login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


@app.url_defaults
def static_version(endpoint, values):
    """CSS / JS の URL に更新時刻を付け、変更後に古いファイルがブラウザに残らないようにする。"""
    if endpoint == "static" and "filename" in values:
        try:
            values["v"] = int(os.path.getmtime(os.path.join(app.static_folder, values["filename"])))
        except OSError:
            pass


@app.context_processor
def inject_globals():
    return {
        **get_settings(),
        "default_home_question": DEFAULT_HOME_QUESTION,
        "is_admin": session.get("is_admin", False),
        "default_password": app.config["ADMIN_PASSWORD"] == "admin",
        "video_ext": " ".join(videostore.VIDEO_EXTENSIONS),
    }


# ---------------------------------------------------------------------------
# 利用者画面
# ---------------------------------------------------------------------------
@app.route("/")
def home():
    return render_template("nav.html", node=None, children=fetch_children(None),
                           crumbs=build_crumbs([]))


@app.route("/n/<int:node_id>")
def view_node(node_id):
    node = fetch_node(node_id)
    crumbs = build_crumbs(node_path(node))
    if node["kind"] == "manual":
        steps = []
        for s in fetch_steps(node_id):
            video = step_video(s)
            steps.append({"id": s["id"], "title": s["title"], "comment": s["comment"],
                          "video_url": video["url"], "video_missing": video["missing"]})
        return render_template("manual.html", node=node, steps=steps, crumbs=crumbs,
                               title=manual_title(node, node_path(node)))
    return render_template("nav.html", node=node, children=fetch_children(node_id), crumbs=crumbs)


@app.route("/video/<int:step_id>")
def step_video_file(step_id):
    """ステップに割り当てた動画を、動画フォルダから直接配信する（コピーは持たない）。

    URL にはパスを出さず、ステップ番号で引く。配信のたびに「登録された動画フォルダの中か」を
    確かめるので、フォルダの登録を外した後や、リンクで外へ出る細工をされたファイルは配信しない。
    conditional=True により、シーク（Range 要求）と、差し替え後の再取得（更新日時の確認）に対応する。
    """
    path = fetch_step(step_id)["video_path"]
    real = videostore.real_video(full_video_path(path), video_roots()) if path else None
    if real is None:
        abort(404)
    return send_file(real, conditional=True)


@app.route("/media/<path:filename>")
def media(filename):
    """旧バージョンでアップロードした動画。"""
    return send_from_directory(UPLOAD_DIR, filename, conditional=True)


# ---------------------------------------------------------------------------
# 管理画面: ログイン
# ---------------------------------------------------------------------------
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        password = request.form.get("password", "")
        if secrets.compare_digest(password, app.config["ADMIN_PASSWORD"]):
            session["is_admin"] = True
            flash("ログインしました")
            return redirect(safe_return(request.args.get("next")) or url_for("admin_index"))
        flash("パスワードが違います", "error")
    return render_template("admin/login.html")


@app.post("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    flash("ログアウトしました")
    return redirect(url_for("home"))


# ---------------------------------------------------------------------------
# 管理画面: 1 画面エディタ（左: フロー全体 / 右: 選択中の項目）
# ---------------------------------------------------------------------------
def api_error(message, code=400):
    return jsonify(error=message), code


def render_editor(node):
    db = get_db()
    nodes = db.execute("SELECT * FROM nodes ORDER BY sort_order, id").fetchall()
    tree = {}
    for n in nodes:
        tree.setdefault(n["parent_id"], []).append(n)
    stats = {r["node_id"]: r for r in db.execute(
        "SELECT node_id, COUNT(*) AS cnt,"
        " SUM(video_path IS NOT NULL OR video_filename IS NOT NULL) AS vids"
        " FROM steps GROUP BY node_id")}
    path = node_path(node) if node else []
    node_id = node["id"] if node else None
    is_manual = bool(node) and node["kind"] == "manual"
    steps = [dict(s, video=step_video(s)) for s in fetch_steps(node_id)] if is_manual else []
    return render_template(
        "admin/editor.html", node=node, path=path, tree=tree, stats=stats,
        children=[] if is_manual else tree.get(node_id, []), steps=steps,
        parent_options=branch_options(descendant_ids(node_id)) if node else [],
        fallback_title=auto_title(path) if is_manual else "",
        video_dirs=None if node else video_dirs_payload())


@app.route("/admin")
@admin_required
def admin_index():
    return render_editor(None)


@app.route("/admin/nodes/<int:node_id>")
@admin_required
def admin_node(node_id):
    return render_editor(fetch_node(node_id))


# ---- 項目（ノード）API -----------------------------------------------------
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
    cur = db.execute("INSERT INTO nodes (parent_id, label, kind, sort_order) VALUES (?, ?, ?, ?)",
                     (parent_id, label, kind, next_sort("nodes", "parent_id", parent_id)))
    db.commit()
    return jsonify(id=cur.lastrowid, url=url_for("admin_node", node_id=cur.lastrowid))


@app.post("/admin/api/nodes/<int:node_id>")
@admin_required
def api_node_update(node_id):
    db = get_db()
    node = fetch_node(node_id)
    form = request.form
    updates = {}
    for key in ("label", "question", "description", "title"):
        if key in form:
            updates[key] = form[key].strip()
    if "label" in updates and not updates["label"]:
        return api_error("ボタン名は空にできません")

    if "kind" in form and form["kind"] != node["kind"]:
        kind = form["kind"]
        if kind not in KINDS:
            return api_error("種類が不正です")
        if kind == "manual" and fetch_children(node_id):
            return api_error("選択肢が残っているため「動画手順書」に変更できません")
        if kind == "branch" and fetch_steps(node_id):
            return api_error("ステップが残っているため「分岐」に変更できません")
        updates["kind"] = kind

    if "parent_id" in form:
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
        columns = ", ".join(f"{k} = ?" for k in updates)  # キーは上の固定リストのみ
        db.execute(f"UPDATE nodes SET {columns} WHERE id = ?", list(updates.values()) + [node_id])
        db.commit()
    return jsonify(ok=True)


@app.post("/admin/api/nodes/<int:node_id>/delete")
@admin_required
def api_node_delete(node_id):
    db = get_db()
    node = fetch_node(node_id)
    ids = list(descendant_ids(node_id))
    marks = ",".join("?" * len(ids))
    files = [r["video_filename"] for r in db.execute(
        f"SELECT video_filename FROM steps WHERE node_id IN ({marks})", ids)]
    db.execute(f"DELETE FROM steps WHERE node_id IN ({marks})", ids)
    db.execute("DELETE FROM nodes WHERE id = ?", (node_id,))  # 子孫は ON DELETE CASCADE
    db.commit()
    for f in files:
        delete_uploaded(f)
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
    for order, _id in enumerate(ids):
        db.execute(f"UPDATE {table} SET sort_order = ? WHERE id = ?", (order, _id))
    db.commit()
    return jsonify(ok=True)


@app.post("/admin/api/nodes/order")
@admin_required
def api_node_order():
    return apply_order("nodes", fetch_children(request.form.get("parent_id", type=int)))


# ---- ステップ API ----------------------------------------------------------
@app.post("/admin/api/nodes/<int:node_id>/steps")
@admin_required
def api_step_create(node_id):
    """ステップを追加する。video_path を複数渡すと、動画 1 本 = 1 ステップでまとめて追加する。"""
    if fetch_node(node_id)["kind"] != "manual":
        return api_error("ステップは「動画手順書」にだけ追加できます")
    try:
        paths = [checked_video_path(p) for p in request.form.getlist("video_path") if p.strip()]
    except ValueError as e:
        return api_error(str(e))
    paths.sort(key=lambda p: natural_key(os.path.basename(p)))  # ファイル名順（01_, 02_, …）
    db = get_db()
    order = next_sort("steps", "node_id", node_id)
    count = len(fetch_steps(node_id))
    ids = []
    for offset, path in enumerate(paths or [None]):
        title = request.form.get("title", "").strip() if not paths else ""
        if not title:
            title = os.path.splitext(os.path.basename(path))[0] if path else f"ステップ {count + offset + 1}"
        cur = db.execute("INSERT INTO steps (node_id, title, comment, video_path, sort_order)"
                         " VALUES (?, ?, ?, ?, ?)",
                         (node_id, title, request.form.get("comment", "").strip() if not paths else "",
                          path, order + offset))
        ids.append(cur.lastrowid)
    db.commit()
    return jsonify(ids=ids)


@app.post("/admin/api/steps/<int:step_id>")
@admin_required
def api_step_update(step_id):
    step = fetch_step(step_id)
    form = request.form
    title = form["title"].strip() if "title" in form else step["title"]
    comment = form["comment"].strip() if "comment" in form else step["comment"]
    if not title:
        return api_error("ステップのタイトルは空にできません")
    path, uploaded = step["video_path"], step["video_filename"]
    if form.get("video_path"):
        try:
            path = checked_video_path(form["video_path"])
        except ValueError as e:
            return api_error(str(e))
    elif form.get("remove_video"):
        path = None
    if path != step["video_path"] or form.get("remove_video"):
        delete_uploaded(uploaded)  # 旧バージョンの動画が付いていたら入れ替える
        uploaded = None
    db = get_db()
    db.execute("UPDATE steps SET title = ?, comment = ?, video_path = ?, video_filename = ? WHERE id = ?",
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


# ---- 動画フォルダ API ------------------------------------------------------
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
            if not videostore.DIRS_EDITABLE:
                raise videostore.VideoStoreError("画面からのフォルダ変更は無効化されています。")
            if raw not in extra:
                raise videostore.VideoStoreError(
                    "このフォルダは外せませんでした（環境変数で決めたフォルダ、または一覧にありません）。")
            extra.remove(raw)
        else:
            extra.append(str(videostore.check_new_dir(raw, extra)))
    except videostore.VideoStoreError as e:
        return api_error(str(e))
    save_video_dirs(extra)
    return jsonify(ok=True, **video_dirs_payload())


@app.post("/admin/api/videos/browse")
@admin_required
def api_videos_browse():
    """動画フォルダを 1 階層ぶん開く（エクスプローラ風の選択画面用）。"""
    path = request.form.get("path") or None
    try:
        data = videostore.browse(path, video_roots())
    except videostore.VideoStoreError as e:
        return api_error(str(e))
    if not path:  # 一覧に出せないフォルダ（マウントされていない等）は理由を添える
        data["problems"] = [d for d in videostore.dir_status(video_dirs_extra()) if not d["ok"]]
    return jsonify(data)


# ---- 設定 API（アプリのタイトルなど）--------------------------------------
@app.post("/admin/api/settings")
@admin_required
def api_settings_update():
    db = get_db()
    for key in ("app_title", "home_question"):
        if key not in request.form:
            continue
        value = request.form[key].strip()
        if key == "app_title" and not value:
            return api_error("アプリのタイトルは空にできません")
        if value:
            db.execute("INSERT INTO settings (key, value) VALUES (?, ?)"
                       " ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))
        else:  # 空にしたら既定値に戻す
            db.execute("DELETE FROM settings WHERE key = ?", (key,))
    db.commit()
    g.pop("settings", None)
    return jsonify(ok=True, **get_settings())


# ---------------------------------------------------------------------------
# エラー
# ---------------------------------------------------------------------------
@app.errorhandler(413)
def too_large(e):
    msg = "送信されたデータが大きすぎます"
    if is_xhr():
        return jsonify(error=msg), 413
    return render_template("error.html", code=413, message=msg), 413


@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", code=404,
                           message="ページが見つかりません。項目が削除された可能性があります。"), 404


@app.errorhandler(400)
def bad_request(e):
    if is_xhr():
        return jsonify(error=e.description), 400
    return render_template("error.html", code=400, message=e.description), 400


init_db()

if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "5000")),
            debug=os.environ.get("FLASK_DEBUG") == "1")

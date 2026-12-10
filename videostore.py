"""動画フォルダ（共有ファイルサーバーのマウント先など）の中から動画を選ぶための層。

aiagent_rag_bundle の「取り込み元フォルダ」と同じ考え方を動画用に移したもの。

  - 動画は「登録された動画フォルダ」の中にあるものだけを扱う
    （env の VIDEO_DIRS ＋ 管理画面から追加した分）
  - 画面からはフォルダを 1 階層ずつ辿って選ぶ（エクスプローラ風）。
    登録フォルダの外は、パスを直接渡されても開かない
  - シンボリックリンクや .. で登録フォルダの外に出ようとしたら拒否
  - 「ファイルが無い」のか「マウントされていない・権限がない」のかを画面で切り分けられるよう、
    フォルダごとの状態を返す
  - このアプリは共有フォルダの中身を **読むだけ**。作成・変更・削除はしない

画面から追加したフォルダの保存はアプリ側（DB の settings）で行う。ここの関数は
  extra … 画面から追加したフォルダのパス一覧（文字列）
  roots … allowed_dirs(extra) の結果（実際に読んでよいフォルダ。1 リクエストで 1 回だけ求めて使い回す）
のどちらかを引数で受け取る。
"""
import os
import re
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

VIDEO_EXTENSIONS = (".mp4", ".webm", ".ogg", ".ogv", ".mov", ".m4v")


def _flag(name, default):
    return (os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on"))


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


def _abs(text):
    return Path(os.path.abspath(os.path.expanduser(str(text).strip().strip('"'))))


# env で決めた動画フォルダ。画面からは消せない（管理者が決めた土台として残す）。
# 広いフォルダ（C:\ や / やユーザーフォルダ直下など）を指定しないこと。
# 未指定のときは、アプリのフォルダ内の videos/ を使う（共有フォルダが無い環境でもそのまま動く）。
DEFAULT_DIR = BASE_DIR / "videos"
ENV_DIRS = split_dirs(os.getenv("VIDEO_DIRS") or str(DEFAULT_DIR))
if not os.getenv("VIDEO_DIRS"):
    # 既定のフォルダだけは無ければ作る。env で指定されたフォルダは作らない
    # （マウント先を勝手に作ると「マウントされていない」ことに気付けなくなる）
    DEFAULT_DIR.mkdir(exist_ok=True)
# 画面からフォルダを追加できるようにするか。false なら env の指定だけになる。
DIRS_EDITABLE = _flag("VIDEO_DIRS_EDITABLE", "true")
# 1 フォルダの一覧に出す最大件数（共有フォルダが巨大なときの保険）
MAX_LIST = int(os.getenv("VIDEO_MAX_LIST", "2000") or 2000)


class VideoStoreError(Exception):
    """画面にそのまま出せる日本語メッセージつきのエラー。"""


def _natural_key(text):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", text)]


def is_noise(name):
    """共有フォルダに必ず混ざる、開いても意味の無いファイル・フォルダ。

    ~$xxx … Office で開いている間だけできるロックファイル
    .DS_Store / desktop.ini / Thumbs.db … OS が勝手に作るもの
    """
    low = name.lower()
    return (name.startswith("~$") or name.startswith(".")
            or low in ("desktop.ini", "thumbs.db", "$recycle.bin", "system volume information"))


# =============================================================================
# 動画フォルダの一覧と状態
# =============================================================================

def configured_dirs(extra):
    """登録されている動画フォルダ（どこで設定されたかつき）。"""
    out = [{"path": d, "key": "", "source": "env", "removable": False} for d in ENV_DIRS]
    for s in extra:  # key … 保存してある文字列そのもの（画面から外すときの目印）
        out.append({"path": _abs(s), "key": s, "source": "ui", "removable": True})
    return out


def allowed_dirs(extra):
    """実際に読み込みを許可するフォルダ（env ＋ 画面から追加した分）。"""
    out, seen = [], set()
    for entry in configured_dirs(extra):
        try:
            real = entry["path"].resolve()
        except (OSError, RuntimeError):
            continue
        if real not in seen:
            seen.add(real)
            out.append(real)
    return out


def dir_status(extra):
    """登録フォルダごとの状態。

    本番ではネットワークマウント（/mnt/... など）を指すため、
    「マウントされていない」「権限がない」を画面で見分けられるようにする。
    """
    rows = []
    for entry in configured_dirs(extra):
        d = entry["path"]
        info = {"path": str(d), "key": entry["key"], "real": "", "status": "", "ok": False,
                "source": entry["source"], "removable": entry["removable"]}
        try:
            real = d.resolve()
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
        raise VideoStoreError("画面からのフォルダ追加は無効化されています（VIDEO_DIRS_EDITABLE）。")
    text = (raw or "").strip().strip('"')
    if not text:
        raise VideoStoreError("フォルダのパスを入力してください。")
    try:
        real = _abs(text).resolve(strict=True)
    except (OSError, RuntimeError):
        raise VideoStoreError("見つかりません: %s（マウントされているか確認してください）" % text) from None
    if not real.is_dir():
        raise VideoStoreError("フォルダではありません: %s" % real)
    # ルートを丸ごと許可すると、読める範囲が広すぎて事故のもとになる
    if real.parent == real:
        raise VideoStoreError("ドライブ/ファイルシステムのルートは指定できません。"
                              "動画用のフォルダを指定してください。")
    try:
        next(real.iterdir(), None)
    except PermissionError:
        raise VideoStoreError("読み取り権限がありません: %s" % real) from None
    except OSError as e:
        raise VideoStoreError("アクセスできません: %s（%s）" % (real, e.strerror or e)) from None
    if real in allowed_dirs(extra):
        raise VideoStoreError("そのフォルダは既に登録されています。")
    return real


# =============================================================================
# 登録フォルダの中かどうかの判定
# =============================================================================

def _inside(real, roots):
    return any(real == d or d in real.parents for d in roots)


def real_video(path, roots):
    """登録フォルダの中にある動画ファイルなら、その実パス（文字列）。そうでなければ None。

    .. やシンボリックリンクで登録フォルダの外へ出るものは、実パスで比べるので通らない。
    """
    try:
        real = Path(path).resolve(strict=True)
        if not real.is_file() or is_noise(real.name):
            return None
    except (OSError, RuntimeError, ValueError, TypeError):
        return None
    # 拡張子は大小を無視する（Windows 側では .MP4 と .mp4 が混在しうる）
    if real.suffix.lower() not in VIDEO_EXTENSIONS:
        return None
    return str(real) if _inside(real, roots) else None


def is_allowed(path, roots):
    """登録フォルダの中にある動画ファイルかどうか。"""
    return real_video(path, roots) is not None


def is_allowed_dir(path, roots):
    """登録フォルダ自身か、その配下のフォルダか。"""
    try:
        real = Path(path).resolve(strict=True)
        return real.is_dir() and _inside(real, roots)
    except (OSError, RuntimeError, ValueError, TypeError):
        return False


def display_name(path, roots):
    """画面に出す短い名前（登録フォルダ名からの位置）。例: 動画手順/出張申請/01_ログイン.mp4"""
    p = Path(path)
    for d in roots:
        try:
            rel = p.relative_to(d)
        except ValueError:
            continue
        return "/".join(((d.name or str(d)),) + rel.parts)
    return p.name


# =============================================================================
# フォルダを 1 階層ぶん開く（エクスプローラ風の選択画面用）
# =============================================================================

def browse(path, roots):
    """path を省略すると登録フォルダの一覧を返す。登録フォルダの外は開かない。"""
    if not path:
        dirs = []
        for d in roots:
            try:
                if d.is_dir():
                    dirs.append({"path": str(d), "name": str(d)})
            except OSError:
                continue
        return {"path": "", "label": "動画フォルダ", "parent": None,
                "dirs": dirs, "files": [], "crumbs": [], "truncated": False}

    if not is_allowed_dir(path, roots):
        raise VideoStoreError("そのフォルダは開けません（登録された動画フォルダの外か、見つかりません）。")
    here = Path(path).resolve()

    dirs, files, truncated = [], [], False
    try:
        entries = list(here.iterdir())
    except PermissionError:
        raise VideoStoreError("読み取り権限がありません: %s" % here) from None
    except OSError as e:
        raise VideoStoreError("開けませんでした: %s（%s）" % (here, e.strerror or e)) from None

    for p in sorted(entries, key=lambda x: _natural_key(x.name)):
        try:
            if is_noise(p.name):
                continue
            if p.is_dir():
                dirs.append({"path": str(p), "name": p.name})
            elif p.suffix.lower() in VIDEO_EXTENSIONS:
                if len(files) >= MAX_LIST:
                    truncated = True
                    continue
                st = p.stat()
                files.append({"path": str(p), "name": p.name, "size": st.st_size,
                              "mtime": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")})
        except OSError:
            continue  # 権限の無いもの・壊れたリンクは飛ばす

    # パンくず。登録フォルダより上には遡らせない
    root = next((d for d in roots if here == d or d in here.parents), None)
    crumbs, cur = [], here
    while root is not None and cur != root:
        crumbs.append({"path": str(cur), "name": cur.name})
        cur = cur.parent
    crumbs.append({"path": str(root), "name": str(root)})
    crumbs.reverse()
    # 登録フォルダ自身の「上」は登録フォルダの一覧（空文字）
    parent = str(here.parent) if (root is not None and here != root) else ""
    return {"path": str(here), "label": here.name or str(here), "parent": parent,
            "dirs": dirs, "files": files, "crumbs": crumbs, "truncated": truncated}

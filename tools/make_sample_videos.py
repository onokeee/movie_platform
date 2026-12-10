"""サンプル動画の生成スクリプト

動画が未登録のステップすべてに、ステップ名入りのサンプル動画（架空の申請画面を
操作している風の 6 秒アニメーション）を作って割り当てます。

    python tools/make_sample_videos.py          # 未登録のステップだけ
    python tools/make_sample_videos.py --all    # 登録済みのステップも作り直す

動画は、アプリのフォルダ内の videos/サンプル動画/<手順書名>/ に
「01_ステップ名.mp4」の形で作ります（共有フォルダなど、ほかの動画フォルダには書き込みません）。

必要なライブラリ: pillow, numpy, imageio, imageio-ffmpeg
"""
import os
import re
import sqlite3
import sys
from pathlib import Path

import imageio
import numpy as np
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DB_PATH = os.path.join(BASE_DIR, "instance", "navi.db")
sys.path.insert(0, BASE_DIR)
import videostore  # noqa: E402

OUT_DIR = videostore.DEFAULT_DIR / "サンプル動画"

W, H, FPS, SECONDS = 1280, 720, 12, 6
FONT_DIR = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts")


def font(size, bold=False):
    for name in (("meiryob.ttc", "YuGothB.ttc") if bold else ("meiryo.ttc", "YuGothM.ttc")):
        path = os.path.join(FONT_DIR, name)
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


F_BAR, F_MENU, F_STEP, F_TITLE = font(24, True), font(20), font(20, True), font(40, True)
F_LABEL, F_BTN, F_MARK = font(20), font(22, True), font(26, True)

NAVY, SIDE, BG, CARD, LINE = (43, 76, 126), (236, 240, 247), (246, 248, 252), (255, 255, 255), (218, 224, 234)
TEXT, MUTED, BLUE, FILL = (40, 48, 62), (130, 140, 155), (52, 120, 220), (196, 214, 245)
MENU = ["ホーム", "新規申請", "申請一覧", "承認待ち", "設定"]
FIELDS = ["申請区分", "日付", "行き先", "目的"]


def base_frame(entry, manual, step_no, total, title):
    """動かない部分（架空の申請システムの画面）を描く。"""
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 60], fill=NAVY)
    d.text((24, 15), f"{entry}（サンプル画面）", font=F_BAR, fill="white")
    d.rectangle([0, 60, 220, H], fill=SIDE)
    for i, item in enumerate(MENU):
        y = 90 + i * 52
        if i == 1:
            d.rounded_rectangle([12, y - 8, 208, y + 36], 8, fill=(214, 226, 246))
        d.text((32, y), item, font=F_MENU, fill=NAVY if i == 1 else TEXT)
    d.rounded_rectangle([250, 86, W - 30, H - 30], 16, fill=CARD, outline=LINE, width=2)
    d.rounded_rectangle([282, 112, 282 + 150, 148], 18, fill=BLUE)
    d.text((300, 117), f"STEP {step_no} / {total}", font=F_STEP, fill="white")
    d.text((282, 164), title, font=F_TITLE, fill=TEXT)
    d.text((284, 222), manual, font=F_LABEL, fill=MUTED)
    for i, label in enumerate(FIELDS):
        y = 280 + i * 74
        d.text((284, y + 12), label, font=F_LABEL, fill=TEXT)
        d.rounded_rectangle([420, y, 1000, y + 50], 10, fill=(250, 251, 253), outline=LINE, width=2)
    d.text((W - 220, H - 76), "サンプル動画", font=F_MARK, fill=(205, 212, 224))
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
            # 入力欄が順に埋まっていく
            for i in range(len(FIELDS)):
                p = ease((t - 0.08 - i * 0.13) / 0.14)
                if p > 0:
                    y = 280 + i * 74
                    d.rounded_rectangle([434, y + 14, 434 + int((300 + i * 60) * p), y + 36], 8, fill=FILL)
            # 最後にカーソルが「次へ」へ動いてクリック
            move = ease((t - 0.62) / 0.22)
            clicked = t > 0.88
            d.rounded_rectangle(button, 12, fill=(36, 92, 180) if clicked else BLUE)
            d.text((button[0] + 62, button[1] + 13), "次へ", font=F_BTN, fill="white")
            cx = start[0] + (target[0] - start[0]) * move
            cy = start[1] + (target[1] - start[1]) * move
            if clicked:
                r = 14 + int((t - 0.88) / 0.12 * 26)
                d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(255, 255, 255), width=3)
            draw_cursor(d, int(cx), int(cy))
            # 下端の進捗バー
            d.rectangle([250, H - 12, 250 + int((W - 280) * t), H - 6], fill=BLUE)
            writer.append_data(np.asarray(img))
    finally:
        writer.close()


def safe_name(text):
    """ファイル名・フォルダ名に使えない文字を置き換える。"""
    return re.sub(r'[\\/:*?"<>|]', "_", text).strip(" .") or "名称未設定"


def main():
    redo = "--all" in sys.argv
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    nodes = {r["id"]: r for r in db.execute("SELECT * FROM nodes")}

    def entry_of(node):
        while node["parent_id"] in nodes:
            node = nodes[node["parent_id"]]
        return node["label"]

    made = 0
    for node in nodes.values():
        if node["kind"] != "manual":
            continue
        steps = db.execute("SELECT * FROM steps WHERE node_id = ? ORDER BY sort_order, id", (node["id"],)).fetchall()
        manual = node["title"] or node["label"]
        folder = OUT_DIR / safe_name(f"{node['id']:02d}_{manual}")
        for no, step in enumerate(steps, 1):
            if (step["video_path"] or step["video_filename"]) and not redo:
                continue
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / safe_name(f"{no:02d}_{step['title']}.mp4")
            render(str(path), entry_of(node), manual, no, len(steps), step["title"])
            # アプリのフォルダからの相対パスで保存する（フォルダごと別の環境へ移しても再生できる）
            db.execute("UPDATE steps SET video_path = ? WHERE id = ?",
                       (path.resolve().relative_to(Path(BASE_DIR).resolve()).as_posix(), step["id"]))
            db.commit()
            made += 1
            print(f"[{made}] {node['label']} / STEP {no} {step['title']} -> {path.relative_to(BASE_DIR)}", flush=True)
    print(f"{made} 本のサンプル動画を作りました")
    if made and Path(videostore.DEFAULT_DIR).resolve() not in [d.resolve() for d in videostore.ENV_DIRS]:
        print("※ videos/ が動画フォルダに登録されていません。管理画面の「動画フォルダ」で "
              f"{videostore.DEFAULT_DIR} を追加してください。")


if __name__ == "__main__":
    main()

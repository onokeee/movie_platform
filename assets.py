"""画面のテンプレート（HTML）・CSS・JavaScript。

app.py から読み込まれる。ファイル数を減らすため、画面まわりはこの 1 ファイルにまとめてある。

    TEMPLATES  … テンプレート名 → HTML（Jinja2）。app.py が DictLoader で読む
    FILES      … ファイル名 → CSS / JavaScript。/assets/<名前> で配信される

並び:  HTML（共通の枠 → 利用者画面 → 管理画面） → CSS → JavaScript
どれも「生の文字列」（r 付きの三重引用符）なので、中身は普通の HTML / CSS / JS としてそのまま編集できる。
"""


# =============================================================================
# HTML（Jinja2 テンプレート）
# =============================================================================
# ---- base.html … 共通の枠（ヘッダー・お知らせ）
BASE_HTML = r"""<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{% block title %}{{ app_title }}{% endblock %}</title>
  <link rel="stylesheet" href="{{ asset_url('base.css') }}">
  {% block styles %}<link rel="stylesheet" href="{{ asset_url('public.css') }}">{% endblock %}
</head>
<body class="{% block body_class %}public{% endblock %}">
  <header class="topbar">
    <a class="brand" href="{{ url_for('home') }}"><span class="brand-mark">▶</span><span data-app-title>{{ app_title }}</span></a>
    <nav class="topbar-links">
      {% block topbar_links %}
      <a href="{{ url_for('admin_index') }}">管理画面</a>
      {% endblock %}
    </nav>
  </header>

  {% with messages = get_flashed_messages(with_categories=true) %}
  {% if messages %}
  <div class="flashes">
    {% for category, message in messages %}
    <div class="flash flash-{{ category }}">{{ message }}</div>
    {% endfor %}
  </div>
  {% endif %}
  {% endwith %}

  <main class="{% block main_class %}container{% endblock %}">
    {% block content %}{% endblock %}
  </main>

  {% block scripts %}{% endblock %}
</body>
</html>
"""

# ---- nav.html … 利用者画面: 選択画面
NAV_HTML = r"""{% extends "base.html" %}
{% block title %}{% if node %}{{ node.label }} - {% endif %}{{ app_title }}{% endblock %}
{% block content %}
{% if node %}
{# 最初の入り口の名称（常時表示・リンクではない）と、そこから先の選択結果（クリックでそこへ戻る） #}
<div class="entry-name">{{ entry.label }}</div>
{% if flow %}
<nav class="navbar" aria-label="選択結果">
  <ol class="crumbs">
    {% for n in flow %}
    <li><a href="{{ url_for('view_node', node_id=n.id) }}"{% if loop.last %} class="current" aria-current="page"{% endif %}>{{ n.label }}</a></li>
    {% endfor %}
  </ol>
</nav>
{% endif %}
{% endif %}

<section class="choice-screen">
  <h1 class="question">
    {%- if node -%}{{ node.question or "選択してください" }}{%- else -%}{{ home_question }}{%- endif -%}
  </h1>
  {% if node and node.description %}<p class="lead">{{ node.description }}</p>{% endif %}

  {% if children %}
  <div class="choices">
    {% for c in children %}
    <a class="choice-btn" href="{{ url_for('view_node', node_id=c.id) }}">
      <span class="choice-label">{{ c.label }}</span>
      {% if c.description %}<span class="choice-desc">{{ c.description }}</span>{% endif %}
      {% if c.kind == 'manual' %}<span class="choice-badge">▶ 動画手順書</span>{% endif %}
    </a>
    {% endfor %}
  </div>
  {% else %}
  <div class="empty">この項目にはまだ選択肢が登録されていません。</div>
  {% endif %}
</section>
{% endblock %}
"""

# ---- manual.html … 利用者画面: 動画手順書
MANUAL_HTML = r"""{% extends "base.html" %}
{% block title %}{{ title }} - {{ app_title }}{% endblock %}
{% block main_class %}fit-main{% endblock %}
{% block body_class %}public fit{% endblock %}
{% block content %}
{# 動画・画像をできるだけ大きく見せる配置:
   横長の画面 … 左に動画・画像（画面の高さいっぱい）、右の列にタイトル・ステップ・説明・前後ボタン
   縦長の画面 … 上から タイトル / 動画・画像 / ステップ見出し / 説明 / 前後ボタン #}
<section class="manual{% if not steps %} manual-empty{% endif %}">
  {% if steps %}
  <div class="media-col">
    <div class="media-pane" data-step-only>
      <video id="player" controls playsinline preload="metadata"></video>
      <div class="no-media" id="no-media" hidden>
        <div class="no-media-icon">🎬</div>
        <span id="no-media-text"></span>
      </div>
      <img id="step-image" alt="" hidden>
    </div>
    <div class="done" id="done" hidden>
      <div class="done-icon">✓</div>
      <h2>すべてのステップが完了しました</h2>
      <p>お疲れさまでした。</p>
      <div class="done-actions">
        <button type="button" class="btn" id="restart">最初のステップから見る</button>
        <a class="btn primary" href="{{ url_for('home') }}">ホームへ戻る</a>
      </div>
    </div>
  </div>
  {% endif %}

  <div class="side-col">
    <div class="manual-head">
      <div class="entry-name">{{ entry.label }}</div>
      <header class="manual-title">
        <span class="manual-kicker">動画手順書</span>
        <h1>{{ title }}</h1>
        {% if node.description %}<p class="lead">{{ node.description }}</p>{% endif %}
      </header>
      {% if steps %}
      <ol class="stepper" id="step-dots" aria-label="ステップ一覧">
        {% for s in steps %}
        <li><button type="button" data-index="{{ loop.index0 }}" title="{{ loop.index }}. {{ s.title }}">{{ loop.index }}</button></li>
        {% endfor %}
      </ol>
      {% endif %}
    </div>

    {% if steps %}
    <div class="step-head" data-step-only>
      <div class="step-num" id="step-num"></div>
      <div>
        <div class="step-label" id="step-label"></div>
        <h2 id="step-title"></h2>
      </div>
    </div>
    <div class="comment-pane" data-step-only>
      <div class="comment-head">このステップの説明</div>
      <div class="comment" id="step-comment"></div>
    </div>
    <div class="side-spacer"></div>
    <div class="step-controls">
      <button type="button" class="btn big" id="step-prev" data-back-url="{{ back_url }}">◀ 前のステップ</button>
      <button type="button" class="btn big primary" id="step-next">次のステップ ▶</button>
    </div>
    <script type="application/json" id="steps-data">{{ steps|tojson }}</script>
    {% else %}
    <div class="empty">この手順書にはまだステップが登録されていません。</div>
    <div class="step-controls"><a class="btn big" href="{{ back_url }}">◀ 選択画面に戻る</a></div>
    {% endif %}
  </div>
</section>
{% endblock %}
{% block scripts %}
<script src="{{ asset_url('manual.js') }}"></script>
{% endblock %}
"""

# ---- error.html … エラー画面
ERROR_HTML = r"""{% extends "base.html" %}
{% block title %}エラー - {{ app_title }}{% endblock %}
{% block content %}
<div class="error-box">
  <div class="error-code">{{ code }}</div>
  <p>{{ message }}</p>
  <p><a class="btn primary" href="{{ url_for('home') }}">ホームへ戻る</a></p>
</div>
{% endblock %}
"""

# ---- admin/_layout.html … 管理画面の枠
ADMIN__LAYOUT_HTML = r"""{% extends "base.html" %}
{% block body_class %}admin{% endblock %}
{% block styles %}<link rel="stylesheet" href="{{ asset_url('admin.css') }}">{% endblock %}
{% block topbar_links %}
  <span class="admin-tag">管理</span>
  {% if is_admin %}
  <a href="{{ url_for('admin_index') }}">ワークフロー</a>
  <a href="{{ url_for('home') }}" target="_blank">利用者画面を開く ↗</a>
  <form method="post" action="{{ url_for('admin_logout') }}">
    <input type="hidden" name="_csrf" value="{{ csrf_token() }}">
    <button type="submit">ログアウト</button>
  </form>
  {% else %}
  <a href="{{ url_for('home') }}">利用者画面へ</a>
  {% endif %}
{% endblock %}
{% block scripts %}<script src="{{ asset_url('admin.js') }}"></script>{% endblock %}
"""

# ---- admin/login.html … 管理画面: ログイン
ADMIN_LOGIN_HTML = r"""{% extends "admin/_layout.html" %}
{% block title %}管理者ログイン - {{ app_title }}{% endblock %}
{% block content %}
<div class="card login-box">
  <h2>管理者ログイン</h2>
  <form method="post" class="form-grid">
    <input type="hidden" name="_csrf" value="{{ csrf_token() }}">
    <div class="field">
      <label for="password">パスワード</label>
      <input type="password" id="password" name="password" autofocus required>
    </div>
    <button class="btn primary" type="submit">ログイン</button>
    {% if default_password %}
    <p class="help">初期パスワードは <code>admin</code> です。環境変数 <code>ADMIN_PASSWORD</code> で変更してください。</p>
    {% endif %}
  </form>
</div>
{% endblock %}
"""

# ---- admin/editor.html … 管理画面: エディタ（左: フロー全体 / 右: 選択中の項目）
ADMIN_EDITOR_HTML = r"""{% extends "admin/_layout.html" %}
{% block title %}{{ node.label if node else 'トップ画面' }} - 管理 - {{ app_title }}{% endblock %}
{% block main_class %}editor-wrap{% endblock %}

{% macro kind_tag(kind) %}<span class="kind-tag {{ kind }}">{{ '◆ 分岐' if kind == 'branch' else '▶ 動画手順書' }}</span>{% endmacro %}

{# ---- 左: フロー全体のツリー ---- #}
{% macro render(parent_id) %}
<ul>
  {% for n in tree.get(parent_id, []) %}
  <li>
    <a class="flow-row{% if node and node.id == n.id %} current{% endif %}" href="{{ url_for('admin_node', node_id=n.id) }}">
      <span class="flow-icon {{ n.kind }}">{{ '◆' if n.kind == 'branch' else '▶' }}</span>
      <span class="flow-label" data-label-of="{{ n.id }}">{{ n.label }}</span>
      {% if n.kind == 'branch' %}
        {% if not tree.get(n.id) %}<span class="flow-warn" title="選択肢がまだありません">!</span>{% endif %}
      {% else %}
        {% set st = stats.get(n.id) %}
        {% if not st %}<span class="flow-warn" title="ステップがまだありません">!</span>
        {% elif st.filled < st.cnt %}<span class="flow-warn" title="動画・画像が未登録のステップがあります">!</span>{% endif %}
      {% endif %}
    </a>
    {% if tree.get(n.id) %}{{ render(n.id) }}{% endif %}
  </li>
  {% endfor %}
</ul>
{% endmacro %}

{% block content %}
<div class="editor" id="editor"
     data-csrf="{{ csrf_token() }}"
     data-node-id="{{ node.id if node else '' }}">

  <aside class="side">
    <div class="side-head">フロー全体</div>
    <nav class="flow-tree" id="flow-tree">
      <a class="flow-row{% if not node %} current{% endif %}" href="{{ url_for('admin_index') }}">
        <span class="flow-icon home">🏠</span><span class="flow-label">トップ画面</span>
      </a>
      {{ render(none) }}
    </nav>
    <div class="side-legend">
      <div><span class="flow-icon branch">◆</span> 分岐（選択肢を出す）</div>
      <div><span class="flow-icon manual">▶</span> 動画手順書（ゴール）</div>
      <div><span class="flow-warn">!</span> 未完成の項目</div>
    </div>
  </aside>

  <section class="pane">
    {% if default_password %}
    <div class="warning-box">管理者パスワードが初期値（admin）のままです。環境変数 <code>ADMIN_PASSWORD</code> を設定してください。</div>
    {% endif %}

    <div class="pane-head">
      <div class="pane-path">
        <a href="{{ url_for('admin_index') }}">トップ画面</a>
        {% for p in path %}
          <span class="sep">→</span>
          {% if loop.last %}<strong data-label-of="{{ p.id }}">{{ p.label }}</strong>
          {% else %}<a href="{{ url_for('admin_node', node_id=p.id) }}">{{ p.label }}</a>{% endif %}
        {% endfor %}
      </div>
      <div class="pane-tools">
        <span class="save-state" id="save-state">変更は自動で保存されます</span>
        <a class="btn small" target="_blank"
           href="{{ url_for('view_node', node_id=node.id) if node else url_for('home') }}">利用者画面で確認 ↗</a>
      </div>
    </div>

    {# ================= この項目の設定 ================= #}
    {% if not node %}
    <div class="card">
      <div class="field">
        <label for="f-app-title">アプリのタイトル <span class="hint">すべての画面の左上と、ブラウザのタブに表示されます</span></label>
        <input type="text" id="f-app-title" class="title-input" data-save-setting="app_title" value="{{ app_title }}"
               placeholder="例: 出張申請 手順ナビ">
      </div>
    </div>

    {# ---- 動画フォルダ（共有ファイルサーバーのマウント先など）---- #}
    {% set ng = video_dirs.dirs|rejectattr('ok')|list %}
    <details class="card dirs-card" id="video-dirs"{% if ng %} open{% endif %}>
      <summary>
        <span class="dirs-title">動画フォルダ</span>
        <span class="badge">{{ video_dirs.dirs|length }}</span>
        {% if ng %}<span class="badge err">{{ ng|length }} 件に問題あり</span>{% endif %}
        <span class="hint">動画・画像の置き場所。ここに登録したフォルダの中の動画や画像を、手順書のステップに割り当てます</span>
      </summary>
      <div class="dirs-body">
        <ul class="dir-list">
          {% for d in video_dirs.dirs %}
          <li>
            <span class="badge {{ 'ok' if d.ok else 'err' }}">{{ d.status }}</span>
            <code title="{{ d.real }}">{{ d.path }}</code>
            <span class="badge">{{ '環境変数' if d.source == 'env' else '画面から追加' }}</span>
            {% if video_dirs.editable and d.removable %}
            <button type="button" class="btn small danger" data-remove-dir="{{ d.key }}">外す</button>
            {% endif %}
          </li>
          {% endfor %}
        </ul>
        {% if video_dirs.editable %}
        <form class="dir-add" id="add-dir" autocomplete="off">
          <input type="text" name="path" required aria-label="追加するフォルダのパス"
                 placeholder="追加するフォルダのパス（例: /mnt/share/動画手順）">
          <button type="submit" class="btn primary">＋ フォルダを追加</button>
        </form>
        {% endif %}
        <div class="hint">
          このアプリが動いているサーバーから見えるフォルダを指定します（共有ファイルサーバーはマウント先のパス）。
          このアプリはフォルダの中身を読むだけで、書き換えや削除はしません。<br>
          {% if video_dirs.editable %}環境変数 <code>VIDEO_DIRS</code> で決めたフォルダは、画面からは外せません。
          {% else %}フォルダの追加・削除は、環境変数 <code>VIDEO_DIRS</code> で行います。{% endif %}
        </div>
      </div>
    </details>
    {% else %}
    <div class="card">
      <div class="item-row">
        {{ kind_tag(node.kind) }}
        <div class="field grow">
          <label for="f-label">ボタン名 <span class="hint">ひとつ前の画面に出るボタンの文字</span></label>
          <input type="text" id="f-label" data-save="label" value="{{ node.label }}">
        </div>
        <div class="field grow">
          <label for="f-desc">補足 <span class="hint">ボタンの下に小さく表示（任意）</span></label>
          <input type="text" id="f-desc" data-save="description" value="{{ node.description }}">
        </div>
      </div>
      <details class="more">
        <summary>移動・種類の変更・削除</summary>
        <div class="more-grid">
          <div class="field">
            <label for="f-parent">別の場所へ移動 <span class="hint">配下ごと移動します</span></label>
            <select id="f-parent" data-save="parent_id" data-reload>
              <option value="" {% if not node.parent_id %}selected{% endif %}>トップ画面</option>
              {% for id, name in parent_options %}
              <option value="{{ id }}" {% if id == node.parent_id %}selected{% endif %}>{{ name }}</option>
              {% endfor %}
            </select>
          </div>
          <div class="field">
            {% set locked = (children|length > 0) or (steps|length > 0) %}
            <label for="f-kind">種類 {% if locked %}<span class="hint">中身（選択肢・ステップ）を空にすると変更できます</span>{% endif %}</label>
            <select id="f-kind" data-save="kind" data-reload {% if locked %}disabled{% endif %}>
              <option value="branch" {% if node.kind == 'branch' %}selected{% endif %}>分岐（さらに選択肢を出す）</option>
              <option value="manual" {% if node.kind == 'manual' %}selected{% endif %}>動画手順書（ゴール）</option>
            </select>
          </div>
          <div class="field">
            <span class="label">削除 <span class="hint">配下もすべて削除されます</span></span>
            <button type="button" class="btn danger" data-delete-node="{{ node.id }}" data-name="{{ node.label }}" data-current>この項目を削除</button>
          </div>
        </div>
      </details>
    </div>
    {% endif %}

    {# ================= 分岐: 利用者に見える画面をそのまま編集 ================= #}
    {% if not node or node.kind == 'branch' %}
    <div class="card screen-card">
      <div class="screen-caption">▼ {{ "このボタンを押したあと、利用者に表示される画面" if node else "利用者が最初に見る画面（ホーム）" }}</div>
      {% if node %}
      <input type="text" class="question-input" data-save="question" value="{{ node.question }}"
             placeholder="質問文を入力（例: 宿泊数を選んでください）" aria-label="質問文">
      {% else %}
      <input type="text" class="question-input" data-save-setting="home_question" value="{{ home_question }}"
             placeholder="{{ default_home_question }}" aria-label="トップ画面の質問文">
      {% endif %}

      <div class="choice-grid" id="choice-grid">
        {% for c in children %}
        <div class="choice-card" data-id="{{ c.id }}">
          <div class="choice-top">
            <span class="handle" title="ドラッグして並べ替え">⠿</span>
            {{ kind_tag(c.kind) }}
            <button type="button" class="x" data-delete-node="{{ c.id }}" data-name="{{ c.label }}" title="削除">×</button>
          </div>
          <input type="text" class="choice-label-input" data-save-node="{{ c.id }}" data-field="label"
                 value="{{ c.label }}" aria-label="ボタン名">
          <input type="text" class="choice-desc-input" data-save-node="{{ c.id }}" data-field="description"
                 value="{{ c.description }}" placeholder="補足（任意）" aria-label="補足">
          <a class="choice-open" href="{{ url_for('admin_node', node_id=c.id) }}">
            {% if c.kind == 'branch' %}
              選択肢 {{ tree.get(c.id, [])|length }} 件
            {% else %}
              {% set st = stats.get(c.id) %}ステップ {{ st.cnt if st else 0 }} 件
            {% endif %}
            <span>中身を編集 →</span>
          </a>
        </div>
        {% endfor %}

        <form class="choice-card add-card" id="add-choice" autocomplete="off">
          <div class="add-title">＋ 選択肢（ボタン）を追加</div>
          <input type="text" name="label" placeholder="ボタン名（例: 国内出張）" required aria-label="追加するボタン名">
          <div class="add-kinds">
            <button type="submit" name="kind" value="branch" class="btn small">◆ 分岐として追加</button>
            <button type="submit" name="kind" value="manual" class="btn small">▶ 動画手順書として追加</button>
          </div>
          <div class="hint">分岐＝さらに選択肢を出す ／ 動画手順書＝ゴール</div>
        </form>
      </div>
    </div>

    {# ================= 動画手順書: タイトルとステップ ================= #}
    {% else %}
    <div class="card">
      <div class="field">
        <label for="f-title">手順書のタイトル <span class="hint">動画画面のいちばん上に大きく表示されます</span></label>
        <input type="text" id="f-title" class="title-input" data-save="title" value="{{ node.title }}"
               placeholder="未入力の場合: {{ fallback_title }}">
      </div>
    </div>

    <div class="card">
      <h2>ステップ <span class="count">上から順に「次のステップ」で表示されます。⠿ をドラッグで並べ替え</span></h2>
      <ol class="step-list" id="step-list">
        {% for s in steps %}
        <li class="step-card" data-id="{{ s.id }}">
          <div class="step-side">
            <span class="handle" title="ドラッグして並べ替え">⠿</span>
            <span class="num">{{ loop.index }}</span>
          </div>
          <div class="step-media">
            {% set what = '画像' if s.media.kind == 'image' else '動画' %}
            {% if s.media.url %}
            {% if s.media.kind == 'image' %}
            <img src="{{ s.media.url }}" alt="" loading="lazy">
            {% else %}
            <video src="{{ s.media.url }}#t=0.1" controls preload="metadata"></video>
            {% endif %}
            <div class="media-file" title="{{ s.media.path or s.media.name }}">{{ s.media.name }}</div>
            {% elif s.media.missing %}
            <div class="media-missing">
              <span class="media-drop-icon">⚠</span>
              {{ what }}ファイルが見つかりません
              <small>フォルダがマウントされていないか、ファイルが移動・削除されています</small>
            </div>
            <div class="media-file missing">{{ s.media.path }}</div>
            {% else %}
            <button type="button" class="media-drop" data-pick-step="{{ s.id }}">
              <span class="media-drop-icon">🎬</span>
              フォルダから動画・画像を選ぶ
            </button>
            {% endif %}
            {% if s.media.url or s.media.missing %}
            <div class="media-actions">
              <button type="button" class="btn small" data-pick-step="{{ s.id }}">選び直す</button>
              <button type="button" class="btn small danger" data-remove-media="{{ s.id }}" data-what="{{ what }}">{{ what }}を外す</button>
            </div>
            {% endif %}
          </div>
          <div class="step-body">
            <input type="text" class="step-title-input" data-save-step="{{ s.id }}" data-field="title"
                   value="{{ s.title }}" placeholder="ステップのタイトル" aria-label="ステップのタイトル">
            <textarea data-save-step="{{ s.id }}" data-field="comment" aria-label="コメント"
                      placeholder="コメント（動画・画像の右側に表示されます。操作内容や注意点など）">{{ s.comment }}</textarea>
          </div>
          <button type="button" class="x" data-delete-step="{{ s.id }}" data-name="{{ s.title }}" title="このステップを削除">×</button>
        </li>
        {% endfor %}
      </ol>

      <div class="bulk-drop">
        <div class="bulk-main">＋ ステップを追加</div>
        <div class="hint">動画や画像をまとめて選ぶと、ファイル 1 つ = 1 ステップとして、ファイル名順に追加されます（例: 01_ログイン.mp4, 02_入力.png）</div>
        <div class="bulk-actions">
          <button type="button" class="btn primary" id="pick-many">フォルダから動画・画像を選んで追加</button>
          <button type="button" class="btn" id="add-empty-step">動画・画像なしでステップを追加</button>
        </div>
      </div>
    </div>
    {% endif %}
  </section>
</div>

{# ---- 動画フォルダを辿って動画・画像を選ぶダイアログ ---- #}
{% if node and node.kind == 'manual' %}
<div class="modal" id="picker" hidden>
  <div class="modal-box" role="dialog" aria-modal="true" aria-labelledby="picker-title">
    <div class="modal-head">
      <b id="picker-title">動画・画像を選ぶ</b>
      <button type="button" class="x" id="picker-close" title="閉じる" aria-label="閉じる">×</button>
    </div>
    <div class="modal-crumbs" id="picker-crumbs"></div>
    <div class="modal-body" id="picker-list"></div>
    <div class="modal-foot">
      <span class="hint">選べるのは、登録された動画フォルダの中の{{ media_ext }}です</span>
      <button type="button" class="btn primary" id="picker-add" hidden></button>
    </div>
  </div>
</div>
{% endif %}
{% endblock %}
"""


# =============================================================================
# CSS
# =============================================================================
# ---- base.css … 共通のスタイル
BASE_CSS = r"""/* 共通（配色・ヘッダー・ボタンなど） */
:root {
  /* やわらかいピンク系の配色 */
  --bg: #fdf5f7;
  --surface: #ffffff;
  --text: #4b3d43;
  --muted: #8f7c84;
  --line: #f3dfe6;
  --primary: #cf5682;
  --primary-dark: #b8436e;
  --primary-soft: #fdeaf0;
  --accent: #3f968a;
  --accent-soft: #e7f5f2;
  --danger: #d83a3a;
  --warn: #b0741a;
  --warn-soft: #fff6e5;
  --radius: 16px;
  --topbar-h: 48px; /* 上部バーの高さ（全画面共通） */
  --shadow: 0 1px 2px rgba(176, 104, 130, .08), 0 4px 14px rgba(176, 104, 130, .10);
}

* { box-sizing: border-box; }
[hidden] { display: none !important; }
html, body { margin: 0; }
body {
  font-family: "Hiragino Maru Gothic ProN", "Segoe UI", "Hiragino Kaku Gothic ProN", "Hiragino Sans", Meiryo, "Yu Gothic UI", sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.6;
  min-height: 100vh;
}
a { color: var(--primary); }
h1, h2, h3 { line-height: 1.35; }

/* ---------- ヘッダー ---------- */
.topbar {
  display: flex; align-items: center; justify-content: space-between;
  gap: 16px; padding: 0 24px; height: var(--topbar-h);
  background: linear-gradient(90deg, #f9cfdc, #fde3ea); color: #6d3048;
  border-bottom: 1px solid #f3c3d2;
}
.brand { color: #6d3048; text-decoration: none; font-weight: 700; font-size: 1.05rem; display: flex; align-items: center; gap: 10px; }
.brand-mark {
  display: inline-grid; place-items: center; width: 28px; height: 28px; border-radius: 8px;
  background: var(--primary); font-size: .75rem;
}
.topbar-links { display: flex; align-items: center; gap: 16px; }
.topbar-links a, .topbar-links button {
  color: #9a5b73; text-decoration: none; font-size: .9rem; background: none; border: 0; cursor: pointer; font-family: inherit; padding: 0;
}
.topbar-links a:hover, .topbar-links button:hover { color: #5a2038; }
.topbar-links form { margin: 0; }

.container { max-width: 1040px; margin: 0 auto; padding: 24px; }

/* ---------- フラッシュ ---------- */
.flashes { max-width: 1040px; margin: 16px auto 0; padding: 0 24px; }
.flash { padding: 10px 14px; border-radius: 8px; margin-bottom: 8px; background: var(--accent-soft); color: var(--accent); border: 1px solid #b7e2dc; }
.flash-error { background: #fdecec; color: var(--danger); border-color: #f6c2c2; }

/* ---------- ボタン ---------- */
.btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 6px;
  padding: 8px 18px; border-radius: 999px; border: 1px solid #ecd3db;
  background: var(--surface); color: var(--text); font: inherit; font-size: .95rem;
  text-decoration: none; cursor: pointer; transition: background .15s, border-color .15s;
}
.btn:hover { background: #fbeef2; }
.btn:disabled { opacity: .4; cursor: not-allowed; }
.btn.primary { background: var(--primary); border-color: var(--primary); color: #fff; }
.btn.primary:hover { background: var(--primary-dark); }
.btn.danger { color: var(--danger); border-color: #f3c4c4; }
.btn.danger:hover { background: #fdecec; }
.btn.small { padding: 4px 10px; font-size: .82rem; }
.btn.big { padding: 14px 28px; font-size: 1.05rem; font-weight: 600; min-width: 200px; }

/* ---------- エラー ---------- */
.error-box { text-align: center; padding: 60px 20px; }
.error-code { font-size: 4rem; font-weight: 800; color: #e3ccd4; }
"""

# ---- public.css … 利用者画面のスタイル
PUBLIC_CSS = r"""/* 利用者画面（選択画面・動画手順書） */
/* 区切りのない長い文字（英数字の連続・URL など）も、枠の中で折り返す */
.public main { overflow-wrap: anywhere; }

/* ---------- 最初の入り口の名称（常時表示・リンクではない） ---------- */
.entry-name { margin: 0 4px 12px; font-size: 1.25rem; font-weight: 700; }

/* ---------- 選択結果のフロー ---------- */
.navbar {
  display: flex; align-items: center; gap: 12px;
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius);
  padding: 8px; box-shadow: var(--shadow); margin-bottom: 28px;
}
.crumbs {
  flex: 1; display: flex; align-items: center; flex-wrap: wrap; row-gap: 6px;
  list-style: none; margin: 0; padding: 4px; gap: 0; scrollbar-width: thin;
}
.crumbs li { display: flex; align-items: center; }
/* 先頭の項目にも矢印を付ける（入り口の名称から続く選択だと分かるように） */
.crumbs li::before { content: "→"; color: #c2aeb6; margin: 0 8px; }
.crumbs li:first-child::before { margin-left: 4px; }
.crumbs a {
  text-decoration: none; color: var(--text); padding: 4px 10px; border-radius: 999px;
  background: #fbeef2; font-size: .9rem;
}
.crumbs a:hover { background: var(--primary-soft); color: var(--primary); }
.crumbs a.current { background: var(--primary); color: #fff; font-weight: 600; }

/* ---------- 選択画面 ---------- */
.choice-screen { text-align: center; padding: 12px 0 40px; }
.question { font-size: 1.75rem; margin: 12px 0 8px; }
.lead { color: var(--muted); margin: 0 0 8px; }
.choices {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 16px; margin-top: 32px; text-align: left;
}
.choice-btn {
  position: relative; display: flex; flex-direction: column; justify-content: center; gap: 6px;
  min-height: 120px; padding: 22px 24px; border-radius: 16px;
  background: var(--surface); border: 2px solid var(--line); box-shadow: var(--shadow);
  text-decoration: none; color: var(--text);
  transition: transform .12s, border-color .12s, box-shadow .12s;
}
.choice-btn:hover { transform: translateY(-2px); border-color: var(--primary); box-shadow: 0 8px 20px rgba(207, 86, 130, .18); }
.choice-btn:focus-visible { outline: 3px solid #f0a9c0; outline-offset: 2px; }
.choice-label { font-size: 1.3rem; font-weight: 700; }
.choice-desc { color: var(--muted); font-size: .9rem; }
.choice-badge {
  align-self: flex-start; font-size: .75rem; font-weight: 600; padding: 2px 10px; border-radius: 999px;
  background: var(--accent-soft); color: var(--accent);
}
.empty {
  margin-top: 24px; padding: 32px; border: 2px dashed var(--line); border-radius: var(--radius);
  color: var(--muted); text-align: center; background: var(--surface);
}

/* ---------- 動画手順書 ----------
   動画をできるだけ大きく見せる。ページ全体はスクロールさせない。
   横長の画面: 左に動画（画面の高さいっぱい）、右の列にタイトル・ステップ・説明・前後ボタン。
   右の列の幅は「動画が 16:9 で高さいっぱいになったときに余る幅」に自動で合わせる。 */
body.fit { height: 100vh; height: 100dvh; min-height: 0; display: flex; flex-direction: column; }
body.fit .topbar { flex: none; }
body.fit .flashes { flex: none; }
.fit-main { flex: 1; min-height: 0; width: 100%; display: flex; flex-direction: column; padding: 10px 14px; }

section.manual {
  flex: 1; min-height: 0; display: grid; gap: 14px;
  grid-template-columns: minmax(0, 1fr) clamp(300px, calc(100vw - (100dvh - var(--topbar-h) - 20px) * 16 / 9 - 44px), 520px);
  grid-template-rows: minmax(0, 1fr);
}
section.manual.manual-empty { display: block; max-width: 720px; width: 100%; margin: 0 auto; }
.media-col { min-width: 0; min-height: 0; display: flex; }
.media-pane {
  flex: 1; min-width: 0; min-height: 0; background: #2b2327; border-radius: var(--radius); overflow: hidden;
  display: flex; align-items: center; justify-content: center; box-shadow: var(--shadow);
}
.media-pane video, .media-pane img { width: 100%; height: 100%; object-fit: contain; background: transparent; }
.no-media { color: #c2aeb6; text-align: center; padding: 16px; }
/* 動画・画像が未登録のときは黒ではなく淡い色の枠にする */
.media-pane:has(.no-media:not([hidden])) { background: #fbeef2; border: 2px dashed #f0cdd8; box-shadow: none; }
.media-pane:has(.no-media:not([hidden])) .no-media { color: var(--muted); }
.no-media-icon { font-size: 2.6rem; margin-bottom: 4px; }

.side-col { min-width: 0; min-height: 0; display: flex; flex-direction: column; gap: 10px; }
.manual-head { flex: none; padding: 12px 16px; font-weight: 700; font-size: .9rem; border-bottom: 1px solid var(--line); }
section.manual .entry-name { margin: 0 2px 4px; font-size: 1rem; }
.manual-title { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; }
.manual-kicker {
  flex: none; font-size: .72rem; font-weight: 700; color: var(--accent); background: var(--accent-soft);
  padding: 2px 10px; border-radius: 999px; letter-spacing: .05em;
}
.manual-title h1 { margin: 0; font-size: 1.25rem; flex-basis: 100%; }
.manual-title .lead { margin: 0; font-size: .85rem; }

/* ステップ一覧（番号。マウスを乗せるとタイトル） */
.stepper { display: flex; flex-wrap: wrap; gap: 6px; list-style: none; margin: 8px 0 0; padding: 0; }
.stepper button {
  width: 32px; height: 32px; border-radius: 50%; border: 2px solid var(--line); background: var(--surface);
  font: inherit; font-size: .85rem; font-weight: 700; color: var(--muted); cursor: pointer; padding: 0;
}
.stepper button:hover { border-color: #f0a9c0; color: var(--primary); }
.stepper button.visited { border-color: #f0a9c0; background: var(--primary-soft); color: var(--primary); }
.stepper button.active { border-color: var(--primary); background: var(--primary); color: #fff; }

/* 現在のステップの見出し */
.step-head {
  flex: none; display: flex; align-items: center; gap: 12px; padding: 10px 14px;
  background: var(--surface); border: 1px solid var(--line); border-left: 6px solid var(--primary);
  border-radius: var(--radius); box-shadow: var(--shadow);
}
.step-num {
  flex: none; width: 40px; height: 40px; border-radius: 50%; display: grid; place-items: center;
  background: var(--primary); color: #fff; font-size: 1.3rem; font-weight: 800;
}
.step-label { font-size: .76rem; font-weight: 700; color: var(--primary); letter-spacing: .04em; line-height: 1.3; }
.step-head h2 { margin: 0; font-size: 1.2rem; line-height: 1.3; }

.comment-pane {
  flex: 1 1 0; min-height: 60px; background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius);
  padding: 14px 18px; box-shadow: var(--shadow); display: flex; flex-direction: column;
}
.comment-head { flex: none; font-size: .78rem; font-weight: 700; color: var(--muted); padding-bottom: 8px; margin-bottom: 10px; border-bottom: 1px solid var(--line); }
.comment { white-space: pre-wrap; overflow-y: auto; flex: 1; min-height: 0; font-size: 1.02rem; }
.side-spacer { flex: 1 1 0; display: none; }
.comment-pane[hidden] ~ .side-spacer { display: block; } /* 完了画面ではボタンを下端に寄せる */

.step-controls { flex: none; display: flex; gap: 8px; }
.step-controls .btn.big { flex: 1; min-width: 0; padding: 12px 8px; font-size: 1rem; white-space: nowrap; }
.manual-empty .step-controls { margin-top: 16px; }
.manual-empty .step-controls .btn.big { flex: none; padding: 12px 28px; }

.done {
  flex: 1; min-height: 0; overflow: auto; display: flex; flex-direction: column; align-items: center; justify-content: center;
  text-align: center; padding: 20px; background: var(--surface); border-radius: var(--radius);
  border: 1px solid var(--line); box-shadow: var(--shadow);
}
.done h2, .done p { margin: 4px 0; }
.done-icon {
  flex: none; width: 64px; height: 64px; margin-bottom: 8px; border-radius: 50%; display: grid; place-items: center;
  background: var(--accent-soft); color: var(--accent); font-size: 2rem; font-weight: 700;
}
.done-actions { display: flex; gap: 12px; justify-content: center; margin-top: 14px; flex-wrap: wrap; }

/* 縦長〜正方形に近い画面: 動画を横幅いっぱいにして上に、説明とボタンを下に */
@media (max-aspect-ratio: 8/5) {
  section.manual { display: flex; flex-direction: column; gap: 10px; }
  .side-col { display: contents; }
  .manual-head { order: 1; display: flex; flex-wrap: wrap; align-items: center; gap: 4px 16px; }
  .manual-head .entry-name { flex-basis: 100%; margin-bottom: 0; }
  .manual-title { flex: 1 1 auto; }
  .manual-title h1 { flex-basis: auto; }
  .stepper { margin: 0; }
  /* 見出しや説明が長くて高さが足りないときは、動画・画像の枠のほうを縮めて、説明欄を残す */
  .media-col { order: 2; flex: 0 1 auto; min-height: 150px; }
  .media-pane { flex: none; width: 100%; aspect-ratio: 16 / 9; max-height: calc(100dvh - 420px); min-height: 150px; }
  .done { flex: none; width: 100%; min-height: 240px; }
  .step-head { order: 3; padding: 8px 14px; }
  .comment-pane { order: 4; min-height: 110px; }
  .side-spacer { order: 4; }
  .step-controls { order: 5; }
}

@media (max-width: 900px) {
  .fit-main { padding: 8px 10px; }
  .question { font-size: 1.4rem; }
  .btn.big { min-width: 0; }
}
"""

# ---- admin.css … 管理画面のスタイル
ADMIN_CSS = r"""/* 管理画面 */
.admin .topbar { background: linear-gradient(90deg, #f6cbe0, #f1dcf4); position: sticky; top: 0; z-index: 20; }
.admin-tag { font-size: .7rem; background: #fff; color: var(--primary); font-weight: 700; padding: 1px 8px; border-radius: 999px; margin-left: 4px; }
.admin .flashes { max-width: none; }
.card {
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius);
  padding: 20px 24px; box-shadow: var(--shadow); margin-bottom: 16px;
}
.card h2 { margin: 0 0 14px; font-size: 1.1rem; display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }
.card h2 .count { font-size: .8rem; color: var(--muted); font-weight: 400; }
.warning-box { background: var(--warn-soft); color: var(--warn); border: 1px solid #f7d9a6; padding: 10px 14px; border-radius: 8px; margin-bottom: 16px; font-size: .9rem; }
.help { color: var(--muted); font-size: .9rem; }
.hint { font-weight: 400; color: var(--muted); font-size: .8rem; }
.login-box { max-width: 380px; margin: 60px auto; }
.form-grid { display: grid; gap: 14px; }

.field label, .field .label { display: block; font-weight: 600; font-size: .88rem; margin-bottom: 4px; }
.field label .hint, .field .label .hint { margin-left: 6px; }
input[type=text], input[type=password], textarea, select {
  width: 100%; padding: 9px 12px; border: 1px solid #ecd3db; border-radius: 8px;
  font: inherit; font-size: .95rem; background: #fff; color: var(--text);
}
input[type=text]:focus, input[type=password]:focus, textarea:focus, select:focus {
  outline: none; border-color: var(--primary); box-shadow: 0 0 0 3px rgba(207, 86, 130, .18);
}
select:disabled { background: #fbeef2; color: var(--muted); }
textarea { min-height: 84px; resize: vertical; }

.kind-tag { font-size: .72rem; font-weight: 700; padding: 2px 9px; border-radius: 999px; flex: none; white-space: nowrap; }
.kind-tag.branch { background: var(--primary-soft); color: var(--primary); }
.kind-tag.manual { background: var(--accent-soft); color: var(--accent); }

/* ---------- レイアウト: 左ツリー + 右編集 ---------- */
.editor-wrap { padding: 20px 24px 60px; }
.editor { display: grid; grid-template-columns: 300px minmax(0, 1fr); gap: 20px; align-items: start; max-width: 1500px; margin: 0 auto; }
.side {
  position: sticky; top: calc(var(--topbar-h) + 20px); max-height: calc(100vh - var(--topbar-h) - 40px); display: flex; flex-direction: column;
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow);
}
.side-head { flex: none; padding: 12px 16px; font-weight: 700; font-size: .9rem; border-bottom: 1px solid var(--line); }
.flow-tree { overflow: auto; padding: 8px; flex: 1; }
.flow-tree ul { list-style: none; margin: 0; padding: 0 0 0 14px; margin-left: 11px; border-left: 1px solid var(--line); }
.flow-row {
  display: flex; align-items: center; gap: 6px; padding: 5px 8px; border-radius: 6px;
  text-decoration: none; color: var(--text); font-size: .9rem; white-space: nowrap;
}
.flow-row:hover { background: #fbeef2; }
.flow-row.current { background: var(--primary); color: #fff; font-weight: 600; }
.flow-row.current .flow-icon { color: #fff; }
.flow-label { overflow: hidden; text-overflow: ellipsis; }
.flow-icon { flex: none; width: 16px; text-align: center; font-size: .7rem; }
.flow-icon.branch { color: var(--primary); }
.flow-icon.manual { color: var(--accent); }
.flow-icon.home { font-size: .85rem; }
.flow-warn {
  flex: none; display: inline-grid; place-items: center; width: 16px; height: 16px; border-radius: 50%;
  background: #f0a94a; color: #fff; font-size: .7rem; font-weight: 700; margin-left: auto;
}
.side-legend { border-top: 1px solid var(--line); padding: 10px 16px; font-size: .78rem; color: var(--muted); display: grid; gap: 3px; }
.side-legend div { display: flex; align-items: center; gap: 6px; }
.side-legend .flow-warn { margin-left: 0; }

.pane-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 14px; }
.pane-path { font-size: 1.05rem; display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.pane-path a { color: var(--muted); text-decoration: none; }
.pane-path a:hover { color: var(--primary); text-decoration: underline; }
.pane-path .sep { color: #e3ccd4; }
.pane-path strong { font-size: 1.25rem; }
.pane-tools { display: flex; align-items: center; gap: 12px; }
.save-state { font-size: .82rem; color: var(--muted); }
.save-state.saved { color: var(--accent); }
.save-state.saving { color: var(--primary); }
.save-state.error { color: var(--danger); font-weight: 600; }

/* ---------- この項目 ---------- */
.item-row { display: flex; align-items: flex-end; gap: 14px; flex-wrap: wrap; }
.item-row .kind-tag { margin-bottom: 10px; }
.field.grow { flex: 1; min-width: 220px; }
details.more { margin-top: 12px; }
details.more > summary { cursor: pointer; color: var(--muted); font-size: .85rem; width: fit-content; }
details.more > summary:hover { color: var(--primary); }
.more-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 14px; margin-top: 12px; padding-top: 12px; border-top: 1px dashed var(--line); }

/* ---------- 分岐: 利用者画面そのままの編集 ---------- */
.screen-card { background: var(--bg); border-style: dashed; border-color: #f5c6d5; padding: 16px 24px 28px; }
.screen-caption { font-size: .8rem; color: var(--primary); font-weight: 600; margin-bottom: 14px; }
input.question-input {
  display: block; max-width: 760px; margin: 0 auto; text-align: center; font-size: 1.5rem; font-weight: 700;
  padding: 10px 14px; border: 2px dashed #f5c6d5; background: #fff;
}
.choice-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 14px; margin-top: 22px; }
.choice-card {
  display: flex; flex-direction: column; gap: 8px; padding: 12px 14px 14px; border-radius: 14px;
  background: var(--surface); border: 2px solid var(--line); box-shadow: var(--shadow); min-height: 170px;
}
.choice-card.dragging, .step-card.dragging { opacity: .35; border-style: dashed; border-color: var(--primary); }
.choice-top { display: flex; align-items: center; gap: 8px; }
.handle { cursor: grab; color: #c2aeb6; font-size: 1.1rem; line-height: 1; padding: 2px 4px; border-radius: 4px; user-select: none; }
.handle:hover { background: #fbeef2; color: var(--text); }
.x {
  margin-left: auto; width: 26px; height: 26px; border-radius: 6px; border: 0; background: transparent;
  color: #c2aeb6; font-size: 1.1rem; line-height: 1; cursor: pointer; flex: none;
}
.x:hover { background: #fdecec; color: var(--danger); }
input.choice-label-input { font-size: 1.15rem; font-weight: 700; border-color: transparent; padding: 6px 8px; background: #fef8fa; }
input.choice-desc-input { font-size: .85rem; border-color: transparent; padding: 5px 8px; background: #fef8fa; color: var(--muted); }
input.choice-label-input:hover, input.choice-desc-input:hover { border-color: #ecd3db; }
.choice-open {
  margin-top: auto; display: flex; justify-content: space-between; align-items: center; gap: 8px;
  font-size: .82rem; color: var(--muted); text-decoration: none; padding: 7px 10px; border-radius: 8px; background: var(--primary-soft);
}
.choice-open span { color: var(--primary); font-weight: 600; }
.choice-open:hover { background: #fbd9e4; }
.add-card { border-style: dashed; border-color: #f5c6d5; background: #fffafc; box-shadow: none; justify-content: center; }
.add-title { font-weight: 700; color: var(--primary); }
.add-kinds { display: flex; gap: 6px; flex-wrap: wrap; }
.add-kinds .btn { flex: 1; white-space: nowrap; }

/* ---------- 動画手順書: ステップ ---------- */
input.title-input { font-size: 1.2rem; font-weight: 700; padding: 10px 14px; }
.step-list { list-style: none; margin: 0 0 16px; padding: 0; display: grid; gap: 10px; }
.step-card {
  display: grid; grid-template-columns: auto 240px minmax(0, 1fr) auto; gap: 14px; align-items: start;
  padding: 12px; border: 1px solid var(--line); border-radius: 12px; background: #fff;
}
.step-side { display: flex; flex-direction: column; align-items: center; gap: 8px; padding-top: 4px; }
.step-side .num {
  width: 30px; height: 30px; border-radius: 50%; display: grid; place-items: center;
  background: var(--primary); color: #fff; font-weight: 700; font-size: .9rem;
}
.step-media { position: relative; border-radius: 8px; }
.step-media video, .step-media img { display: block; width: 100%; aspect-ratio: 16 / 9; background: #000; border-radius: 8px; }
.step-media img { object-fit: contain; }
.media-actions { display: flex; gap: 6px; margin-top: 6px; }
.media-file { margin-top: 5px; font-size: .74rem; color: var(--muted); line-height: 1.35; overflow-wrap: anywhere; }
.media-file.missing { color: var(--warn); }
.media-drop, .media-missing {
  display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center;
  width: 100%; aspect-ratio: 16 / 9; border: 2px dashed #e3ccd4; border-radius: 8px; background: #fef8fa;
  color: var(--muted); font: inherit; font-size: .82rem; font-weight: 400; padding: 8px;
}
.media-drop { cursor: pointer; }
.media-missing { border-color: #f7d9a6; background: var(--warn-soft); color: var(--warn); font-weight: 600; }
.media-missing small { font-weight: 400; font-size: .72rem; margin-top: 2px; }
.media-drop:hover { border-color: var(--primary); color: var(--primary); background: var(--primary-soft); }
.media-drop-icon { font-size: 1.6rem; }
.step-body { display: grid; gap: 8px; }
input.step-title-input { font-weight: 700; font-size: 1.05rem; }
.bulk-drop {
  border: 2px dashed #f5c6d5; border-radius: 12px; background: #fffafc; padding: 22px; text-align: center;
  display: grid; gap: 8px; justify-items: center;
}
.bulk-main { font-weight: 700; color: var(--primary); }
.bulk-actions { display: flex; gap: 10px; flex-wrap: wrap; justify-content: center; margin-top: 6px; }

/* ---------- 動画フォルダの登録（トップ画面） ---------- */
.badge { font-size: .72rem; font-weight: 600; padding: 2px 9px; border-radius: 999px; background: #f6e9ee; color: var(--muted); white-space: nowrap; flex: none; }
.badge.ok { background: var(--accent-soft); color: var(--accent); }
.badge.err { background: var(--warn-soft); color: var(--warn); }
.dirs-card > summary { cursor: pointer; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; list-style: none; }
.dirs-card > summary::-webkit-details-marker { display: none; }
.dirs-card > summary::before { content: "▸"; color: var(--primary); font-size: .8rem; }
.dirs-card[open] > summary::before { content: "▾"; }
.dirs-title { font-weight: 600; font-size: .88rem; }
.dirs-body { display: grid; gap: 12px; margin-top: 14px; padding-top: 12px; border-top: 1px dashed var(--line); }
.dir-list { list-style: none; margin: 0; padding: 0; }
.dir-list li { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 7px 0; border-bottom: 1px solid var(--line); }
.dir-list code { flex: 1; min-width: 200px; font-size: .85rem; overflow-wrap: anywhere; }
.dir-add { display: flex; gap: 8px; flex-wrap: wrap; }
.dir-add input { flex: 1; min-width: 240px; }

/* ---------- 動画フォルダを辿って選ぶダイアログ ---------- */
body.modal-open { overflow: hidden; }
.modal {
  position: fixed; inset: 0; z-index: 50; display: grid; place-items: center; padding: 20px;
  background: rgba(75, 61, 67, .45);
}
.modal[hidden] { display: none; }
.modal-box {
  width: min(760px, 100%); height: min(640px, 100%); display: flex; flex-direction: column;
  background: var(--surface); border-radius: var(--radius); box-shadow: 0 20px 50px rgba(75, 61, 67, .3); overflow: hidden;
}
.modal-head { display: flex; align-items: center; gap: 10px; padding: 12px 12px 12px 20px; border-bottom: 1px solid var(--line); }
.modal-crumbs { display: flex; align-items: center; flex-wrap: wrap; gap: 2px; padding: 8px 14px; background: var(--bg); border-bottom: 1px solid var(--line); font-size: .85rem; }
.modal-crumbs button { border: 0; background: transparent; color: var(--primary); font: inherit; cursor: pointer; padding: 2px 6px; border-radius: 6px; overflow-wrap: anywhere; text-align: left; }
.modal-crumbs button:hover { background: var(--primary-soft); }
.modal-crumbs button:last-child { color: var(--text); font-weight: 600; }
.modal-crumbs .sep { color: #e3ccd4; }
.modal-body { flex: 1; min-height: 0; overflow: auto; padding: 6px; }
.modal-foot { display: flex; align-items: center; gap: 8px 12px; flex-wrap: wrap; padding: 10px 16px; border-top: 1px solid var(--line); }
.modal-foot .btn { margin-left: auto; }
.fs-row {
  display: flex; align-items: center; gap: 10px; width: 100%; padding: 9px 12px; border: 0; border-radius: 8px;
  background: transparent; color: var(--text); font: inherit; font-size: .92rem; text-align: left; cursor: pointer;
}
.fs-row:hover { background: var(--primary-soft); }
.fs-row.problem { cursor: default; color: var(--warn); background: var(--warn-soft); margin-bottom: 4px; }
.fs-row.all { color: var(--muted); font-size: .85rem; border-bottom: 1px solid var(--line); border-radius: 0; }
.fs-row input[type=checkbox] { flex: none; width: 18px; height: 18px; accent-color: var(--primary); }
.fs-icon { flex: none; width: 20px; text-align: center; }
.fs-name { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.fs-meta { flex: none; font-size: .78rem; color: var(--muted); white-space: nowrap; }
.fs-row.problem .fs-meta { color: var(--warn); white-space: normal; text-align: right; }
.fs-note { padding: 14px; color: var(--muted); font-size: .88rem; }
.fs-note.error { color: var(--danger); }
.fs-note a { color: var(--primary); }

@media (max-width: 1000px) {
  .editor { grid-template-columns: 1fr; }
  .side { position: static; max-height: 260px; }
  .step-card { grid-template-columns: auto minmax(0, 1fr) auto; }
  .step-media { grid-column: 2; }
  .step-body { grid-column: 2; }
  .step-card > .x { grid-column: 3; grid-row: 1; }
}
"""


# =============================================================================
# JavaScript
# =============================================================================
# ---- manual.js … 動画手順書の画面の動き（ステップの切り替え）
MANUAL_JS = r"""/* 動画手順書のステップ切り替え（動画・画像 / ステップ見出し / 説明 / 前後ボタン） */
(function () {
  var dataEl = document.getElementById('steps-data');
  if (!dataEl) return;
  var steps = JSON.parse(dataEl.textContent);
  if (!steps.length) return;

  var $ = function (id) { return document.getElementById(id); };
  var done = $('done');
  var stepOnly = Array.prototype.slice.call(document.querySelectorAll('[data-step-only]')); // 完了画面では隠す部分
  var player = $('player'), image = $('step-image'), noMedia = $('no-media'), noMediaText = $('no-media-text');
  var NOT_SET = 'この手順の動画・画像はまだ登録されていません';
  var NOT_FOUND = '動画・画像を表示できません（ファイルが見つからないか、表示できない形式です）';
  var label = $('step-label'), title = $('step-title'), comment = $('step-comment');
  var prevBtn = $('step-prev'), nextBtn = $('step-next');
  var dots = Array.prototype.slice.call(document.querySelectorAll('#step-dots button'));
  var idx = 0;

  function indexFromHash() {
    if (location.hash === '#done') return steps.length;
    var m = location.hash.match(/^#step-(\d+)$/);
    if (m) {
      var n = parseInt(m[1], 10) - 1;
      if (n >= 0 && n < steps.length) return n;
    }
    return 0;
  }

  // 動画（player）・画像（image）・案内文（noMedia）のうち、el だけを出す
  function showOnly(el) {
    [player, image, noMedia].forEach(function (x) { x.hidden = x !== el; });
    if (el !== player) {   // 動画を止めて手放す
      player.pause();
      player.removeAttribute('src');
      player.load();
    }
    if (el !== image) image.removeAttribute('src');
  }

  function showMessage(message) {
    noMediaText.textContent = message;
    showOnly(noMedia);
  }

  // 表示中に動画フォルダのファイルが読めなくなったとき（共有フォルダの切断・ファイルの移動など）
  [player, image].forEach(function (el) {
    el.addEventListener('error', function () {
      if (el.getAttribute('src')) showMessage(NOT_FOUND);
    });
  });

  function show(i, autoplay) {
    idx = Math.max(0, Math.min(i, steps.length));
    var finished = idx === steps.length;

    dots.forEach(function (d, j) {
      d.classList.toggle('active', j === idx);
      d.classList.toggle('visited', j < idx);
    });
    if (dots[idx] && dots[idx].scrollIntoView) dots[idx].scrollIntoView({ block: 'nearest', inline: 'nearest' });
    stepOnly.forEach(function (el) { el.hidden = finished; });
    done.hidden = !finished;
    // 最初のステップでは「前へ」で直前の選択画面に戻る
    prevBtn.textContent = idx === 0 ? '◀ 選択画面に戻る' : '◀ 前のステップ';

    if (finished) {
      player.pause();
      nextBtn.hidden = true;
      history.replaceState(null, '', '#done');
      return;
    }

    var s = steps[idx];
    if (!s.media_url) {
      showMessage(s.media_missing ? NOT_FOUND : NOT_SET);
    } else if (s.media_kind === 'image') {
      if (image.getAttribute('src') !== s.media_url) image.src = s.media_url;
      image.alt = s.title;
      showOnly(image);
    } else {
      if (player.getAttribute('src') !== s.media_url) {
        player.src = s.media_url;
        player.load();
      }
      showOnly(player);
      if (autoplay) {
        var p = player.play();
        if (p && p.catch) p.catch(function () { /* 自動再生不可でも無視 */ });
      }
    }

    $('step-num').textContent = idx + 1;
    label.textContent = 'ステップ ' + (idx + 1) + ' / ' + steps.length;
    title.textContent = s.title;
    comment.textContent = s.comment || '（コメントはありません）';
    comment.scrollTop = 0;
    nextBtn.hidden = false;
    nextBtn.textContent = idx === steps.length - 1 ? '完了 ✓' : '次のステップ ▶';
    history.replaceState(null, '', '#step-' + (idx + 1));
  }

  prevBtn.addEventListener('click', function () {
    if (idx === 0) location.href = prevBtn.dataset.backUrl;
    else show(idx - 1, true);
  });
  nextBtn.addEventListener('click', function () { show(idx + 1, true); });
  $('restart').addEventListener('click', function () { show(0, true); });
  dots.forEach(function (d) {
    d.addEventListener('click', function () { show(parseInt(d.dataset.index, 10), true); });
  });

  // キーボード: ← → でステップ移動（動画や入力欄にフォーカスがあるときは除く）
  document.addEventListener('keydown', function (e) {
    var tag = (e.target.tagName || '').toUpperCase();
    if (tag === 'VIDEO' || tag === 'INPUT' || tag === 'TEXTAREA' || e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.key === 'ArrowRight' && idx < steps.length) show(idx + 1, true);
    if (e.key === 'ArrowLeft' && idx > 0) show(idx - 1, true);
  });

  show(indexFromHash(), false);
})();
"""

# ---- admin.js … 管理画面の動き（自動保存・並べ替え・フォルダから選ぶ）
ADMIN_JS = r"""/*
 * 管理画面エディタ
 *  - 入力欄は変更するとその場で自動保存
 *  - 選択肢・ステップは ⠿ をドラッグして並べ替え
 *  - 動画・画像は、登録した動画フォルダ（共有ファイルサーバーのマウント先など）を辿って選ぶ
 */
(function () {
  var ed = document.getElementById('editor');
  if (!ed) return;

  var csrf = ed.dataset.csrf;
  var nodeId = ed.dataset.nodeId; // トップ画面のときは空文字
  var stateEl = document.getElementById('save-state');
  var inflight = [];

  // ---------- 通信 ----------
  function setState(cls, text) {
    if (!stateEl) return;
    stateEl.className = 'save-state ' + cls;
    stateEl.textContent = text;
  }

  // fields の値が配列なら、同じ名前で複数送る。quiet = true は「保存」ではない問い合わせ（フォルダを開く等）
  function post(url, fields, quiet) {
    var fd = new FormData();
    Object.keys(fields || {}).forEach(function (k) {
      [].concat(fields[k]).forEach(function (v) { fd.append(k, v); });
    });
    if (!quiet) setState('saving', '保存中…');
    var p = new Promise(function (resolve, reject) {
      var xhr = new XMLHttpRequest();
      xhr.open('POST', url);
      xhr.setRequestHeader('X-Requested-With', 'XMLHttpRequest');
      xhr.setRequestHeader('X-CSRF-Token', csrf);
      xhr.addEventListener('load', function () {
        var json = null;
        try { json = JSON.parse(xhr.responseText); } catch (e) { /* ignore */ }
        if (xhr.status < 300 && json && !json.error) resolve(json);
        else reject(new Error((json && json.error) || 'エラーが発生しました（' + xhr.status + '）'));
      });
      xhr.addEventListener('error', function () { reject(new Error('通信エラーが発生しました')); });
      xhr.send(fd);
    });
    if (quiet) return p;
    inflight.push(p);
    var settle = function (ok) {
      inflight.splice(inflight.indexOf(p), 1);
      if (!ok) setState('error', '⚠ 保存できませんでした');
      else if (!inflight.length) setState('saved', '✓ 保存しました');
    };
    p.then(function () { settle(true); }, function () { settle(false); });
    return p;
  }

  function fail(err) { alert(err.message); }

  // 構造が変わったとき（追加・削除・並べ替え）は保存完了を待って再読み込み
  function reload(flag) {
    var go = function () {
      try {
        sessionStorage.setItem('admin.scroll', String(window.scrollY));
        if (flag) sessionStorage.setItem('admin.focus', flag);
      } catch (e) { /* ignore */ }
      location.reload();
    };
    Promise.all(inflight.map(function (p) { return p.catch(function () {}); })).then(go);
  }

  // ---------- 自動保存 ----------
  function saveTarget(el) {
    if (el.dataset.save) return { url: '/admin/api/nodes/' + nodeId, field: el.dataset.save, node: nodeId };
    if (el.dataset.saveNode) return { url: '/admin/api/nodes/' + el.dataset.saveNode, field: el.dataset.field, node: el.dataset.saveNode };
    if (el.dataset.saveStep) return { url: '/admin/api/steps/' + el.dataset.saveStep, field: el.dataset.field };
    if (el.dataset.saveSetting) return { url: '/admin/api/settings', field: el.dataset.saveSetting };
    return null;
  }

  ed.addEventListener('focusin', function (e) {
    if (saveTarget(e.target)) e.target.dataset.prev = e.target.value;
  });

  ed.addEventListener('change', function (e) {
    var el = e.target, t = saveTarget(el);
    if (!t) return;
    var fields = {};
    fields[t.field] = el.value;
    post(t.url, fields).then(function (res) {
      el.dataset.prev = el.value;
      if (t.field === 'app_title') { // ヘッダーとタブのタイトルも更新
        var old = document.querySelector('[data-app-title]').textContent;
        document.querySelectorAll('[data-app-title]').forEach(function (n) { n.textContent = res.app_title; });
        if (document.title.slice(-old.length) === old) document.title = document.title.slice(0, -old.length) + res.app_title;
      }
      if (t.field === 'label') { // ツリーとパンくずの表示も更新
        document.querySelectorAll('[data-label-of="' + t.node + '"]').forEach(function (n) {
          n.textContent = el.value.trim();
        });
      }
      if (el.hasAttribute('data-reload')) reload();
    }, function (err) {
      if (el.dataset.prev !== undefined) el.value = el.dataset.prev;
      fail(err);
    });
  });

  // 1 行入力は Enter で確定
  ed.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && e.target.tagName === 'INPUT' && saveTarget(e.target)) e.target.blur();
  });

  // ---------- 選択肢の追加 ----------
  var addForm = document.getElementById('add-choice');
  if (addForm) {
    addForm.addEventListener('submit', function (e) {
      e.preventDefault();
      var label = addForm.elements.label.value.trim();
      if (!label) return;
      var kind = (e.submitter && e.submitter.value) || 'branch';
      post('/admin/api/nodes', { parent_id: nodeId, label: label, kind: kind })
        .then(function () { reload('add-choice'); }, fail);
    });
  }

  // ---------- 削除 ----------
  ed.addEventListener('click', function (e) {
    var btn = e.target.closest('[data-delete-node], [data-delete-step], [data-remove-media], [data-remove-dir]');
    if (!btn) return;

    if (btn.dataset.deleteNode) {
      if (!confirm('「' + btn.dataset.name + '」を削除します。\nその先の選択肢・ステップもすべて削除され、元に戻せません。よろしいですか？\n（動画フォルダの中のファイルは削除されません）')) return;
      post('/admin/api/nodes/' + btn.dataset.deleteNode + '/delete').then(function (res) {
        if (btn.hasAttribute('data-current')) location.href = res.redirect;
        else reload();
      }, fail);
    } else if (btn.dataset.deleteStep) {
      if (!confirm('ステップ「' + btn.dataset.name + '」を削除します。よろしいですか？\n（動画フォルダの中のファイルは削除されません）')) return;
      post('/admin/api/steps/' + btn.dataset.deleteStep + '/delete').then(function () { reload(); }, fail);
    } else if (btn.dataset.removeMedia) {
      if (!confirm('このステップの' + btn.dataset.what + 'を外します。よろしいですか？\n（動画フォルダの中のファイルは削除されません）')) return;
      post('/admin/api/steps/' + btn.dataset.removeMedia, { remove_media: '1' }).then(function () { reload(); }, fail);
    } else if (btn.hasAttribute('data-remove-dir')) {
      if (!confirm(btn.dataset.removeDir + ' を動画フォルダから外します。よろしいですか？\n（フォルダ自体は削除されません。このフォルダの動画・画像を使っているステップは、それらが表示されなくなります）')) return;
      post('/admin/api/video-dirs', { action: 'remove', path: btn.dataset.removeDir })
        .then(function () { reload('video-dirs'); }, fail);
    }
  });

  // ---------- ドラッグで並べ替え ----------
  function sortable(container, itemSelector, horizontal, onDone) {
    if (!container) return;
    var dragging = null, moved = false;
    container.addEventListener('mousedown', function (e) {
      var handle = e.target.closest('.handle');
      if (handle) handle.closest(itemSelector).draggable = true;
    });
    container.addEventListener('mouseup', function (e) {
      var item = e.target.closest(itemSelector);
      if (item && !dragging) item.draggable = false;
    });
    container.addEventListener('dragstart', function (e) {
      var item = e.target.closest && e.target.closest(itemSelector);
      if (!item || !item.draggable) return;
      dragging = item; moved = false;
      e.dataTransfer.effectAllowed = 'move';
      e.dataTransfer.setData('text/plain', '');
      setTimeout(function () { item.classList.add('dragging'); }, 0);
    });
    container.addEventListener('dragover', function (e) {
      if (!dragging) return;
      e.preventDefault();
      var over = e.target.closest(itemSelector);
      if (!over || over === dragging) return;
      var r = over.getBoundingClientRect();
      var before = horizontal ? e.clientX < r.left + r.width / 2 : e.clientY < r.top + r.height / 2;
      var ref = before ? over : over.nextSibling;
      if (ref !== dragging && ref !== dragging.nextSibling) {
        container.insertBefore(dragging, ref);
        moved = true;
      }
    });
    container.addEventListener('dragend', function () {
      if (!dragging) return;
      dragging.classList.remove('dragging');
      dragging.draggable = false;
      dragging = null;
      if (moved) onDone(Array.prototype.map.call(container.querySelectorAll(itemSelector), function (el) {
        return el.dataset.id;
      }));
    });
  }

  sortable(document.getElementById('choice-grid'), '.choice-card[data-id]', true, function (ids) {
    post('/admin/api/nodes/order', { parent_id: nodeId, ids: ids.join(',') })
      .then(function () { reload(); }, function (err) { fail(err); reload(); });
  });

  var stepList = document.getElementById('step-list');
  sortable(stepList, '.step-card', false, function (ids) {
    stepList.querySelectorAll('.step-card .num').forEach(function (n, i) { n.textContent = i + 1; });
    post('/admin/api/steps/order', { node_id: nodeId, ids: ids.join(',') })
      .catch(function (err) { fail(err); reload(); });
  });

  // ---------- 動画フォルダの登録（トップ画面） ----------
  var dirsBox = document.getElementById('video-dirs');
  var addDir = document.getElementById('add-dir');
  if (addDir) {
    addDir.addEventListener('submit', function (e) {
      e.preventDefault();
      var path = addDir.elements.path.value.trim();
      if (!path) return;
      post('/admin/api/video-dirs', { action: 'add', path: path }).then(function () { reload('video-dirs'); }, fail);
    });
  }

  // ---------- 動画フォルダを辿って動画・画像を選ぶダイアログ ----------
  function el(tag, attrs, children) {
    var node = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === 'onclick') node.addEventListener('click', attrs[k]);
      else node.setAttribute(k, attrs[k]);
    });
    [].concat(children || []).forEach(function (c) {
      if (c !== null && c !== undefined) node.appendChild(typeof c === 'string' ? document.createTextNode(c) : c);
    });
    return node;
  }

  function fmtSize(bytes) {
    if (bytes >= 1073741824) return (bytes / 1073741824).toFixed(1) + ' GB';
    if (bytes >= 1048576) return (bytes / 1048576).toFixed(1) + ' MB';
    return Math.max(1, Math.round(bytes / 1024)) + ' KB';
  }

  function setupPicker(picker) {
    var listEl = document.getElementById('picker-list');
    var crumbsEl = document.getElementById('picker-crumbs');
    var addBtn = document.getElementById('picker-add');
    var titleEl = document.getElementById('picker-title');
    var stepId = null;   // 動画・画像を割り当てるステップ。null なら「複数選んでステップを追加」
    var chosen = {};     // 複数選択: 選んだファイルのパス → true（フォルダを移っても覚えておく）
    var busy = false;

    // 前回開いていたフォルダ（次に開くときはそこから始める）
    function remember(path) { try { sessionStorage.setItem('admin.pickerPath', path); } catch (e) { /* ignore */ } }
    function remembered() { try { return sessionStorage.getItem('admin.pickerPath') || ''; } catch (e) { return ''; } }

    function openPicker(forStep) {
      stepId = forStep || null;
      chosen = {};
      busy = false;
      titleEl.textContent = stepId ? '動画・画像を選ぶ' : '追加する動画・画像を選ぶ（複数選べます）';
      addBtn.hidden = !!stepId;
      updateAddButton();
      picker.hidden = false;
      document.body.classList.add('modal-open');
      browse(remembered(), true);
    }

    function closePicker() {
      picker.hidden = true;
      document.body.classList.remove('modal-open');
    }

    function showNote(cls, content) {
      listEl.textContent = '';
      listEl.appendChild(el('div', { 'class': cls }, content));
    }

    function updateAddButton() {
      var n = Object.keys(chosen).length;
      addBtn.textContent = n ? '選んだ ' + n + ' 件をステップとして追加' : '動画・画像を選んでください';
      addBtn.disabled = !n || busy;
    }

    function renderCrumbs(crumbs) {
      crumbsEl.textContent = '';
      crumbsEl.appendChild(el('button', { type: 'button', onclick: function () { browse(''); } }, '動画フォルダ'));
      crumbs.forEach(function (c) {
        crumbsEl.appendChild(el('span', { 'class': 'sep' }, '/'));
        crumbsEl.appendChild(el('button', { type: 'button', onclick: function () { browse(c.path); } }, c.name));
      });
    }

    // first = ダイアログを開いた直後。前回のフォルダが開けなければ一覧へ、フォルダが 1 つだけならその中へ進む
    function browse(path, first) {
      showNote('fs-note', '読み込み中…');
      post('/admin/api/video-dirs/browse', { path: path }, true).then(function (r) {
        if (first && !path && r.dirs.length === 1 && !(r.problems || []).length) { browse(r.dirs[0].path); return; }
        remember(r.path);
        render(r);
      }, function (err) {
        if (first && path) { browse('', true); return; }
        renderCrumbs([]);
        showNote('fs-note error', err.message);
      });
    }

    function row(tag, cls, onclick, children) {
      var attrs = { 'class': cls };
      if (tag === 'button') attrs.type = 'button';
      if (onclick) attrs.onclick = onclick;
      return el(tag, attrs, children);
    }
    function iconCell(text) { return el('span', { 'class': 'fs-icon' }, text); }
    function nameCell(text) { return el('span', { 'class': 'fs-name' }, text); }
    function metaCell(text) { return el('span', { 'class': 'fs-meta' }, text); }

    function render(r) {
      renderCrumbs(r.crumbs);
      var rows = [];
      (r.problems || []).forEach(function (d) {   // 一覧に出せないフォルダ（マウントされていない等）
        rows.push(row('div', 'fs-row problem', null, [iconCell('⚠'), nameCell(d.path), metaCell(d.status)]));
      });
      if (r.path) rows.push(row('button', 'fs-row', function () { browse(r.parent); }, [iconCell('↩'), nameCell('上のフォルダへ')]));
      r.dirs.forEach(function (d) {
        rows.push(row('button', 'fs-row', function () { browse(d.path); }, [iconCell('📁'), nameCell(d.name)]));
      });
      rows = rows.concat(stepId ? fileRowsSingle(r.files) : fileRowsMulti(r.files));

      if (r.truncated) rows.push(el('div', { 'class': 'fs-note' }, 'ファイルが多いため、一部だけ表示しています。フォルダを分けてください。'));
      if (!r.path && !r.dirs.length) {
        rows.push(el('div', { 'class': 'fs-note' }, [
          '開ける動画フォルダがありません。',
          el('a', { href: '/admin#video-dirs' }, 'トップ画面の「動画フォルダ」'),
          'で、動画や画像を置いたフォルダを登録してください。'
        ]));
      } else if (r.path && !r.dirs.length && !r.files.length) {
        rows.push(el('div', { 'class': 'fs-note' }, 'このフォルダには、選べる動画・画像がありません。'));
      }
      listEl.textContent = '';
      rows.forEach(function (node) { listEl.appendChild(node); });
      listEl.scrollTop = 0;
    }

    function fileMeta(f) { return metaCell(fmtSize(f.size) + ' ・ ' + f.mtime); }

    // 1 つだけ選ぶ: クリックでそのステップに割り当てる
    function fileRowsSingle(files) {
      return files.map(function (f) {
        var icon = f.kind === 'image' ? '🖼' : '🎬';
        return row('button', 'fs-row file', function () { assign(f); }, [iconCell(icon), nameCell(f.name), fileMeta(f)]);
      });
    }

    // 複数選ぶ: チェックを付ける（2 つ以上あるフォルダには「すべて選ぶ」を出す）
    function fileRowsMulti(files) {
      var rows = [], boxes = [], all = null;
      function allChosen() { return files.every(function (f) { return chosen[f.path]; }); }
      function set(f, on) { if (on) chosen[f.path] = true; else delete chosen[f.path]; }

      if (files.length > 1) {
        all = el('input', { type: 'checkbox' });
        all.checked = allChosen();
        all.addEventListener('change', function () {
          files.forEach(function (f, i) { set(f, all.checked); boxes[i].checked = all.checked; });
          updateAddButton();
        });
        rows.push(row('label', 'fs-row all', null, [all, nameCell('このフォルダの動画・画像をすべて選ぶ（' + files.length + ' 件）')]));
      }
      files.forEach(function (f) {
        var box = el('input', { type: 'checkbox' });
        box.checked = !!chosen[f.path];
        box.addEventListener('change', function () {
          set(f, box.checked);
          if (all) all.checked = allChosen();
          updateAddButton();
        });
        boxes.push(box);
        rows.push(row('label', 'fs-row file', null, [box, nameCell(f.name), fileMeta(f)]));
      });
      return rows;
    }

    function assign(file) {
      if (busy) return;
      busy = true;
      post('/admin/api/steps/' + stepId, { media_path: file.path })
        .then(function () { reload(); }, function (err) { busy = false; fail(err); });
    }

    addBtn.addEventListener('click', function () {
      var paths = Object.keys(chosen);
      if (!paths.length || busy) return;
      busy = true;
      updateAddButton();
      post('/admin/api/nodes/' + nodeId + '/steps', { media_path: paths })
        .then(function () { reload('last-step'); }, function (err) { busy = false; updateAddButton(); fail(err); });
    });

    ed.addEventListener('click', function (e) {
      var btn = e.target.closest('[data-pick-step]');
      if (btn) openPicker(btn.dataset.pickStep);
    });
    document.getElementById('pick-many').addEventListener('click', function () { openPicker(null); });
    document.getElementById('picker-close').addEventListener('click', closePicker);
    picker.addEventListener('click', function (e) { if (e.target === picker) closePicker(); });   // 背景をクリックで閉じる
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !picker.hidden) closePicker(); });
  }

  var picker = document.getElementById('picker');
  if (picker) setupPicker(picker);

  var emptyBtn = document.getElementById('add-empty-step');
  if (emptyBtn) {
    emptyBtn.addEventListener('click', function () {
      post('/admin/api/nodes/' + nodeId + '/steps', {}).then(function () { reload('last-step'); }, fail);
    });
  }

  // ---------- 再読み込み後の復元 ----------
  try {
    var y = sessionStorage.getItem('admin.scroll');
    var focus = sessionStorage.getItem('admin.focus');
    sessionStorage.removeItem('admin.scroll');
    sessionStorage.removeItem('admin.focus');
    if (y !== null) window.scrollTo(0, parseInt(y, 10));
    if (focus === 'add-choice' && addForm) addForm.elements.label.focus();
    if (dirsBox && (focus === 'video-dirs' || location.hash === '#video-dirs')) {
      dirsBox.open = true;
      if (y === null) dirsBox.scrollIntoView({ block: 'start' });
    }
    if (focus === 'last-step') {
      var last = document.querySelector('.step-card:last-child .step-title-input');
      if (last) { last.scrollIntoView({ block: 'center' }); last.focus(); last.select(); }
    }
  } catch (e) { /* ignore */ }

  var current = document.querySelector('#flow-tree .current');
  if (current && current.scrollIntoView) current.scrollIntoView({ block: 'nearest' });
})();
"""


# =============================================================================
# app.py が使う一覧
# =============================================================================
TEMPLATES = {
    "base.html": BASE_HTML,
    "nav.html": NAV_HTML,
    "manual.html": MANUAL_HTML,
    "error.html": ERROR_HTML,
    "admin/_layout.html": ADMIN__LAYOUT_HTML,
    "admin/login.html": ADMIN_LOGIN_HTML,
    "admin/editor.html": ADMIN_EDITOR_HTML,
}

FILES = {
    "base.css": BASE_CSS,
    "public.css": PUBLIC_CSS,
    "admin.css": ADMIN_CSS,
    "manual.js": MANUAL_JS,
    "admin.js": ADMIN_JS,
}

/*
 * 管理画面エディタ
 *  - 入力欄は変更するとその場で自動保存
 *  - 選択肢・ステップは ⠿ をドラッグして並べ替え
 *  - 動画は、登録した動画フォルダ（共有ファイルサーバーのマウント先など）を辿って選ぶ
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
    var btn = e.target.closest('[data-delete-node], [data-delete-step], [data-remove-video], [data-remove-dir]');
    if (!btn) return;

    if (btn.dataset.deleteNode) {
      if (!confirm('「' + btn.dataset.name + '」を削除します。\nその先の選択肢・ステップもすべて削除され、元に戻せません。よろしいですか？\n（動画フォルダの動画ファイルは削除されません）')) return;
      post('/admin/api/nodes/' + btn.dataset.deleteNode + '/delete').then(function (res) {
        if (btn.hasAttribute('data-current')) location.href = res.redirect;
        else reload();
      }, fail);
    } else if (btn.dataset.deleteStep) {
      if (!confirm('ステップ「' + btn.dataset.name + '」を削除します。よろしいですか？\n（動画フォルダの動画ファイルは削除されません）')) return;
      post('/admin/api/steps/' + btn.dataset.deleteStep + '/delete').then(function () { reload(); }, fail);
    } else if (btn.dataset.removeVideo) {
      if (!confirm('このステップの動画を外します。よろしいですか？\n（動画フォルダの動画ファイルは削除されません）')) return;
      post('/admin/api/steps/' + btn.dataset.removeVideo, { remove_video: '1' }).then(function () { reload(); }, fail);
    } else if (btn.hasAttribute('data-remove-dir')) {
      if (!confirm(btn.dataset.removeDir + ' を動画フォルダから外します。よろしいですか？\n（フォルダ自体は削除されません。このフォルダの動画を使っているステップは、動画が表示されなくなります）')) return;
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

  // ---------- 動画フォルダを辿って動画を選ぶダイアログ ----------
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

  var picker = document.getElementById('picker');
  if (picker) {
    var pickList = document.getElementById('picker-list');
    var pickCrumbs = document.getElementById('picker-crumbs');
    var pickAdd = document.getElementById('picker-add');
    var pickTitle = document.getElementById('picker-title');
    var pickStep = null;   // 動画を割り当てるステップ。null なら「複数選んでステップを追加」
    var chosen = {};       // 複数選択: 選んだ動画のパス → true（フォルダを移っても覚えておく）
    var busy = false;

    var remember = function (path) { try { sessionStorage.setItem('admin.pickerPath', path); } catch (e) { /* ignore */ } };
    var remembered = function () { try { return sessionStorage.getItem('admin.pickerPath') || ''; } catch (e) { return ''; } };

    var openPicker = function (stepId) {
      pickStep = stepId || null;
      chosen = {};
      busy = false;
      pickTitle.textContent = pickStep ? '動画を選ぶ' : '追加する動画を選ぶ（複数選べます）';
      pickAdd.hidden = !!pickStep;
      updateAdd();
      picker.hidden = false;
      document.body.classList.add('modal-open');
      browse(remembered(), true);   // 前回開いていたフォルダから始める
    };

    var closePicker = function () {
      picker.hidden = true;
      document.body.classList.remove('modal-open');
    };

    var note = function (cls, content) {
      pickList.textContent = '';
      pickList.appendChild(el('div', { 'class': cls }, content));
    };

    var updateAdd = function () {
      var n = Object.keys(chosen).length;
      pickAdd.textContent = n ? '選んだ ' + n + ' 本をステップとして追加' : '動画を選んでください';
      pickAdd.disabled = !n || busy;
    };

    var renderCrumbs = function (crumbs) {
      pickCrumbs.textContent = '';
      pickCrumbs.appendChild(el('button', { type: 'button', onclick: function () { browse(''); } }, '動画フォルダ'));
      crumbs.forEach(function (c) {
        pickCrumbs.appendChild(el('span', { 'class': 'sep' }, '/'));
        pickCrumbs.appendChild(el('button', { type: 'button', onclick: function () { browse(c.path); } }, c.name));
      });
    };

    // first = ダイアログを開いた直後。前回のフォルダが開けなければ一覧へ、フォルダが 1 つだけならその中へ進む
    var browse = function (path, first) {
      note('fs-note', '読み込み中…');
      post('/admin/api/videos/browse', { path: path }, true).then(function (r) {
        if (first && !path && r.dirs.length === 1 && !(r.problems || []).length) { browse(r.dirs[0].path); return; }
        remember(r.path);
        render(r);
      }, function (err) {
        if (first && path) { browse('', true); return; }
        renderCrumbs([]);
        note('fs-note error', err.message);
      });
    };

    var pickOne = function (file) {
      if (busy) return;
      busy = true;
      post('/admin/api/steps/' + pickStep, { video_path: file.path })
        .then(function () { reload(); }, function (err) { busy = false; fail(err); });
    };

    var render = function (r) {
      renderCrumbs(r.crumbs);
      var rows = [];
      (r.problems || []).forEach(function (d) {
        rows.push(el('div', { 'class': 'fs-row problem' }, [
          el('span', { 'class': 'fs-icon' }, '⚠'),
          el('span', { 'class': 'fs-name' }, d.path),
          el('span', { 'class': 'fs-meta' }, d.status)
        ]));
      });
      if (r.path) {
        rows.push(el('button', { type: 'button', 'class': 'fs-row', onclick: function () { browse(r.parent); } }, [
          el('span', { 'class': 'fs-icon' }, '↩'), el('span', { 'class': 'fs-name' }, '上のフォルダへ')
        ]));
      }
      r.dirs.forEach(function (d) {
        rows.push(el('button', { type: 'button', 'class': 'fs-row', onclick: function () { browse(d.path); } }, [
          el('span', { 'class': 'fs-icon' }, '📁'), el('span', { 'class': 'fs-name' }, d.name)
        ]));
      });

      var boxes = [], all = null;
      if (!pickStep && r.files.length > 1) {   // このフォルダの動画をまとめて選ぶ
        all = el('input', { type: 'checkbox' });
        all.checked = r.files.every(function (f) { return chosen[f.path]; });
        all.addEventListener('change', function () {
          r.files.forEach(function (f, i) {
            if (all.checked) chosen[f.path] = true; else delete chosen[f.path];
            boxes[i].checked = all.checked;
          });
          updateAdd();
        });
        rows.push(el('label', { 'class': 'fs-row all' }, [
          all, el('span', { 'class': 'fs-name' }, 'このフォルダの動画をすべて選ぶ（' + r.files.length + ' 本）')
        ]));
      }
      r.files.forEach(function (f) {
        var meta = el('span', { 'class': 'fs-meta' }, fmtSize(f.size) + ' ・ ' + f.mtime);
        var name = el('span', { 'class': 'fs-name' }, f.name);
        if (pickStep) {
          rows.push(el('button', { type: 'button', 'class': 'fs-row file', onclick: function () { pickOne(f); } },
            [el('span', { 'class': 'fs-icon' }, '🎬'), name, meta]));
          return;
        }
        var box = el('input', { type: 'checkbox' });
        box.checked = !!chosen[f.path];
        box.addEventListener('change', function () {
          if (box.checked) chosen[f.path] = true; else delete chosen[f.path];
          if (all) all.checked = r.files.every(function (x) { return chosen[x.path]; });
          updateAdd();
        });
        boxes.push(box);
        rows.push(el('label', { 'class': 'fs-row file' }, [box, name, meta]));
      });

      if (r.truncated) rows.push(el('div', { 'class': 'fs-note' }, '動画が多いため、一部だけ表示しています。フォルダを分けてください。'));
      if (!r.path && !r.dirs.length) {
        rows.push(el('div', { 'class': 'fs-note' }, [
          '開ける動画フォルダがありません。',
          el('a', { href: '/admin#video-dirs' }, 'トップ画面の「動画フォルダ」'),
          'で、動画を置いたフォルダを登録してください。'
        ]));
      } else if (r.path && !r.dirs.length && !r.files.length) {
        rows.push(el('div', { 'class': 'fs-note' }, 'このフォルダには動画がありません。'));
      }
      pickList.textContent = '';
      rows.forEach(function (row) { pickList.appendChild(row); });
      pickList.scrollTop = 0;
    };

    pickAdd.addEventListener('click', function () {
      var paths = Object.keys(chosen);
      if (!paths.length || busy) return;
      busy = true;
      updateAdd();
      post('/admin/api/nodes/' + nodeId + '/steps', { video_path: paths })
        .then(function () { reload('last-step'); }, function (err) { busy = false; updateAdd(); fail(err); });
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

/* 動画手順書のステップ切り替え（動画 / ステップ見出し / 説明 / 前後ボタン） */
(function () {
  var dataEl = document.getElementById('steps-data');
  if (!dataEl) return;
  var steps = JSON.parse(dataEl.textContent);
  if (!steps.length) return;

  var $ = function (id) { return document.getElementById(id); };
  var done = $('done');
  var stepOnly = Array.prototype.slice.call(document.querySelectorAll('[data-step-only]')); // 完了画面では隠す部分
  var player = $('player'), noVideo = $('no-video'), noVideoText = $('no-video-text');
  var NOT_SET = 'この手順の動画はまだ登録されていません';
  var NOT_FOUND = '動画を表示できません（動画ファイルが見つからないか、再生できない形式です）';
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

  function hideVideo(message) {
    player.pause();
    player.removeAttribute('src');
    player.load();
    player.hidden = true;
    noVideoText.textContent = message;
    noVideo.hidden = false;
  }

  // 表示中に動画フォルダの動画が読めなくなったとき（共有フォルダの切断・ファイルの移動など）
  player.addEventListener('error', function () {
    if (player.getAttribute('src')) hideVideo(NOT_FOUND);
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
    if (s.video_url) {
      if (player.getAttribute('src') !== s.video_url) {
        player.src = s.video_url;
        player.load();
      }
      player.hidden = false;
      noVideo.hidden = true;
      if (autoplay) {
        var p = player.play();
        if (p && p.catch) p.catch(function () { /* 自動再生不可でも無視 */ });
      }
    } else {
      hideVideo(s.video_missing ? NOT_FOUND : NOT_SET);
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

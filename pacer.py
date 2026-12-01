# 파일: pacer.py
# 역할: 목표 발표 시간 및 대본 글자 수 기반 권장 말하기 속도 가이드 HTML 생성

"""스피치로그 가상 대본 리드 연습 (v3 + C9 업데이트)

v3 & C9 변경:
- 파란색 콜아웃 박스로 정보 표시 위치 변경 (#info)
- "사람들은 평균 ~초에 읽습니다" 안내 문구 적용
- ● 시작 + 녹음 버튼 추가 및 Streamlit 마이크 입력 연동
"""
import json
import re

_HANGUL = re.compile(r"[가-힣]")


def pacemaker_html(script: str, target: float, pause: float = 1.0, **_ignored) -> str:
    if not script or not _HANGUL.search(script):
        raise ValueError("대본에 한글이 없어 대본 리드 연습을 만들 수 없습니다.")
    try:
        target = float(target)
    except (TypeError, ValueError):
        raise ValueError("목표 시간이 숫자가 아닙니다.")
    if target <= 0:
        raise ValueError("목표 시간은 0초보다 커야 합니다.")
    try:
        pause = max(0.0, float(pause))
    except (TypeError, ValueError):
        pause = 1.0

    data = json.dumps(
        {"text": script, "target": target, "pause": pause}, ensure_ascii=False
    ).replace("</", "<\\/")
    return _TEMPLATE.replace("__DATA__", data)


_TEMPLATE = r"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<style>
:root{--ink:#31333f;--muted:#808495;--base:#c9c9d1;--hi:#7B3FF2;--line:#e6e6ea}
*{box-sizing:border-box}
body{margin:0;padding:8px 4px;color:var(--ink);font-family:"Source Sans Pro",-apple-system,"Apple SD Gothic Neo","Noto Sans KR",sans-serif;background:transparent}
.top{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:10px}
button{font:inherit;font-size:14px;padding:6px 14px;border-radius:8px;border:1px solid var(--line);background:#fff;color:var(--ink);cursor:pointer}
button.primary{background:linear-gradient(135deg,#D963FF 0%,#9141FB 55%,#5A2CFF 100%);border-color:transparent;color:#fff}

/* C9: 파란 콜아웃 모양 스타일로 교체 */
#info{margin-top:10px;padding:10px 14px;border-radius:8px;background:#E8F1FB;color:#1A4F8B;font-size:14px;line-height:1.5}

#stage{font-size:26px;line-height:1.8;font-weight:600;word-break:keep-all}
.line{min-height:1.8em}
.ch{--p:-35%;background:linear-gradient(90deg,var(--hi) calc(var(--p) - 35%),var(--base) calc(var(--p) + 35%));-webkit-background-clip:text;background-clip:text;color:transparent}
.bar{height:4px;background:var(--line);border-radius:2px;margin-top:10px;overflow:hidden}
.bar i{display:block;height:100%;width:0;background:var(--hi)}
#status{height:22px;font-size:14px;color:var(--hi);margin-top:6px;font-weight:600;transition:opacity .2s}
</style></head>
<body>
<div class="top">
  <button class="primary" id="playrec">● 시작 + 녹음</button>
  <button class="primary" id="stop">■ 정지</button>
  <button id="reset">↺ 처음부터</button>
</div>
<div id="stage"></div>
<div class="bar"><i id="prog"></i></div>
<div id="status"></div>
<!-- C9: status 바로 아래 파란 콜아웃 위치 배치 -->
<div id="info"></div>

<script>
const D = __DATA__;
const $ = s => document.querySelector(s);
const stage = $('#stage');

const HANGUL = /[가-힣]/, DIGIT = /[0-9]/, LATIN = /[A-Za-z]/;
const END_P = /[.!?。…]/, COMMA_P = /[,，、:;]/;
const CONNECT = /(는데|지만|니까|면서|도록|려고|어서|아서|해서|여서|으며|하고|이고|되고|으면|하면|되면|이면|라면|다면)$/;
const JOSA = /(에서|에게|께서|으로|부터|까지|에는|에도|처럼|보다|을|를|은|와|과)$/;

const PAUSE_SEC = {word:0.15, josa:0.22, connect:0.3, comma:0.45, sentence:0.7, line:0.9};
const LEN = {word:1.08, josa:1.15, connect:1.25, comma:1.3, sentence:1.45, line:1.45};
const LABEL = {word:'', josa:'짧은 숨', connect:'짧은 숨', comma:'쉼표 숨', sentence:'문장 끝 호흡', line:'줄바꿈 호흡'};
const RATE = 5.5;
const MAX_PAUSE = 0.25;
const OVERLAP = 0.35;
const COUNTDOWN = 3;

let chars = [], pauses = [], total = 0;
let raf = null, t0 = 0, offset = 0, playing = false, done = 0;
const setP = (el, v) => el.style.setProperty('--p', v + '%');

function weightOf(ch){
  if (HANGUL.test(ch)) return 1;
  if (DIGIT.test(ch)) return 1.3;
  if (LATIN.test(ch)) return 0.45;
  return 0;
}
const jitter = i => 1 + 0.04 * Math.sin(i * 12.9898 + 4.1414);

function build(){
  const units = [];
  const pushPause = (sec, kind) => {
    if (!units.length || sec <= 0) return;
    const last = units[units.length-1];
    if (last.type === 'pause') { if (sec > last.sec) { last.sec = sec; last.kind = kind; } }
    else units.push({type:'pause', sec, kind});
  };
  const lines = D.text.replace(/\r/g,'').split('\n');
  let ci = 0;
  lines.forEach((line, li) => {
    const lineEl = document.createElement('div');
    lineEl.className = 'line';
    const tokens = line.split(/(\s+)/).filter(Boolean);
    let lastWordIdx = -1;
    tokens.forEach((w, i) => { if (!/^\s+$/.test(w)) lastWordIdx = i; });

    tokens.forEach((w, ti) => {
      if (/^\s+$/.test(w)) { lineEl.appendChild(document.createTextNode(' ')); return; }
      const cs = [...w];
      let lastSp = -1;
      cs.forEach((ch, i) => { if (weightOf(ch) > 0) lastSp = i; });
      const tail = cs.slice(lastSp + 1).join('');
      const core = cs.slice(0, lastSp + 1).join('');
      let kind = END_P.test(tail) ? 'sentence'
               : COMMA_P.test(tail) ? 'comma'
               : CONNECT.test(core) ? 'connect'
               : JOSA.test(core) ? 'josa' : 'word';
      const isLineEnd = ti === lastWordIdx && li < lines.length - 1;
      const lenKey = (isLineEnd && !['sentence','comma'].includes(kind)) ? 'line' : kind;

      let first = true;
      cs.forEach((ch, i) => {
        const span = document.createElement('span');
        span.className = 'ch'; span.textContent = ch;
        lineEl.appendChild(span);
        let w1 = weightOf(ch);
        if (w1 > 0) {
          if (HANGUL.test(ch) && (ch.charCodeAt(0) - 0xAC00) % 28 !== 0) w1 *= 1.08;
          if (i === lastSp && D.pause > 0) w1 *= LEN[lenKey];
          w1 *= jitter(ci++);
        }
        units.push({type:'ch', el:span, w:w1, hangul:HANGUL.test(ch), wordStart:first && w1 > 0});
        if (w1 > 0) first = false;
      });
      pushPause(PAUSE_SEC[kind] * D.pause, kind);
    });
    if (!tokens.length) lineEl.innerHTML = '&nbsp;';
    stage.appendChild(lineEl);
    if (li < lines.length - 1) pushPause(PAUSE_SEC.line * D.pause, 'line');
  });
  while (units.length && units[units.length-1].type === 'pause') units.pop();

  const speakNat = units.filter(u => u.type === 'ch').reduce((s, u) => s + u.w, 0) / RATE;
  let pauseNat = units.filter(u => u.type === 'pause').reduce((s, u) => s + u.sec, 0);
  let pScale = 1;
  if (pauseNat / (speakNat + pauseNat) > MAX_PAUSE) {
    pScale = (MAX_PAUSE * speakNat) / ((1 - MAX_PAUSE) * pauseNat);
  }
  const k = D.target / (speakNat + pauseNat * pScale);

  let t = 0, speak = 0, n = 0;
  units.forEach(u => {
    u.dur = u.type === 'ch' ? (u.w / RATE) * k : u.sec * pScale * k;
    u.start = t; t += u.dur;
    if (u.type === 'ch') { if (u.hangul) n++; speak += u.dur; chars.push(u); }
    else pauses.push(u);
  });
  total = t;

  chars.forEach(u => {
    const a = u.dur * OVERLAP;
    u.from = u.wordStart || u.dur === 0 ? u.start : u.start - a;
    u.to = Math.min(total, u.start + u.dur + a);
    if (u.to <= u.from) u.to = u.from + 1e-6;
  });

  // C9: #info 문구 교체 (사람들은 평균 ~초에 읽습니다)
  $('#info').textContent =
    `💡 ${n}음절 · 목표 ${D.target}초 · 사람들은 평균 ${Math.round(n/7)}~${Math.round(n/5)}초에 읽습니다`;
}

function render(t){
  while (done < chars.length && t >= chars[done].to) { setP(chars[done].el, 135); done++; }
  for (let j = done; j < chars.length && chars[j].from <= t; j++) {
    const u = chars[j];
    setP(u.el, -35 + 170 * Math.min(1, (t - u.from) / (u.to - u.from)));
  }
  $('#prog').style.width = Math.max(0, Math.min(100, t / total * 100)) + '%';
  const p = pauses.find(u => t >= u.start && t < u.start + u.dur);
  $('#status').textContent = p && LABEL[p.kind] ? `● ${LABEL[p.kind]}` : '';
}

function frame(now){
  const t = offset + (now - t0) / 1000;
  if (t < 0) { $('#status').textContent = `${Math.ceil(-t)}...`; raf = requestAnimationFrame(frame); return; }
  if (recStarted && !micOn) { micOn = clickMic(); }
  render(t);
  if (t >= total) { finish(); return; }
  raf = requestAnimationFrame(frame);
}

function play(){
  if (!chars.length) return;
  if (done >= chars.length) reset();
  if (offset === 0 && done === 0) offset = -COUNTDOWN;
  t0 = performance.now(); playing = true;
  showRunning(true);
  raf = requestAnimationFrame(frame);
}

// ===== 녹음칸 연동 =====
let recStarted = false, micOn = false;

function micButtons(){
  try {
    const box = window.parent.document.querySelector('[data-testid="stAudioInput"]');
    return box ? [...box.querySelectorAll('button')] : [];
  } catch (e) { return []; }
}
function labelOf(b){
  return ((b.getAttribute('aria-label') || '') + ' ' + (b.getAttribute('title') || '') + ' ' + (b.textContent || '')).toLowerCase();
}
const BAD = /download|다운|reset|clear|delete|remove|초기화|삭제|지우/;
const REC = /record|stop|녹음|정지|중지/;

// 녹음 시작/정지 버튼만 찾기 (다운로드·초기화 버튼은 제외)
function findRecBtn(){
  const bs = micButtons();
  console.log('[mic] buttons:', bs.map(labelOf));
  return bs.find(b => REC.test(labelOf(b)) && !BAD.test(labelOf(b))) || null;
}
// 이전 녹음을 지우는 버튼
function findResetBtn(){
  return micButtons().find(b => /reset|clear|delete|remove|초기화|삭제|지우/.test(labelOf(b))) || null;
}
function clickMic(){
  const b = findRecBtn();
  if (b) { b.click(); return true; }
  return false;
}
// 녹음이 실제로 켜진 경우에만 정지 버튼을 누른다
function stopRec(){
  if (recStarted && micOn) clickMic();
  recStarted = false; micOn = false;
}

$('#playrec').onclick = () => {
  if (playing) return;
  reset();
  const start = () => {
    if (!findRecBtn()) {
      $('#status').textContent = '녹음칸이 안 보여요. 아래 3번에서 "직접 녹음하기"를 고른 뒤 다시 눌러 주세요.';
      return;
    }
    recStarted = true; micOn = false;
    play();
  };
  const rst = findResetBtn();
  if (rst) { rst.click(); setTimeout(start, 400); } else { start(); }
};

function reset(){
  cancelAnimationFrame(raf); playing = false; offset = 0; done = 0;
  chars.forEach(u => setP(u.el, -35));
  $('#prog').style.width = '0%'; $('#status').textContent = '';
  showRunning(false);
}
function finish(){
  cancelAnimationFrame(raf); playing = false;
  chars.forEach(u => setP(u.el, 135)); done = chars.length;
  $('#status').textContent = '끝! 다 읽으셨으면 ■ 정지를 눌러주세요';
}

function showRunning(on){
  $('#playrec').style.display = on ? 'none' : '';
  $('#stop').style.display = on ? '' : 'none';
}
$('#stop').onclick = () => {
  if (!playing && !recStarted) { showRunning(false); return; }
  cancelAnimationFrame(raf); playing = false;
  stopRec();
  showRunning(false);
  $('#status').textContent = '정지';
};
$('#reset').onclick = () => { stopRec(); reset(); };
showRunning(false);
build();
</script>
</body></html>
"""
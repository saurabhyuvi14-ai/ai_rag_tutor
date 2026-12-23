const $ = id => document.getElementById(id);
const SAVED = 'aiTutorFile';
let chapter = null; // {topicId, name}
let pending = null; // AbortController of the question being answered

// textContent never parses HTML, so untrusted model output cannot inject scripts (XSS).
function el(tag, className = '', text = '') {
  const e = document.createElement(tag);
  e.className = className;
  e.textContent = text;
  return e;
}

async function api(url, options) {
  let r;
  try {
    r = await fetch(url, options);
  } catch (e) {
    if (e.name === 'AbortError') throw e;
    throw new Error('Cannot reach the server. Check that it is running.');
  }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) {
    const e = new Error(Array.isArray(j.detail) ? j.detail[0].msg : j.detail || `Server error ${r.status}`);
    e.status = r.status;
    throw e;
  }
  return j;
}

function setStatus(text, isError = false) {
  $('status').textContent = text;
  $('status').className = isError ? 'error' : '';
}

/* ---------- File: choose and remove ---------- */

function openChapter(next) {
  chapter = next;
  localStorage.setItem(SAVED, JSON.stringify(next));
  $('remove').hidden = $('chatForm').hidden = false;
  setStatus(`${next.name} is ready`);
  $('q').focus();
}

// Clears everything on screen and deletes the uploaded copy from the server.
function removeFile() {
  const old = chapter;
  pending?.abort();
  chapter = null;
  localStorage.removeItem(SAVED);
  $('log').replaceChildren();
  $('q').value = '';
  $('remove').hidden = $('chatForm').hidden = true;
  setStatus('No file chosen');
  if (old) api(`/topics/${old.topicId}`, { method: 'DELETE' }).catch(() => {});
}

async function chooseFile(file) {
  if (!file || $('choose').disabled) return;
  removeFile(); // a new file starts with a clean screen
  const body = new FormData();
  body.append('file', file);
  $('choose').disabled = true;
  setStatus(`Reading ${file.name}...`);
  try {
    const { topicId } = await api('/upload', { method: 'POST', body });
    openChapter({ topicId, name: file.name });
  } catch (e) {
    setStatus(e.message, true);
  }
  $('choose').disabled = false;
  $('file').value = ''; // lets the same file be chosen again
}

// After a page refresh, reopen the last file if the server still has it.
async function restore() {
  try {
    const saved = JSON.parse(localStorage.getItem(SAVED));
    if (!saved) return;
    await api(`/images/${saved.topicId}`);
    if (!chapter && !$('choose').disabled) openChapter(saved);
  } catch (e) {
    if (e.status) localStorage.removeItem(SAVED);
  }
}

/* ---------- Conversation ---------- */

function diagram(image) {
  const button = el('button', 'figure');
  const img = button.appendChild(el('img'));
  img.src = image.url;
  img.alt = image.title;
  button.onclick = () => {
    $('viewerImg').src = image.url;
    $('viewerImg').alt = image.title;
    $('viewerTitle').textContent = image.title;
    $('viewerText').textContent = image.description;
    $('viewer').showModal();
  };
  return button;
}

function sourceList(sources) {
  const box = el('details', 'sources');
  const pages = [...new Set(sources.flatMap(s => s.pages))].sort((a, b) => a - b);
  box.append(el('summary', '', `Chapter pages used: ${pages.join(', ')}`));
  const list = box.appendChild(el('ol'));
  for (const s of sources) {
    list.append(el('li', '', `Page ${s.pages.join(', ')}: ${s.section} (match ${s.score.toFixed(2)})`));
  }
  return box;
}

async function ask(question) {
  const request = pending = new AbortController();
  $('q').disabled = $('go').disabled = true;
  const heading = $('log').appendChild(el('div', 'user', question));
  const reply = $('log').appendChild(el('div', 'bot'));
  const text = reply.appendChild(el('div', 'answer waiting', 'Reading the chapter...'));
  heading.scrollIntoView({ block: 'start' });
  try {
    const j = await api('/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ topicId: chapter.topicId, question }),
      signal: request.signal,
    });
    text.textContent = j.answer;
    if (j.image) reply.append(diagram(j.image), el('p', 'caption', `${j.image.title}. Click to enlarge.`));
    if (j.sources.length) reply.append(sourceList(j.sources));
  } catch (e) {
    if (e.name !== 'AbortError') {
      text.textContent = e.message;
      reply.classList.add('error');
      $('q').value = question; // keep the question so it can be sent again
    }
  }
  if (pending !== request) return; // a newer question has taken over
  pending = null;
  text.classList.remove('waiting');
  $('q').disabled = $('go').disabled = false;
  if (chapter) $('q').focus({ preventScroll: true });
}

/* ---------- Events ---------- */

$('choose').onclick = () => $('file').click();
$('file').onchange = () => chooseFile($('file').files[0]);
$('remove').onclick = removeFile;
$('viewerClose').onclick = () => $('viewer').close();
$('viewer').onclick = e => { if (e.target === $('viewer')) $('viewer').close(); };
$('chatForm').onsubmit = e => {
  e.preventDefault();
  const question = $('q').value.trim();
  if (!question || pending || !chapter) return;
  $('q').value = '';
  ask(question);
};
// A PDF can also be dropped anywhere on the page.
document.ondragover = e => { e.preventDefault(); document.body.classList.add('over'); };
document.ondragleave = e => { if (!e.relatedTarget) document.body.classList.remove('over'); };
document.ondrop = e => {
  e.preventDefault();
  document.body.classList.remove('over');
  chooseFile(e.dataTransfer.files[0]);
};

restore();

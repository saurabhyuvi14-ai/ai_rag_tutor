const $ = id => document.getElementById(id);
const SAVED = 'aiTutorChapter';
let chapter = null; // {topicId, name, pages, chunks, sections}
let busy = false;

// textContent never parses HTML, so untrusted model output cannot inject scripts (XSS).
function el(tag, className = '', text = '') {
  const e = document.createElement(tag);
  e.className = className;
  e.textContent = text;
  return e;
}

async function api(url, options) {
  let r;
  try { r = await fetch(url, options); }
  catch { throw new Error('Cannot reach the server. Check that it is running.'); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) {
    const e = new Error(Array.isArray(j.detail) ? j.detail[0].msg : j.detail || `Server error ${r.status}`);
    e.status = r.status;
    throw e;
  }
  return j;
}

function setBusy(on) {
  busy = on;
  $('q').disabled = $('go').disabled = on || !chapter;
  $('file').disabled = on;
  $('viewerAsk').disabled = on;
  document.querySelectorAll('#topics button').forEach(b => { b.disabled = on; });
}

function setStatus(text, isError = false) {
  $('status').textContent = text;
  $('status').className = isError ? 'error' : '';
}

/* ---------- Chapter: upload, topics, diagrams ---------- */

// "11.3.1 ECHO" -> {name: "Echo", nested: true}
function readSection(raw) {
  const name = raw.replace(/^[\d.]+\s+/, '');
  return {
    name: name === name.toUpperCase() ? name[0] + name.slice(1).toLowerCase() : name,
    nested: /^\d+\.\d+\.\d/.test(raw),
  };
}

function showChapter(images) {
  $('fileName').textContent = chapter.name;
  $('drop').classList.add('ready');
  setStatus(`${chapter.pages} pages, ${chapter.chunks} chunks. Click to change.`);

  const sections = chapter.sections.filter(s => s !== 'Introduction');
  $('topics').replaceChildren(...sections.map(raw => {
    const { name, nested } = readSection(raw);
    const b = el('button', nested ? 'sub' : '', name);
    b.onclick = () => { b.classList.add('asked'); ask(`Explain ${name.toLowerCase()}`); };
    const li = el('li');
    li.append(b);
    return li;
  }));
  $('outline').hidden = !sections.length;

  $('thumbs').replaceChildren(...images.map(image => {
    const b = el('button');
    b.title = image.title;
    b.append(picture(image));
    b.onclick = () => openViewer(image);
    return b;
  }));
  $('gallery').hidden = !images.length;

  $('welcomeTitle').textContent = 'What do you want to understand?';
  $('welcomeText').textContent = 'Pick a topic, open a diagram, or type your own question.';
  $('q').placeholder = 'Ask about the chapter';
}

async function upload(file) {
  if (!file || busy) return;
  const body = new FormData();
  body.append('file', file);
  setBusy(true);
  $('drop').classList.add('busy');
  setStatus(`Reading ${file.name}...`);
  try {
    const result = await api('/upload', { method: 'POST', body });
    const images = await api(`/images/${result.topicId}`);
    chapter = { ...result, name: file.name };
    localStorage.setItem(SAVED, JSON.stringify(chapter));
    $('log').replaceChildren($('welcome'));
    $('welcome').hidden = false;
    showChapter(images);
  } catch (e) {
    setStatus(e.message, true);
  }
  $('drop').classList.remove('busy');
  $('file').value = ''; // lets the same file be chosen again
  setBusy(false);
}

// After a page refresh, continue with the last chapter if the server still has it.
async function restore() {
  try {
    const saved = JSON.parse(localStorage.getItem(SAVED));
    if (!saved) return;
    const images = await api(`/images/${saved.topicId}`);
    chapter = saved;
    showChapter(images);
    setBusy(false);
  } catch (e) {
    if (e.status) localStorage.removeItem(SAVED);
  }
}

/* ---------- Conversation ---------- */

function picture(image) {
  const img = el('img');
  img.src = image.url;
  img.alt = image.title;
  return img;
}

function sourceList(sources) {
  const box = el('details', 'sources');
  const pages = [...new Set(sources.flatMap(s => s.pages))].sort((a, b) => a - b);
  box.append(el('summary', '', `Chapter pages used: ${pages.join(', ')}`));
  const list = el('ol');
  for (const s of sources) {
    const li = el('li');
    const meter = el('meter');
    meter.value = s.score;
    meter.title = `Match score ${s.score}`;
    li.append(meter, `Page ${s.pages.join(', ')}: ${readSection(s.section).name}`);
    list.append(li);
  }
  box.append(list);
  return box;
}

async function ask(question) {
  if (busy || !chapter) return;
  $('welcome').hidden = true;
  setBusy(true);
  const heading = $('log').appendChild(el('div', 'user', question));
  const reply = $('log').appendChild(el('div', 'bot'));
  const text = reply.appendChild(el('div', 'answer waiting', 'Reading the chapter...'));
  heading.scrollIntoView({ block: 'start' });
  try {
    const j = await api('/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ topicId: chapter.topicId, question }),
    });
    text.textContent = j.answer;
    if (j.image) {
      const figure = el('button', 'figure');
      figure.append(picture(j.image));
      figure.onclick = () => openViewer(j.image);
      reply.append(figure, el('p', 'caption', `${j.image.title}. Click to enlarge.`));
    }
    if (j.sources.length) reply.append(sourceList(j.sources));
  } catch (e) {
    text.textContent = e.message;
    reply.classList.add('error');
    $('q').value = question; // keep the question so it can be sent again
  }
  text.classList.remove('waiting');
  setBusy(false);
  heading.scrollIntoView({ block: 'start' });
  $('q').focus({ preventScroll: true });
}

/* ---------- Diagram viewer ---------- */

function openViewer(image) {
  $('viewerImg').src = image.url;
  $('viewerImg').alt = image.title;
  $('viewerTitle').textContent = image.title;
  $('viewerText').textContent = image.description;
  $('viewerAsk').onclick = () => { $('viewer').close(); ask(image.question); };
  $('viewer').showModal();
}

/* ---------- Events ---------- */

$('viewerClose').onclick = () => $('viewer').close();
$('viewer').onclick = e => { if (e.target === $('viewer')) $('viewer').close(); };
$('file').onchange = () => upload($('file').files[0]);
$('uploadForm').onsubmit = e => e.preventDefault();
$('drop').ondragover = e => { e.preventDefault(); $('drop').classList.add('over'); };
$('drop').ondragleave = () => $('drop').classList.remove('over');
$('drop').ondrop = e => {
  e.preventDefault();
  $('drop').classList.remove('over');
  upload(e.dataTransfer.files[0]);
};
$('chatForm').onsubmit = e => {
  e.preventDefault();
  const question = $('q').value.trim();
  if (!question) return;
  $('q').value = '';
  ask(question);
};

restore();

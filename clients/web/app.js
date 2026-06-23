'use strict';

import { startVoiceSession } from './voice.js';

// ---- tiny helpers ------------------------------------------------------------
const $ = (id) => document.getElementById(id);
const escapeHtml = (s) =>
  String(s).replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));

const app = { sessionId: null, questions: [], voice: null, graded: false };

const VIEWS = ['upload', 'interview', 'results'];
function setView(name) {
  for (const v of VIEWS) $(`view-${v}`).hidden = v !== name;
}

// ---- upload -> start ---------------------------------------------------------
async function onStart() {
  const file = $('resume').files[0];
  const jd = $('jd').value.trim();
  const notes = $('notes').value.trim();
  if (!file) return setUploadStatus('Please choose a resume (PDF, DOCX or TXT).');
  if (!jd) return setUploadStatus('Please paste a job description.');

  $('startBtn').disabled = true;
  setUploadStatus('Reading resume and generating questions… this can take a minute.');

  const form = new FormData();
  form.append('resume', file);
  form.append('job_description', jd);
  form.append('notes', notes);

  let res;
  try {
    res = await fetch('/start', { method: 'POST', body: form });
  } catch (err) {
    $('startBtn').disabled = false;
    return setUploadStatus(`Network error: ${err.message}`);
  }
  if (!res.ok) {
    const detail = await res.json().then((d) => d.detail).catch(() => res.statusText);
    $('startBtn').disabled = false;
    return setUploadStatus(`Could not start: ${detail}`);
  }

  const data = await res.json();
  app.sessionId = data.session_id;
  app.questions = data.questions || [];
  app.graded = false;
  renderQuestions(0);
  setView('interview');
  await beginInterview();
  $('startBtn').disabled = false;
}

const setUploadStatus = (t) => ($('upload-status').textContent = t);

// ---- interview ---------------------------------------------------------------
async function beginInterview() {
  setIvStatus('connecting…');
  $('transcript-log').innerHTML = '';
  $('partial').textContent = '';
  try {
    app.voice = await startVoiceSession(app.sessionId, {
      onEvent: handleEvent,
      onStatus: (s) => setIvStatus(s),
      onClose: () => setIvStatus('disconnected'),
    });
  } catch (err) {
    setIvStatus(`mic error: ${err.message}`);
    return;
  }
  setIvStatus('Hold “Talk” and say hello to begin.');
}

function handleEvent(msg) {
  switch (msg.type) {
    case 'partial':
      $('partial').textContent = msg.text;
      break;
    case 'final':
      $('partial').textContent = '';
      if (msg.text.trim()) appendLine('You', msg.text, 'you');
      break;
    case 'assistant_text':
      if (msg.text.trim()) appendLine('Interviewer', msg.text, 'bot');
      break;
    case 'speaking_start':
      $('spkDot').classList.add('speaking');
      setIvStatus('interviewer speaking…');
      break;
    case 'speaking_end':
      $('spkDot').classList.remove('speaking');
      setIvStatus('your turn — hold “Talk”');
      break;
    case 'interrupted':
      $('spkDot').classList.remove('speaking');
      setIvStatus('interrupted');
      break;
    case 'progress':
      if (msg.data) renderQuestions(msg.data.current_index, msg.data);
      break;
    case 'result':
      if (msg.data) showGrade(msg.data);
      break;
    case 'call_ended':
      endInterview();
      break;
  }
}

function appendLine(who, text, cls) {
  const log = $('transcript-log');
  const line = document.createElement('div');
  line.className = `line ${cls}`;
  line.innerHTML = `<span class="who">${who}</span> ${escapeHtml(text)}`;
  log.appendChild(line);
  log.scrollTop = log.scrollHeight;
}

function renderQuestions(currentIndex, progress) {
  const list = $('questions');
  list.innerHTML = '';
  app.questions.forEach((q, i) => {
    const li = document.createElement('li');
    let status = 'pending';
    if (i < currentIndex) status = 'done';
    else if (i === currentIndex) status = 'current';
    li.className = `q ${status}`;
    li.innerHTML =
      `<span class="q-focus">${escapeHtml(q.focus_area)}</span>` +
      `<span class="q-text">${escapeHtml(q.text)}</span>`;
    list.appendChild(li);
  });
  if (progress) {
    $('q-count').textContent = `${progress.asked}/${progress.total} asked · ${progress.answered} answered`;
  } else {
    $('q-count').textContent = `0/${app.questions.length} asked`;
  }
}

const setIvStatus = (t) => ($('iv-status').textContent = t);

function endInterview() {
  setIvStatus('interview ended — grading…');
  // Keep the socket open so the `result` event can arrive over WS; the
  // /result poll is the fallback. The socket is closed once the grade shows.
  setView('results');
  $('results-status').textContent = 'Grading your interview… this can take a moment.';
  pollResult(app.sessionId);
}

function stopVoice() {
  if (app.voice) { app.voice.stop(); app.voice = null; }
}

// ---- results -----------------------------------------------------------------
async function pollResult(sessionId, attempt = 0) {
  if (app.graded || sessionId !== app.sessionId) return;
  try {
    const res = await fetch(`/result/${sessionId}`);
    if (res.ok) {
      const data = await res.json();
      if (data.status === 'done' && data.grade) return showGrade(data.grade);
    }
  } catch (_) { /* keep polling */ }
  if (attempt < 60) setTimeout(() => pollResult(sessionId, attempt + 1), 2000);
  else $('results-status').textContent = 'Grading is taking longer than expected. Please wait…';
}

function showGrade(grade) {
  if (app.graded) return;
  app.graded = true;
  setView('results');   // robust to `result` arriving before `call_ended`
  stopVoice();          // grade in hand — close the socket
  $('results-status').textContent = '';
  $('overall').textContent = `${grade.overall_score}/10`;
  $('grade-summary').textContent = grade.summary || '';

  const dims = $('dimensions');
  dims.innerHTML = '';
  (grade.dimensions || []).forEach((d) => {
    const row = document.createElement('div');
    row.className = 'dim';
    row.innerHTML =
      `<span class="dim-name">${escapeHtml(d.name.replace(/_/g, ' '))}</span>` +
      `<span class="bar"><span class="fill" style="width:${d.score * 10}%"></span></span>` +
      `<span class="dim-score">${d.score}/10</span>` +
      `<span class="dim-note">${escapeHtml(d.note || '')}</span>`;
    dims.appendChild(row);
  });

  renderList('strengths', grade.strengths);
  renderList('weaknesses', grade.weaknesses);
  $('grade-notes').textContent = grade.notes || '';
}

function renderList(id, items) {
  const ul = $(id);
  ul.innerHTML = '';
  (items || []).forEach((item) => {
    const li = document.createElement('li');
    li.textContent = item;
    ul.appendChild(li);
  });
}

// ---- wiring ------------------------------------------------------------------
function wire() {
  $('startBtn').addEventListener('click', () => onStart());

  const talk = $('talkBtn');
  const begin = () => { if (app.voice) { app.voice.beginTalk(); $('micDot').classList.add('on'); setIvStatus('recording… release to send'); } };
  const end = () => { if (app.voice && app.voice.sending) { app.voice.endTalk(); $('micDot').classList.remove('on'); setIvStatus('thinking…'); } };
  talk.addEventListener('pointerdown', begin);
  talk.addEventListener('pointerup', end);
  talk.addEventListener('pointerleave', end);
  document.addEventListener('keydown', (e) => {
    if (e.code === 'Space' && !e.repeat && app.voice && !$('view-interview').hidden) { e.preventDefault(); begin(); }
  });
  document.addEventListener('keyup', (e) => {
    if (e.code === 'Space' && app.voice && !$('view-interview').hidden) { e.preventDefault(); end(); }
  });

  $('interruptBtn').addEventListener('click', () => app.voice && app.voice.interrupt());
  $('endBtn').addEventListener('click', () => {
    if (app.voice) app.voice.endCall();
    endInterview();
  });
  $('restartBtn').addEventListener('click', () => {
    stopVoice();
    app.sessionId = null; app.questions = []; app.graded = false;
    $('resume').value = ''; setUploadStatus('');
    setView('upload');
  });

  window.addEventListener('beforeunload', () => { if (app.voice) app.voice.stop(); });
  setView('upload');
}

wire();

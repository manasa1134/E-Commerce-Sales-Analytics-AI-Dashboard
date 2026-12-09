(function () {
  const $ = id => document.getElementById(id);
  const fab = $('chatFab'), panel = $('chatPanel'), log = $('chatLog'), form = $('chatForm');
  const input = $('chatInput'), send = $('chatSend'), chips = $('chatChips');

  const SUGGESTIONS = [
    'Which state has the highest sales?',
    'Which category is most profitable?',
    'Top 5 products by revenue',
    'Most used payment mode',
    'Monthly sales trend',
    'Compare Electronics vs Clothing',
    'Give me an overview'
  ];
  const WELCOME = 'Hi! Ask me anything about the sales data: states, categories, products, payments, trends or comparisons.';
  let history = [];
  let busy = false;

  // Safe rendering: escape everything, then allow only **bold** and line breaks.
  function render(el, text) {
    el.replaceChildren();
    text.split('\n').forEach((line, i) => {
      if (i) el.appendChild(document.createElement('br'));
      line.split(/(\*\*[^*]+\*\*)/g).forEach(part => {
        if (/^\*\*[^*]+\*\*$/.test(part)) {
          const b = document.createElement('strong');
          b.textContent = part.slice(2, -2);
          el.appendChild(b);
        } else if (part) {
          el.appendChild(document.createTextNode(part));
        }
      });
    });
  }

  function addMessage(role, text, meta) {
    const row = document.createElement('div');
    row.className = 'msg ' + role;
    const bubble = document.createElement('div');
    bubble.className = 'bubble';
    render(bubble, text);
    row.appendChild(bubble);
    if (meta) {
      const small = document.createElement('small');
      small.textContent = meta;
      row.appendChild(small);
    }
    log.appendChild(row);
    log.scrollTop = log.scrollHeight;
    return row;
  }

  function showTyping() {
    const row = document.createElement('div');
    row.className = 'msg bot typing';
    row.innerHTML = '<div class="bubble"><i></i><i></i><i></i></div>';
    log.appendChild(row);
    log.scrollTop = log.scrollHeight;
    return row;
  }

  function setBusy(value) {
    busy = value;
    send.disabled = value;
    input.disabled = value;
  }

  async function ask(question) {
    question = question.trim();
    if (!question || busy) return;
    addMessage('user', question);
    input.value = '';
    chips.hidden = true;
    setBusy(true);
    const typing = showTyping();
    try {
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question, history: history.slice(-6) })
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const detail = Array.isArray(data.detail) ? 'Please check your question and try again.' : data.detail;
        throw new Error(detail || 'Something went wrong. Please try again.');
      }
      typing.remove();
      const label = data.source === 'gemini' ? 'Gemini' : 'Built-in analyst';
      addMessage('bot', data.answer, data.notice ? `${label} · ${data.notice}` : label);
      $('chatMode').textContent = label;
      history.push({ role: 'user', content: question }, { role: 'assistant', content: data.answer });
      history = history.slice(-12);
    } catch (err) {
      typing.remove();
      addMessage('bot error', err.message || 'Could not reach the server.');
    } finally {
      setBusy(false);
      if (!panel.hidden) input.focus();
    }
  }

  function buildChips() {
    chips.replaceChildren(...SUGGESTIONS.map(text => {
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = text;
      b.addEventListener('click', () => ask(text));
      return b;
    }));
    chips.hidden = false;
  }

  function reset() {
    history = [];
    log.replaceChildren();
    addMessage('bot', WELCOME);
    buildChips();
  }

  function open() {
    panel.hidden = false;
    fab.setAttribute('aria-expanded', 'true');
    fab.classList.add('hidden');
    input.focus();
  }
  function close() {
    panel.hidden = true;
    fab.setAttribute('aria-expanded', 'false');
    fab.classList.remove('hidden');
    fab.focus();
  }

  fab.addEventListener('click', open);
  $('navChat').addEventListener('click', open);
  $('chatClose').addEventListener('click', close);
  $('chatClear').addEventListener('click', reset);
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !panel.hidden) close(); });
  form.addEventListener('submit', e => { e.preventDefault(); ask(input.value); });

  fetch('/api/health').then(r => r.json()).then(h => {
    $('chatMode').textContent = h.gemini_enabled ? 'Powered by Gemini' : 'Built-in analyst';
  }).catch(() => {});

  reset();
})();

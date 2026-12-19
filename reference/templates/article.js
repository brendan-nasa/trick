// Add controls only to the page being read. Keep them outside <pre> so
// selecting code, copying it and searching it all use the same text.
function copyButton(target, label, description, text = target.textContent) {
  const button = element('button', label);
  button.type = 'button';
  button.className = 'copy';
  function setLabel(value) {
    button.textContent = value;
    button.setAttribute('aria-label', `${value}: ${description}`);
  }
  setLabel(label);
  let reset;
  button.addEventListener('click', async () => {
    clearTimeout(reset);
    try {
      await navigator.clipboard.writeText(text);
      setLabel('Copied');
      announce(`Copied ${description}.`);
      reset = setTimeout(() => setLabel(label), 1600);
    } catch {
      // Some offline viewers deny clipboard writes. Leave a usable selection.
      const range = document.createRange();
      range.selectNodeContents(target);
      if (target.firstChild?.nodeType === Node.TEXT_NODE && text.length < target.textContent.length) {
        range.setEnd(target.firstChild, text.length);
      }
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      setLabel('Use Ctrl+C or ⌘C');
      announce('Selected. Press Control C or Command C to copy.');
      button.addEventListener('blur', () => setLabel(label), {once: true});
    }
  });
  return button;
}

function sourceLink(link) {
  const path = link.getAttribute('href').slice(sourceBase.length);
  const code = link.querySelector('code');
  const location = code.textContent.split('–')[0];
  link.after(copyButton(code, 'Copy path', location, location));
  link.dataset.source = path;
  setSourceTarget(link);
}

function setSourceTarget(link) {
  link.href = (appearance.localSources ? '../../' : sourceBase) + link.dataset.source;
  link.title = appearance.localSources ? 'Open in the local checkout' : 'Open on GitHub';
}

document.querySelector('input[name="localSources"]').addEventListener('change', () => {
  document.querySelectorAll('a[data-source]').forEach(setSourceTarget);
});

function prepareArticle(article) {
  if (article.dataset.ready) return;
  article.dataset.ready = 'true';
  article.querySelectorAll('pre').forEach(pre => {
    formatCode(pre);
    if (!pre.matches('[data-example], [data-language="S_define"], .syntax pre, .example')) return;
    const container = element('div', '');
    container.className = 'code-block';
    pre.before(container);
    container.append(pre, copyButton(pre, 'Copy', `${pre.dataset.language} code`));
  });
  article.querySelectorAll('.sources a').forEach(sourceLink);
}

// Only scrollable tables need a keyboard stop. Recheck on page changes,
// zoom, font loading and disclosure expansion.
if ('ResizeObserver' in window) {
  const observer = new ResizeObserver(entries => {
    for (const {target} of entries) {
      const box = target.closest('.table-scroll');
      if (box.scrollWidth > box.clientWidth) {
        box.tabIndex = 0;
        box.setAttribute('role', 'region');
        box.setAttribute('aria-label', box.querySelector('table').getAttribute('aria-label'));
      } else {
        for (const attr of ['tabindex', 'role', 'aria-label']) box.removeAttribute(attr);
      }
    }
  });
  for (const box of document.querySelectorAll('.table-scroll')) {
    observer.observe(box);
    observer.observe(box.querySelector('table'));
  }
}

let printDetails = [];
window.addEventListener('beforeprint', () => {
  printDetails = [...document.querySelectorAll('article:not([hidden]) details:not([open])')];
  for (const details of printDetails) details.open = true;
});
window.addEventListener('afterprint', () => {
  for (const details of printDetails) details.open = false;
  printDetails = [];
});

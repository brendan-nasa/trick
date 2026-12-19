const byId = id => document.getElementById(id);
const query = byId('query');
const filterToggle = byId('filter-toggle');
const filterPanel = byId('filters');
const clearFilters = byId('clear-filters');
const filters = ['interface', 'kind', 'status'].map(byId);
const kindFilter = byId('kind');
const kindHelp = byId('kind-help');
const kindDescription = byId('kind-description');
const results = byId('results');
const sections = document.querySelectorAll('main > article, main > section');
const more = byId('more');
const inventory = byId('inventory');
const topicHint = byId('topic-hint');
const statusFilter = byId('status');
let index, matches, shown, topic, activeFilters;
let announcement;

// Keep the live region mounted. Only speech waits for a pause in typing.
function announce(message, delay = 0) {
  clearTimeout(announcement);
  const status = byId('feedback');
  status.textContent = '';
  announcement = setTimeout(() => { status.textContent = message; }, delay);
}

// The browser can't restore a long list until its rows have been rebuilt.
if ('scrollRestoration' in history) history.scrollRestoration = 'manual';

function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

function formatCount(n) {
  return n < 10000 ? String(n) : n.toLocaleString('en-US');
}

// Reuse the rendered inline code without interpreting catalog text as HTML.
function copyProse(source) {
  return Array.from(source.childNodes, child => child.cloneNode(true));
}

// A wrapped continuation starts four columns beyond its own leading spaces.
// Retain literal newlines, inline comments and <wbr> for selection and copying.
function formatCode(pre) {
  if (pre.dataset.formatted) return;
  pre.dataset.formatted = 'true';
  if (pre.dataset.language) {
    for (const node of [...pre.childNodes]) {
      if (node.nodeType === Node.TEXT_NODE) highlightText(node, pre.dataset.language);
    }
  }
  if (CSS.supports('text-indent', '4ch hanging each-line') &&
      !/(^|\n)[ \t]/.test(pre.textContent)) return;
  const lines = document.createDocumentFragment();
  let line = element('code', '');
  line.className = 'source-line';
  lines.append(line);
  for (const node of [...pre.childNodes]) {
    if (node.nodeType !== Node.TEXT_NODE) {
      line.append(node);
      continue;
    }
    node.data.split('\n').forEach((text, i) => {
      if (i) {
        line = element('code', '');
        line.className = 'source-line';
        lines.append('\n', line);
      }
      line.append(text);
    });
  }
  for (const box of lines.children) {
    const spaces = box.textContent.match(/^[ \t]*/)[0].replaceAll('\t', '    ').length;
    box.style.setProperty('--indent', `${spaces + 4}ch`);
  }
  pre.classList.add('wrapped');
  pre.replaceChildren(lines);
}

function declaration(item, record) {
  const status = ['deprecated', 'internal'].includes(record.status) ? record.status : null;
  if (status || record.requires) {
    const meta = element('p', [status, record.requires && `Requires ${record.requires}`]
      .filter(Boolean).join(' · '));
    meta.className = 'note';
    item.append(meta);
  }
  if (record.signature) {
    const pre = element('pre', '');
    if (['Python', 'C', 'C++', 'C/C++', 'S_define'].includes(record.interface)) {
      pre.dataset.language = record.interface;
    }
    for (const part of record.signature.split(/(?<=\()/)) {
      pre.append(part);
      if (part.endsWith('(')) pre.append(document.createElement('wbr'));
    }
    formatCode(pre);
    item.append(pre);
  }
  if (record.summary) item.append(element('p', record.summary));
  if (record.aliases) item.append(element('p', `Also: ${record.aliases.join(', ')}`));
  const paths = [`${record.source}#L${record.line}`, ...(record.other_sources || [])];
  if (record.evidence) paths.push(record.evidence);
  for (const path of paths) {
    const link = element('a', '');
    link.append(element('code', path.replace(/#L(\d+)(?:-L(\d+))?$/, (_, start, end) =>
      `:${start}${end ? '–' + end : ''}`)));
    link.href = sourceBase + path;
    const line = document.createElement('p');
    line.className = 'source';
    line.append(link);
    sourceLink(link);
    item.append(line);
  }
}

function result(entry, expanded) {
  const {name, slug} = entry;
  const input = query.value.trim();
  const {records, representative} = resultRecords(entry, activeFilters, input);
  const spelling = input.split('(', 1)[0].trim();
  // Guides can provide a row for each declaration. An exact lookup should
  // take the reader to that row, not just the beginning of the guide.
  const member = spelling && records.find(r => r.anchor &&
    (r.name === spelling || shortName(r.name) === spelling || r.aliases?.includes(spelling)));
  const displayName = member?.name || representative?.name || name;
  const deprecated = records.some(r => r.status === 'deprecated' ||
    r.overloads?.some(v => v.status === 'deprecated'));
  const allDeprecated = records.every(r => r.status === 'deprecated');
  if (slug) {
    const page = pages[slug];
    const link = element('a', '');
    link.className = 'row';
    const target = member && byId(`${slug}/${member.anchor}`);
    link.href = `#${target ? target.id : slug}`;
    const label = entry.internal ? 'internal' : member?.kind || representative?.kind || page.kind;
    const summary = element('span', '');
    summary.append(...copyProse(target ? target.querySelector('td') : byId(slug).querySelector('.lead')));
    if (!target && name !== displayName) summary.prepend(element('code', name), ' · ');
    if (!target && representative && records.length > 1) {
      const others = records.length - 1;
      summary.append(element('small', ` (${others} other spelling${others === 1 ? '' : 's'})`));
    }
    const requires = requirementLabel(records, representative, input);
    if (requires) summary.append(element('small', ` · Requires ${requires}`));
    if (deprecated && !allDeprecated) {
      const note = element('small', 'Includes deprecated members');
      note.className = 'deprecated-label';
      summary.append(note);
    }
    link.append(element('small', allDeprecated ? 'deprecated' : label), element('code', displayName), summary);
    return link;
  }
  const item = document.createElement('details');
  const title = document.createElement('summary');
  const interfaces = [...new Set(records.map(r => r.interface))].join(' / ');
  const kinds = [...new Set(records.map(r => r.kind))].join(' / ');
  const label = allDeprecated ? 'deprecated' : deprecated ? 'includes deprecated' : kinds;
  const heading = element('span', '');
  heading.className = 'result-title';
  heading.append(element('code', displayName), element('small', `${interfaces} · ${label}`));
  title.append(heading);
  item.append(title);
  item.addEventListener('toggle', () => {
    if (item.open) expand(item, records);
  });
  if (expanded) {
    expand(item, records);
    item.open = true;
    item.querySelectorAll('details').forEach((child, j) => { child.open = expanded[j]; });
  }
  return item;
}

// Restore an expanded result synchronously on Back, before restoring scroll.
function expand(item, group) {
  if (item.childElementCount > 1) return;
  for (const record of group) {
    if (group.length > 1) item.append(element('h2', `${record.interface} · ${record.kind} · ${record.name}`));
    if (record.overloads) {
      const variants = document.createElement('details');
      variants.append(element('summary', `${record.overloads.length} declarations`));
      for (const variant of record.overloads) {
        declaration(variants, {status: record.status, requires: record.requires, ...variant});
      }
      variants.open = byId('status').value === 'deprecated';
      item.append(variants);
    } else {
      declaration(item, record);
    }
  }
}

function showMore(limit = shown + 60, expanded) {
  for (; shown < Math.min(matches.length, limit); shown++) {
    results.append(result(matches[shown], expanded?.get(shown)));
  }
  more.hidden = shown >= matches.length;
}

function updateInternals() {
  if (!CSS.supports('selector(:has(*))')) {
    document.body.classList.toggle('with-internals', internal.checked);
  }
  // A shared URL can request only internal results without opting this
  // browser into Internals. Keep that selection visible with a reveal button.
  const option = statusFilter.querySelector('option[value="internal"]');
  if (option) option.hidden = !internal.checked && !option.selected;
}

function show(id) {
  clearTimeout(announcement);
  byId('feedback').textContent = '';
  topicHint.hidden = true;
  for (const section of sections) section.hidden = section.id !== id;
  const section = byId(id);
  if (section.tagName === 'ARTICLE') prepareArticle(section);
  const parent = section.querySelector('.crumb a:not([href="#home"])')?.hash.split('/')[0];
  for (const link of document.querySelectorAll('.primary a')) {
    if (link.hash === `#${id}`) link.setAttribute('aria-current', 'page');
    else if (link.hash === parent) link.setAttribute('aria-current', 'location');
    else link.removeAttribute('aria-current');
  }
  const title = pages[id]?.name || {home: 'Index', inventory: 'Inventory', licenses: 'Licenses'}[id];
  document.title = `${title} · Trick Reference`;
}

function showFilters(open) {
  filterPanel.hidden = !open;
  filterToggle.setAttribute('aria-expanded', String(open));
}

function resetFilters() {
  filters.forEach(f => f.value = '');
  updateInternals();
  query.focus();
  changeSearch();
}

function describeFilters(selected) {
  filterToggle.textContent = selected.length ? `Filters (${selected.length})` : 'Filters';
  clearFilters.hidden = !selected.length;
  const kind = kindFilter.value;
  if (kindDescription.dataset.kind === kind) return;
  kindDescription.dataset.kind = kind;
  kindDescription.hidden = !kind;
  kindDescription.replaceChildren();
  if (!kind) return;
  const row = kindHelp.querySelector(`[data-kind="${kind}"]`);
  kindDescription.append(element('strong', `${kind}: `), ...copyProse(row.cells[1]),
    ' Example: ', row.cells[2].firstElementChild.cloneNode(true), '.');
}

function search(saved = {}) {
  if (!index) {
    for (const [slug, page] of Object.entries(pages)) {
      page.prose = articleText(byId(slug).querySelector('.article-body'));
    }
    index = buildIndex(groups, pages);
  }
  show('inventory');
  const selected = filters.filter(f => f.value);
  describeFilters(selected);
  const found = lookup(index, query.value.trim(), selected, internal.checked);
  matches = found.matches;
  activeFilters = found.filters;
  byId('count').textContent = `${formatCount(matches.length)} result${matches.length === 1 ? '' : 's'}`;
  byId('hidden-matches').hidden = !found.hidden;
  byId('hidden-count').textContent = found.hiddenExact
    ? 'An exact match is internal to Trick.'
    : `${formatCount(found.hidden)} matching internal ${found.hidden === 1 ? 'entry' : 'entries'} hidden.`;
  announce(`${byId('count').textContent}.` + (found.hidden ? ` ${byId('hidden-count').textContent}` : ''), 200);
  results.replaceChildren();
  if (!matches.length && !found.hidden) results.append(element('p', 'No matches. Try a shorter name or clear the filters.'));
  shown = 0;
  showMore(saved.shown || 60, new Map(saved.expanded));
}

function rememberView(link) {
  const state = { ...history.state, y: scrollY };
  if (!inventory.hidden) {
    state.shown = shown;
    state.filtersOpen = !filterPanel.hidden;
    state.internals = internal.checked;
    state.expanded = [];
    // Anchor focus to a row: lazy expansion above it can insert controls
    // between the click and Back. A mouse click need not focus the link.
    const target = link || document.activeElement;
    state.focus = null;
    Array.from(results.children).forEach((item, i) => {
      if (item.contains(target)) {
        state.focus = {row: i, control: resultControls(item).indexOf(target)};
      }
      if (item.open) {
        state.expanded.push([i, Array.from(item.querySelectorAll('details'), d => d.open)]);
      }
    });
  }
  try { history.replaceState(state, ''); } catch { /* No History API in some previews. */ }
}

// Give each search one history entry, not one per character. Back from a
// result restores the query and all three filters, even in the offline file.
function changeSearch() {
  const params = new URLSearchParams();
  if (query.value) params.set('q', query.value);
  for (const filter of filters) if (filter.value) params.set(filter.id, filter.value);
  const hash = '#inventory' + (params.toString() ? '?' + params : '');
  if (hash !== location.hash) {
    try {
      if (inventory.hidden) {
        rememberView();
        history.pushState({fromArticle: true}, '', hash);
      } else {
        history.replaceState({fromArticle: history.state?.fromArticle}, '', hash);
      }
    } catch {
      // hashchange will render once. Replace subsequent edits rather than
      // adding one entry per keystroke in restricted file: previews.
      if (inventory.hidden) location.hash = hash;
      else location.replace(new URL(hash, location.href));
      return;
    }
  }
  search();
}

function decode(value) {
  try { return decodeURIComponent(value); } catch { return value; }
}

function focusHeading(section) {
  const heading = section.matches('tr') ? section.querySelector('th') : section.querySelector('h1, h2, summary');
  if (!heading) return;
  if (heading.tagName !== 'SUMMARY') heading.tabIndex = -1;
  heading.focus({preventScroll: true});
}

function showTopic() {
  topicHint.hidden = !topic.classList.contains('internal') || internal.checked;
  if (!topicHint.hidden) {
    window.scrollTo(0, 0);
    topicHint.querySelector('button').focus({preventScroll: true});
    return;
  }
  if (topic.tagName === 'DETAILS') topic.open = true;
  topic.scrollIntoView();
  focusHeading(topic);
}

function navigate(event) {
  const [path, params] = location.hash.slice(1).split('?');
  const [id, scope] = path.split('/').map(decode);
  const state = new URLSearchParams(id === 'inventory' ? params : '');
  query.value = state.get('q') || '';
  for (const f of filters) {
    const value = state.get(f.id) || (f.id === 'interface' && id === 'inventory' && scope);
    f.value = [...f.options].some(o => o.value === value) ? value : '';
  }
  updateInternals();
  const saved = history.state || {};
  const restore = event?.type !== 'click' && saved.y !== undefined &&
    (id !== 'inventory' || saved.internals === internal.checked);
  const page = id === 'licenses' || Object.hasOwn(pages, id) ? id : 'home';
  if (id === 'inventory') {
    showFilters(saved.filtersOpen ?? (!query.value || filters.some(f => f.value)));
    search(restore ? saved : {});
  } else {
    showFilters(false);
    describeFilters([]);
    show(page);
  }
  topic = scope && id !== 'inventory' && byId(`${page}/${scope}`);
  if (topic && (!restore || (topic.classList.contains('internal') && !internal.checked))) {
    showTopic();
  } else if (restore) {
    if (id === 'inventory') {
      const row = results.children[saved.focus?.row];
      const target = row && (row.matches('a') ? row : resultControls(row)[saved.focus.control]);
      (target || query).focus({preventScroll: true});
    } else focusHeading(byId(page));
    window.scrollTo(0, saved.y);
  } else {
    window.scrollTo(0, 0);
    if (event && (id !== 'inventory' || document.activeElement !== query)) {
      focusHeading(id === 'inventory' ? inventory : byId(page));
    }
  }
}

internal.addEventListener('change', () => {
  preference('internals', String(internal.checked));
  if (!internal.checked && statusFilter.value === 'internal') statusFilter.value = '';
  updateInternals();
  if (!inventory.hidden) changeSearch();
  else if (topic?.classList.contains('internal')) topicHint.hidden = internal.checked;
});
query.addEventListener('input', changeSearch);
filterToggle.addEventListener('click', () => showFilters(filterPanel.hidden));
clearFilters.addEventListener('click', resetFilters);
statusFilter.addEventListener('change', updateInternals);
filters.forEach(f => f.addEventListener('change', changeSearch));
more.addEventListener('click', () => {
  const next = shown;
  showMore();
  const item = results.children[next];
  (item.querySelector('summary') || item).focus();
});
window.addEventListener('hashchange', navigate);
document.addEventListener('click', event => {
  if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey ||
      event.shiftKey || event.altKey) return;
  if (event.target.closest('.show-internals') && !internal.checked) {
    internal.click();
    if (!inventory.hidden) (results.querySelector('a, summary') || query).focus();
    else if (topicHint.contains(event.target)) showTopic();
    else focusHeading(event.target.closest('article'));
    return;
  }
  const link = event.target.closest('a');
  if (!link) return;
  if (link.matches('.skip, [href="#top"]')) {
    event.preventDefault();
    const target = byId(link.hash.slice(1));
    target.focus({preventScroll: true});
    target.scrollIntoView();
    return;
  }
  if (link.getAttribute('href')?.startsWith('#') && link.hash === (location.hash || '#home')) {
    event.preventDefault();
    navigate(event);
  } else {
    rememberView(link);
  }
});

function resultControls(container = results) {
  return [...container.querySelectorAll('summary, a, button')].filter(el => el.getClientRects().length);
}

function escapeSearch(target) {
  const disclosure = target.closest('details[open]');
  if (disclosure) {
    disclosure.open = false;
    disclosure.querySelector('summary').focus();
  } else if (target !== query) {
    query.focus();
    query.select();
  } else if (query.value) {
    query.value = '';
    changeSearch();
  } else if (filters.some(f => f.value)) {
    resetFilters();
  } else if (!inventory.hidden && history.state?.fromArticle) {
    history.back();
  } else {
    focusHeading(document.querySelector('main > :is(article, section):not([hidden])'));
  }
}

document.addEventListener('keydown', event => {
  if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey || event.isComposing) return;
  const target = event.target;
  if (event.key === '/' && appearance.shortcut && !target.matches('input, select, textarea') && !target.isContentEditable) {
    event.preventDefault();
    query.focus();
    query.select();
  } else if (event.key === 'Escape' && !target.matches('select') &&
             (target === query || inventory.contains(target))) {
    event.preventDefault();
    escapeSearch(target);
  } else if (!inventory.hidden && target === query && ['Enter', 'ArrowDown'].includes(event.key)) {
    event.preventDefault();
    const first = results.querySelector('a, summary');
    if (first) first.focus();
    else if (!byId('hidden-matches').hidden) byId('hidden-matches').querySelector('button').focus();
  } else if (!inventory.hidden && results.contains(target) && ['ArrowUp', 'ArrowDown'].includes(event.key)) {
    event.preventDefault();
    const controls = resultControls();
    const next = controls.indexOf(target) + (event.key === 'ArrowDown' ? 1 : -1);
    if (next === controls.length && !more.hidden) {
      more.click();
    } else {
      (next < 0 ? query : controls[next])?.focus();
    }
  }
});
root.classList.remove('loading');
navigate();

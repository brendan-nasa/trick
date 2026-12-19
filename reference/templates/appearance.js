// Apply saved choices before painting the header. Keep the choice separate
// from the resolved colors so System follows changes without a reload.
const darkScheme = matchMedia('(prefers-color-scheme: dark)');
const moreContrast = matchMedia('(prefers-contrast: more)');
const appearance = {
  theme: preference('theme') || 'system',
  contrast: preference('contrast') || 'system',
  typeface: preference('typeface') || 'default',
  highlight: preference('highlight') !== 'false',
  shortcut: preference('shortcut') !== 'false',
  localSources: preference('localSources') === 'true',
};

function applyStyle(target, { theme, contrast, typeface }) {
  target.dataset.theme = theme === 'system' ? (darkScheme.matches ? 'dark' : 'light') : theme;
  target.dataset.contrast =
    contrast === 'system' ? (moreContrast.matches ? 'high' : 'standard') : contrast;
  target.dataset.typeface = typeface;
}

function applyAppearance() {
  applyStyle(root, appearance);
  root.dataset.highlight = String(appearance.highlight);
  const search = document.getElementById('query');
  if (search) {
    if (appearance.shortcut) search.setAttribute('aria-keyshortcuts', '/');
    else search.removeAttribute('aria-keyshortcuts');
    document.querySelector('.search kbd').hidden = !appearance.shortcut;
  }
  // Each button previews just its own change, including live System choices.
  for (const input of document.querySelectorAll('#appearance input[type="radio"]')) {
    applyStyle(input.nextElementSibling, { ...appearance, [input.name]: input.value });
  }
}

applyAppearance();
darkScheme.addEventListener('change', applyAppearance);
moreContrast.addEventListener('change', applyAppearance);

function setupAppearance(menu, internal) {
  applyAppearance();
  for (const input of menu.querySelectorAll('input')) {
    const checkbox = input.type === 'checkbox';
    const key = input.name;
    input.checked = checkbox ? appearance[key] : appearance[key] === input.value;
    input.addEventListener('change', () => {
      appearance[key] = checkbox ? input.checked : input.value;
      preference(key, String(appearance[key]));
      applyAppearance();
    });
  }

  // Move the existing switch, keeping its state and search handlers intact.
  const compact = matchMedia('(max-width: 36.25em)');
  const toggle = menu.querySelector('summary');
  const panel = menu.querySelector('.appearance-panel');
  const label = internal.closest('label');
  function placeSwitch() {
    const focused = document.activeElement === internal;
    if (compact.matches) panel.prepend(label);
    else menu.before(label);
    toggle.title = compact.matches ? 'Appearance and internals' : 'Appearance';
    toggle.setAttribute('aria-label', `Aa: ${toggle.title}`);
    if (focused) {
      (compact.matches && !menu.open ? toggle : internal).focus({ preventScroll: true });
    }
  }
  placeSwitch();
  compact.addEventListener('change', placeSwitch);

  function dismiss(event) {
    if (menu.open && !menu.contains(event.target)) menu.open = false;
  }
  document.addEventListener('click', dismiss);
  document.addEventListener('focusin', dismiss);
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && menu.open) {
      event.preventDefault();
      menu.open = false;
      toggle.focus();
    }
  });
}

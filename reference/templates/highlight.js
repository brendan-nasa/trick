// Color the common tokens in Trick examples, not the surrounding prose,
// formulas or search index. No HTML is parsed from an example or signature.
const pythonKeywords = new Set(
  'and as assert async await break class continue def del elif else except False finally for from global if import in is lambda None nonlocal not or pass raise return True try while with yield'.split(
    ' '
  )
);
const nativeKeywords = new Set(
  'auto bool break case char class const constexpr continue default delete do double else enum explicit extern false float for if inline int long namespace new NULL nullptr operator override private protected public return short signed sizeof static static_cast struct switch template this throw true typedef typename union unsigned using virtual void volatile while'.split(
    ' '
  )
);
const simulationKeywords = new Set([
  'IntegLoop',
  'collect',
  'job_class_order',
  'trick_ret',
  'vcollect',
]);

function codePattern(comments) {
  return new RegExp(
    [
      comments.source,
      /"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'/.source,
      /\b(?:0x[\da-fA-F]+|\d+(?:\.\d*)?(?:[eE][+-]?\d+)?)\b/.source,
      /#{1,2}\w+|[a-zA-Z_]\w*/.source,
    ].join('|'),
    'g'
  );
}

const pythonPattern = codePattern(/#.*/);
const nativePattern = codePattern(/\/\/.*|\/\*[\s\S]*?\*\//);

function highlightText(node, language) {
  const python = language === 'Python';
  const keywords = python ? pythonKeywords : nativeKeywords;
  const text = node.data;
  const out = document.createDocumentFragment();
  let offset = 0;
  for (const match of text.matchAll(python ? pythonPattern : nativePattern)) {
    const word = match[0];
    const end = match.index + word.length;
    let kind;
    if (word.startsWith('/') || (python && word.startsWith('#'))) kind = 'comment';
    else if (/^['"]/.test(word)) kind = 'string';
    else if (/^\d/.test(word)) kind = 'number';
    else if (
      word.startsWith('#') ||
      keywords.has(word) ||
      (language === 'S_define' && simulationKeywords.has(word))
    )
      kind = 'keyword';
    else if (text[end] === '(') kind = 'call';
    else continue;
    out.append(text.slice(offset, match.index));
    // Keep explicit line breaks outside spans for hanging indentation.
    word.split('\n').forEach((part, i) => {
      if (i) out.append('\n');
      const token = document.createElement('span');
      token.className = kind;
      token.textContent = part;
      out.append(token);
    });
    offset = end;
  }
  out.append(text.slice(offset));
  node.replaceWith(out);
}

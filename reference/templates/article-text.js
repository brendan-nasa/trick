// Index only the authored body, independent of the active view, Internals
// setting, and whether the reader has already highlighted this example.
function articleText(body) {
  const parts = [];
  function visit(node) {
    if (node.nodeType === 3) {
      parts.push(node.data);
      return;
    }
    if (node.nodeType !== 1 || /(?:^|\s)(internal|links|list|copy)(?:\s|$)/.test(node.className))
      return;
    const inline = /^(A|B|CODE|EM|SMALL|SPAN|STRONG|WBR)$/.test(node.tagName);
    if (!inline) parts.push(' ');
    for (const child of node.childNodes) visit(child);
    if (!inline) parts.push(' ');
  }
  visit(body);
  return parts.join('').replace(/\s+/g, ' ').trim();
}

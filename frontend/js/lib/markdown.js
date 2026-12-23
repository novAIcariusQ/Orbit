// Markdown from tasks, comments and proposals. This is the only place where text
// becomes markup: markdown-it drops raw HTML, DOMPurify checks the result again.

import DOMPurify from '../../vendor/dompurify.js';
import MarkdownIt from '../../vendor/markdown-it.js';
import { h } from './dom.js';

const parser = new MarkdownIt({ html: false, linkify: true, breaks: true });

const ALLOWED = {
  ALLOWED_TAGS: [
    'p', 'br', 'hr', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'strong', 'em', 's', 'a', 'img', 'ul',
    'ol', 'li', 'blockquote', 'code', 'pre', 'table', 'thead', 'tbody', 'tr', 'th', 'td',
  ],
  ALLOWED_ATTR: ['href', 'src', 'alt', 'title', 'start'],
  ALLOWED_URI_REGEXP: /^(?:https?:|mailto:|#)/i,
  RETURN_DOM_FRAGMENT: true,
};

const TASK_MARK = /^\[([ xX])\]\s+/;

function showCheckboxes(root) {
  for (const item of root.querySelectorAll('li')) {
    const text = document.createTreeWalker(item, NodeFilter.SHOW_TEXT).nextNode();
    const mark = text?.data.match(TASK_MARK);
    if (!mark) continue;
    text.data = text.data.slice(mark[0].length);
    text.before(h('input', { type: 'checkbox', checked: mark[1] !== ' ', disabled: true }));
    item.classList.add('checklist-item');
  }
}

// Guests write proposals: a picture there could tell a stranger's server who reads
// it and when, so `showImages: false` turns pictures into links.
export function renderMarkdown(source, { showImages = true } = {}) {
  const root = h('div', { class: 'markdown' });
  root.append(DOMPurify.sanitize(parser.render(source), ALLOWED));
  if (!showImages) {
    for (const image of root.querySelectorAll('img')) {
      image.replaceWith(h('a', { href: image.src }, image.alt || image.src));
    }
  }
  for (const link of root.querySelectorAll('a')) {
    link.target = '_blank';
    link.rel = 'noopener noreferrer nofollow';
  }
  for (const image of root.querySelectorAll('img')) {
    image.loading = 'lazy';
    image.referrerPolicy = 'no-referrer';
  }
  for (const table of root.querySelectorAll('table')) {
    const scroller = h('div', { class: 'table-scroll', tabindex: '0' });
    table.replaceWith(scroller);
    scroller.append(table);
  }
  showCheckboxes(root);
  return root;
}

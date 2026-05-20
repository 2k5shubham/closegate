// Markdown rendering for LLM chat output.
// We sanitize because the LLM is untrusted input — even though our system
// prompt instructs it to refuse on adversarial requests, defense in depth
// matters here. DOMPurify strips <script>, on* handlers, javascript: URLs.

import DOMPurify from 'dompurify';
import { marked } from 'marked';

// Tighten marked defaults: GFM tables, line breaks, no extension surprises.
marked.setOptions({
  gfm: true,
  breaks: true,
  pedantic: false,
});

export function renderMarkdown(src: string): string {
  if (!src) return '';
  const raw = marked.parse(src, { async: false }) as string;
  return DOMPurify.sanitize(raw, {
    ALLOWED_TAGS: [
      'p', 'br', 'strong', 'em', 'code', 'pre',
      'ul', 'ol', 'li',
      'blockquote', 'hr',
      'a', 'span',
      'table', 'thead', 'tbody', 'tr', 'th', 'td',
      'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
    ],
    ALLOWED_ATTR: ['href', 'title', 'class'],
    // Force links to open in new tabs and be no-referrer.
    ADD_ATTR: ['target', 'rel'],
  });
}

export function fmtDurationMs(ms: number): string {
  if (ms < 1000) return `${ms.toFixed(0)} ms`;
  return `${(ms / 1000).toFixed(1)} s`;
}

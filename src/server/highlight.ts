import { fireproof, highlighter } from '@fireproofed/design/shiki';
import { createHighlighter } from 'shiki';

/** The `highlight` of Fireproof's Code, for design.py. */
export const highlight = highlighter(
  await createHighlighter({ themes: [fireproof], langs: ['python'] }),
);

// The picked games, as cards: on the home page and at the top of the library.
'use strict';

function tale(h) {
  const at = h.seq ? { day: h.day, e: h.seq } : {};
  return `<article class="tale" data-s="${h.script}">
    <p class="fine"><i></i>${esc(scriptName(h.script))}. ${cap(h.winner)} won on day ${h.days}.</p>
    <h3><a href="${gameUrl(h.id, at)}">${esc(h.title)}</a></h3>
    <p>${esc(h.tagline)}</p>
    <figure><blockquote>${esc(h.quote)}${/[.!?]$/.test(h.quote) ? '' : '…'}</blockquote>${h.by ? `<figcaption class="fine">${esc(h.by.player)}, played by ${esc(h.by.model)}</figcaption>` : ''}</figure>
    ${h.story?.length ? `<details><summary>The story, with the ending</summary>${h.story.map((p) => `<p>${esc(p)}</p>`).join('')}${h.why ? `<p><b>Why we picked it.</b> ${esc(h.why)}</p>` : ''}</details>` : ''}
  </article>`;
}

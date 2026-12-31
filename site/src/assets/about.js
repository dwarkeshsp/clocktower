// Every script's characters, one script at a time.
{
  ['_skull', '_whisper', '_tower', 'Slayer'].forEach((name, i) => { $(`#i${i + 1}`).innerHTML = icon(name); });
  ready.then(() => {
    const keys = ['tb', 'bmr', 'ecp', 'cat', 'ext', 'sv'].filter((k) => BOOK.scripts[k]);
    const show = (key) => {
      $('#tabs').innerHTML = keys.map((k) => `<button type="button" class="btn small" data-k="${k}" aria-pressed="${k === key}">${esc(scriptName(k))}</button>`).join('');
      const all = BOOK.scripts[key].characters;
      $('#cast').innerHTML = [['Townsfolk', 'Townsfolk: good, with an ability that helps'], ['Outsider', 'Outsiders: good, with an ability that hurts'], ['Minion', 'Minions: evil, and protecting the Demon'], ['Demon', 'The Demon: evil, and the one to find']]
        .map(([kind, title]) => { const some = all.filter((c) => BOOK.characters[c].kind === kind);
          return `<h3>${title}</h3>${some.map((c) => `<div>${token(c, isEvil(c))}<p><b>${esc(c)}</b>${esc(BOOK.characters[c].ability)}</p></div>`).join('')}`; }).join('');
    };
    show('tb');
    $('#tabs').onclick = (e) => { const b = e.target.closest('button'); if (b) show(b.dataset.k); };
  });
}

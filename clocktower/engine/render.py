"""Turn game events into the text each viewer sees.

Viewers: a player name, 'storyteller', or 'omniscient' (the replay transcript).
Visibility ('to'): 'public', a list of player names, 'st' (Storyteller only) or
'audit' (transcript only). Whispers go to their participants only (the Storyteller
also sees them). Games recorded before whispers became private have public whisper
events: there non-participants see who whispered to whom, but not the words.
"""


def visible(ev, viewer):
    to = ev['to']
    if viewer == 'omniscient': return True
    if to == 'public': return True
    if to == 'audit': return False
    if to == 'st': return viewer == 'storyteller'
    if viewer == 'storyteller' and ev['kind'] == 'whisper': return True
    return viewer in to


def _name(n, viewer, dead=()):
    s = n
    if n == viewer: s += ' (you)'
    elif n in dead: s += ' (dead)'
    return s


def render(ev, viewer, dead=()):
    """Text for this viewer, or None. `dead` is the set of dead players at emit time."""
    if not visible(ev, viewer):
        return None
    k, d = ev['kind'], ev['data']
    nm = lambda n: _name(n, viewer, dead)
    turned = lambda d: f", to {_name(d['to'], viewer)}" if d.get('to') else ''
    if k in ('intro', 'info', 'notice', 'text'):
        return d['text']
    if k == 'header':
        return f"\n— {d['text']} —"
    if k == 'dawn':
        deaths = d['deaths']
        s = d.get('narration') or ''
        tail = (f"Died in the night: {', '.join(deaths)}." if deaths else 'Nobody died in the night.')
        if d.get('risen'):
            tail += f" {', '.join(d['risen'])} {'is' if len(d['risen']) == 1 else 'are'} alive again!"
        return (s + ' ' if s else '') + tail
    if k == 'say':
        return f"{nm(d['speaker'])}{turned(d)}: {d['text']}"
    if k == 'whisper':
        to = ', '.join(nm(x) for x in d['to'])
        if viewer in ('storyteller', 'omniscient') or viewer == d['from'] or viewer in d['to']:
            return f"[whisper] {nm(d['from'])} → {to}: {d['text']}"
        return f"[{d['from']} whispered to {', '.join(d['to'])}]"
    if k == 'meeting':
        return f"({' and '.join(map(nm, d['players']))} {'go on talking' if d['still'] else 'step aside to talk'}.)"
    if k == 'joins':  # (these three: a table where people move about, clocktower/table)
        return f"({nm(d['player'])} joins {' and '.join(map(nm, d['group']))}.)"
    if k == 'drift':
        return f"({' and '.join(map(nm, d['players']))} {'go' if len(d['players']) > 1 or viewer in d['players'] else 'goes'} back to the circle.)"
    if k == 'storyteller':
        return f"STORYTELLER: {d['text']}"
    if k == 'whisper_log':
        sent = ' · '.join(f"{nm(p)} → {' and '.join(nm(x) for x in to) if to else 'no one'}" for p, to in d['sent'].items())
        return f"Who whispered to whom in private time {d['beat']}: {sent}"
    if k == 'slayer':
        head = f"{nm(d['shooter'])} claims the Slayer's power and shoots at {d['target']}."
        return head + (f" {d['target']} dies!" if d['died'] else ' Nothing happens.')
    if k == 'gossip':
        return f"{nm(d['speaker'])} makes a Gossip statement: \"{d['text']}\""
    if k == 'juggle':
        return f"{nm(d['speaker'])} juggles: " + ', '.join(f'{x} is the {c}' for x, c in d['guesses'].items()) + '.'
    if k == 'damsel_guess':
        return f"{nm(d['speaker'])} publicly guesses that {d['target']} is the Damsel." + (' They are right!' if d['right'] else ' Nothing happens.')
    if k == 'boom':
        died = f" {' and '.join([', '.join(d['dead'][:-1])] * (len(d['dead']) > 1) + d['dead'][-1:])} {'dies' if len(d['dead']) == 1 else 'die'}." if d['dead'] else ''
        return (f"BOOM! {d['player']} was the Boomdandy.{died} Only {', '.join(d['left'])} are still alive. When the countdown ends "
                'everyone, dead players too, points at one of them, and whoever has the most fingers pointing at them dies.')
    if k == 'pointing':
        s = ', '.join(f'{nm(x)} at {t}' for x, t in d['fingers'].items())
        return f"Everyone points: {s}. " + (f"{d['died']} dies!" if d['died'] else 'It is a tie, and nobody dies.')
    if k == 'struck':
        return f"{d['player']} drops dead! The nomination stands."
    if k == 'last_words':
        return f"{nm(d['player'])} claims the {d['role']}'s power and chooses {d['target']}."
    if k == 'nominations_open':
        return 'The Storyteller opens nominations.'
    if k == 'nomination':
        return f"{nm(d['nominator'])} nominates {d['nominee']}: {d['text']}" if d.get('text') else f"{nm(d['nominator'])} nominates {d['nominee']}."
    if k == 'virgin':
        return f"{d['nominator']} is executed immediately! The day ends."
    if k == 'defense':
        return f"{nm(d['nominee'])} (defense{turned(d)}): {d['text']}" if d['text'] else f"{nm(d['nominee'])} says nothing in their defense."
    if k == 'vote':
        ghost = ' (spending their ghost vote)' if d.get('ghost') else ''
        remark = f" — {d['text']}" if d.get('text') else ''
        return f"{nm(d['voter'])} votes {'YES' if d['yes'] else 'no'}{ghost}{remark}"
    if k == 'vote_result':
        s = f"{d['nominee']} received {d['votes']} vote{'s' if d['votes'] != 1 else ''} ({d['needed']} needed)."
        return s + {'block': f" {d['nominee']} is about to be executed.",
                    'tie': ' That ties the leader, so nobody is about to be executed.',
                    'short': ''}[d['outcome']]
    if k == 'execution':
        if d.get('by') == 'storyteller':
            return f"The Storyteller executes {d['player']}. The day ends."
        if d.get('survived'):
            return f"{d['player']} is executed, but does not die."
        return f"{d['player']} is executed." + ('' if d['died'] else ' (They were already dead.)')
    if k == 'no_execution':
        return 'Nobody is executed today.'
    if k == 'game_over':
        return f"GAME OVER — {d['winner'].upper()} wins. {d['reason']}"
    if k == 'st_choice':
        return f"[storyteller] {d['id']} → {d['value']}{'' if d['valid'] else ' (INVALID; default used)'}"
    if k == 'night_choice':
        return f"[night] {d['player']} ({d['role']}) chose {', '.join(d['targets']) or 'nobody'}"
    if k == 'setup':
        lines = ['Setup:']
        for i, seat in enumerate(d['seats'], start=1):
            tag = f" [thinks they are the {seat['shown']}]" if seat['shown'] != seat['character'] else ''
            tag += " [Fortune Teller's red herring]" if seat['name'] == d.get('red_herring') else ''
            lines.append(f"{i}. {seat['name']}: {seat['character']}{tag}")
        return '\n'.join(lines + [f"Demon bluffs: {', '.join(d['bluffs'])}"])
    if k == 'death':
        return f"[{d['player']} dies: {d.get('cause', '')}]"
    if k == 'becomes':
        return f"[{d['player']} is now the {d['character']}]"
    if k == 'turns':
        return f"[{d['player']} is now {d['team']} ({d['cause']})]"
    if k == 'revived':
        return f"[{d['player']} is alive again ({d['cause']})]"
    if k == 'st_note':
        return f"[storyteller] {d['text']}"
    if k == 'thinking':
        return '\n'.join('    > ' + line for line in f"💭 {d['player']}: {d['text']}".split('\n'))
    return f"[{k}] {d}"

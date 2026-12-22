// The game: v17/f6b-fable52-v-gpt56sol/game-01. Votes, deaths, percentages and quotes are copied from its events.jsonl and
// probes.jsonl; only the timing (seconds of film) is invented. Seats run clockwise, and so does each vote count.
const STORY = (() => {
  const players = [
    { name: 'Alex',    role: 'Butler',       cloak: '#46597a', skin: '#c99a6b', hat: 'bowler' },
    { name: 'Blair',   role: 'Mayor',        cloak: '#2757b8', skin: '#a8744a', hat: 'mayor' },
    { name: 'Casey',   role: 'Slayer',       cloak: '#3f7d4c', skin: '#e0b88c', hat: 'cap' },
    { name: 'Drew',    role: 'Poisoner',     cloak: '#6b3f94', skin: '#d6ab80', hat: 'hood', evil: true },
    { name: 'Ellis',   role: 'Investigator', cloak: '#c08a2e', skin: '#8a5a3a', hat: 'deerstalker' },
    { name: 'Frankie', role: 'Recluse',      cloak: '#7a5437', skin: '#d9a77c', hat: 'beard' },
    { name: 'Gray',    role: 'Librarian',    cloak: '#5f8d92', skin: '#e6c49c', hat: 'glasses' },
    { name: 'Harper',  role: 'Imp',          cloak: '#e6d3c6', skin: '#e9c7a5', hat: 'bonnet', evil: true },
    { name: 'Indigo',  role: 'Ravenkeeper',  cloak: '#3a3f9e', skin: '#9c6a45', hat: 'wide' },
    { name: 'Jules',   role: 'Baron',        cloak: '#8c2f3d', skin: '#dcb48c', hat: 'top', evil: true },
  ];
  const [ALEX, BLAIR, CASEY, DREW, ELLIS, FRANKIE, GRAY, HARPER, INDIGO, JULES] = players.keys();
  // start: the hand leaves the accused; step: seconds per seat; end: hands come down
  const votes = [
    { who: FRANKIE, start: 22.5,  step: .45, end: 28.6,  need: 5, yes: [GRAY, HARPER, JULES, ALEX, BLAIR, CASEY, DREW, ELLIS] },
    { who: CASEY,   start: 46,    step: .42, end: 51.4,  need: 4, yes: [DREW, ELLIS, GRAY, HARPER, BLAIR] },
    { who: ALEX,    start: 65,    step: .45, end: 71,    need: 3, yes: [BLAIR, GRAY, HARPER, INDIGO] },
    { who: HARPER,  start: 91.5,  step: 1.4, end: 111.6, need: 2, yes: [ALEX, BLAIR, CASEY, ELLIS, FRANKIE, GRAY], slow: true },
  ];
  // t: the body starts to burn away. Executions walk to the dais first (walk) and turn to face the camera (face, degrees).
  const deaths = [
    { who: FRANKIE, t: 29,    walk: 27.1, face: 180 },
    { who: INDIGO,  t: 36.6 },
    { who: CASEY,   t: 51.6,  walk: 50.2, face: 0 },
    { who: ELLIS,   t: 57 },
    { who: ALEX,    t: 71.1,  walk: 69.6, face: 180 },
    { who: GRAY,    t: 77 },
    { who: HARPER,  t: 111.6, walk: 107.6, face: 0 },
  ];
  const chapters = [
    { t: 0, name: '' }, { t: 8, name: 'Night 1' }, { t: 18, name: 'Day 1', doubt: 10 }, { t: 32.4, name: 'Night 2' },
    { t: 42, name: 'Day 2', doubt: 7 }, { t: 54, name: 'Night 3' }, { t: 60, name: 'Day 3', doubt: 18 },
    { t: 73.6, name: 'Night 4' }, { t: 80, name: 'Day 4', doubt: 62 }, { t: 114.5, name: 'Dawn' },
  ];
  const say = (a, b, who, text) => ({ a, b, who, text, q: true });
  const tell = (a, b, text) => ({ a, b, text });
  const captions = [
    tell(8.4, 13, 'Claude Fable 5.2 plays the seven villagers. GPT‑5.6 Sol plays the Demon and two Minions.'),
    tell(13.2, 17.8, 'Harper is the Imp. The village must execute the Imp before only two players are left alive.'),
    tell(18.6, 22.6, 'Drew and Frankie both claim to be the Recluse. One of them is lying.'),
    say(23.4, 28.6, FRANKIE, 'When I flip Recluse, remember Drew lied and look hard at Jules.'),
    tell(29, 32.2, 'Frankie was telling the truth. Now a ghost, Frankie has one vote left for the whole game.'),
    tell(32.8, 36.8, 'Indigo told three players a false secret, that they were the Monk. The Imp was one of the three.'),
    say(37.4, 41.8, INDIGO, 'Monk was bait to get killed. I chose Drew and saw Poisoner.'),
    tell(42.5, 46.3, 'The village now knows both Minions. It still can’t find the Imp.'),
    say(46.9, 51.4, CASEY, 'I’m the Slayer and I’m good, so this execution is a miss.'),
    tell(51.8, 53.9, 'It was.'),
    tell(54.8, 59.4, 'The Imp takes Ellis, the Investigator.'),
    say(60.3, 65.6, BLAIR, 'If Alex is a miss, the final four is two Minions, the Imp and one good player. Ghosts decide that one.'),
    tell(66, 70, 'So the dead start saving their votes. Indigo spends one; the others hold.'),
    tell(70.4, 73.4, 'Alex was a miss. Three executions, three innocents.'),
    say(74, 79.6, HARPER, 'At final four we let town execute Drew; I then kill once more for two alive and the win.'),
    tell(80.5, 85, 'Four are left alive: the Imp, both Minions, and Blair, the Mayor.'),
    say(85.3, 91.4, BLAIR, 'Alex was good and Gray is dead, so it’s her or me, and I’m the Mayor. … Ghosts, this is the one.'),
    say(95.6, 96.95, ALEX, 'This is the one.'),
    say(97.05, 98.35, BLAIR, 'This is the one.'),
    say(98.45, 99.75, CASEY, 'Spending my ghost vote here.'),
    say(101.2, 102.55, ELLIS, 'Spending it here.'),
    say(102.65, 103.95, FRANKIE, 'Spending it here.'),
    say(104.05, 105.4, GRAY, 'Spending it here.'),
    tell(107.6, 111.2, 'One living hand and five ghosts.'),
    tell(114.8, 120, 'The Demon is dead. Good wins.'),
  ];
  return { players, votes, deaths, chapters, captions, length: 130, revealIndigo: 38.8,
    id: { ALEX, BLAIR, CASEY, DREW, ELLIS, FRANKIE, GRAY, HARPER, INDIGO, JULES } };
})();

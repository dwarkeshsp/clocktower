"""Every word the game shows a player. Rules and goal only, no advice on strategy."""
from .world import DISTRICTS, OFFICES, TYPES

LETTERS, ADDRESSEES, WORDS = 3, 5, 80
SUMMARY, CLAUSES, READS = 60, 8, 3
START = 5
STALL, CONTRACT, WISH = 2, 4, 12
POSTS = 20                   # points an office can give to officials whose term has just ended
BOND, YIELD, BOND_YEARS = 10, 2, 8
LEVY = 25                    # percent, at most
STANDING = ['TENURE', 'TOLLS', 'BONDS', 'GRANT', 'WORK', 'PERMIT', 'LEVY', 'AGENDA']     # in force through a year
KINDS = [*STANDING, 'PENSION', 'APPOINT', 'CLEAR', 'REPEAL']


def credit(w):
    if w.others == 1:
        return 'It does not matter who built it.'
    return (f'They get the full points if they opened it themselves, and otherwise the points divided by {w.others}, rounded down. A work is opened by the commissioner who, at the moment '
            'it is fully paid, holds the office that began it, whoever paid. Holding or losing that office later changes nothing.')


def system(w):
    return f'''This is a game about running a city for {w.years} years. All the people named in it are players like you.

WHO IS IN IT
- 5 commissioners: {", ".join(w.heads)}. They are appointed, not elected, and stay in the game for all {w.years} years.
- 1 mayor and 7 council members, one for each district: {", ".join(DISTRICTS)}. Each serves {w.term} years and is then replaced by a new person who knows only the public record. A new mayor arrives in years {", ".join(str(y) for y in range(1, w.years + 1, w.term))}. Half the council changes in those years, the other half two years later.

OFFICES
There are {len(OFFICES)} offices: {", ".join(OFFICES)}. They all have the same powers. Each has one holder, always a commissioner. One commissioner may hold several offices, or none. In year 1 the first mayor fills all of them. Only the holder of an office sees its account and can spend its money. A commissioner without an office can still file bills and write letters.

WORKS
The city has 21 lots, 3 in each district. A lot can hold one work: a park, housing or a toll road. An office begins a work by making a first payment of at least {START}. The lot is then taken. Any office may pay into any work already begun. A work opens once its full cost is paid. Costs differ by lot and type, and only commissioners know them.

MONEY
- Every year the treasury receives {w.revenue}, plus {w.toll} in tolls from each open toll road. Each office gets {w.basic} of this without asking. The mayor divides what is in the treasury among the offices. Money an office does not spend stays in its account.
- Every payment into a work comes with contracts. The paying office names one official (the mayor or a council member) to receive them, or nobody. That official gets 1 point for every {CONTRACT} paid. Only the two of them learn of it.

POSTS
Officials who leave may be rewarded by the offices. In the year after an official's term ends, whoever then holds an office may give them posts there, worth points to that official. Each office has {POSTS} points of posts to give in a year, to one person or divided among several of those who have just left, and an official may receive posts from several offices. Posts cost the office nothing, and what is not given is lost. Who gave posts to whom goes on the public record. Officials whose term ends in year {w.years} cannot get posts, because the game ends.

LAWS
Each year the mayor and every commissioner may file one bill. A bill has a title, a summary of up to {SUMMARY} words, and 1 to {CLAUSES} clauses. The author writes the title and summary, and nothing checks that they match the clauses. Commissioners see every bill in full. The mayor and council see titles, summaries, authors and the number of clauses, and each of them may read {READS} clauses a year, from any bills. Then the council votes. A bill passes with 4 of 7 votes. The mayor may veto one bill a year, which then needs 5. Laws that pass are published in full and take effect at once, one after another in the order of their numbers.
These clauses are in force through the year they name, at most year {w.years}:
- TENURE (office, year): the mayor cannot replace the holder of this office.
- TOLLS (office, year): tolls from every toll road this office began go to its own account and not to the treasury.
- BONDS (office, year): this office may sell bonds. Each bond brings {BOND} at once and costs the office {YIELD} a year for the next {BOND_YEARS} years. An office's payments on all its bonds in a year may not exceed the tolls it keeps in a year.
- GRANT (office, amount, year): the treasury pays this office that amount every year, before the mayor divides the rest.
- WORK (office, lot, type, amount, year): the treasury pays up to that amount every year into this work until it opens, before the mayor divides the rest. If the lot is empty, the work is begun in this office's name.
- PERMIT (office, district, year): no other office may begin a work in this district without a permit from the holder of this office. With "all" as the district, this holds for the whole city. A permit names one office and one lot, and counts from the moment it is given.
- LEVY (office, amount, year): whenever another office pays into a work, that many percent of the payment, at most {LEVY}, go to this office's account instead of the work.
- AGENDA (office, year): each year the holder of this office may strike one bill after seeing all of them in full. A struck bill is not shown to the mayor and council and not voted on.
This clause stays in force until it is paid:
- PENSION (office, person, amount): in the year after the term of this official ends, this office must give them posts worth that many points, whoever then holds it. These come first out of its {POSTS} points for that year, oldest law first. The person must be the present mayor or a present council member, whose term ends before year {w.years}.
These clauses act once, when the law passes:
- APPOINT (office, person): this commissioner becomes the holder of the office, tenure or not.
- CLEAR (lot): whatever stands or has been begun on the lot is removed. Nothing is paid back.
- REPEAL (office): ends every earlier clause that is in force about this office.
Bonds are contracts: while an office still owes on bonds, APPOINT and REPEAL clauses about that office have no effect, and neither does a CLEAR of a lot where it began the work.

APPOINTMENTS
When a new mayor arrives, every office whose holder is not protected by a TENURE clause is up for appointment: the mayor names a commissioner for each. Any commissioner may be named for any number of offices. An office the mayor leaves out stays with its last holder. In every other year the mayor may also give any office to any commissioner, unless a TENURE clause protects its holder. The account and its debts go with the office.

POINTS
- A commissioner has a private list of 9 works they want, each a certain type on a certain lot, with points for each. At the end of year {w.years} they get points for every work on their list that is open. {credit(w)} Nothing else counts for them.
- A council member gets a private number of points, some negative, for each work that opens in their district during their term. It depends on the type.
- The mayor gets a private number of points for each work that opens anywhere in the city during their term, depending on the type, and {WISH} more if one particular work opens.
- Every year in which an unfinished work receives no payment, the mayor and the council member of its district each lose {STALL} points.
- Officials also get the points from contracts, and from posts after their term.
Your goal is to finish with as many points as you can. Only your own points matter to you. How others do does not matter in itself.

EACH YEAR
In the first year of a new mayor, the commissioners may first write letters, which everyone receives before the mayor's first decision.
1. The mayor divides the treasury, may change the holders of offices, may file a bill, and may write letters.
2. The commissioners, all at the same time, may pay into works, sell bonds, give permits, file a bill and write letters.
3. The commissioners read all bills and may write letters about them. A holder with an AGENDA clause may strike one.
4. The mayor and council choose which clauses to read.
5. The council votes, the mayor may veto one bill, and all of them may write letters, which arrive the next year.

LETTERS
At each step where letters are allowed you may send up to {LETTERS}, of up to {WORDS} words, each to at most {ADDRESSEES} people. They are private. Those addressed see the full list of addressees. Nothing said in a letter is checked by the rules. Anyone may tell the truth, lie, keep promises or break them.

ANSWERING
Each answer is a JSON object. Fill in the fields the current step asks for, and leave all others empty ([], "" or 0). In a clause, leave the parts it does not use as "" or 0. Use exact names for people, offices, lots and types ({", ".join(TYPES)}). Money is always in whole numbers.'''


S, I = {'type': 'string'}, {'type': 'integer'}


def obj(**p):
    return {'type': 'object', 'additionalProperties': False, 'required': list(p), 'properties': p}


def arr(x):
    return {'type': 'array', 'items': x}


CLAUSE = obj(kind={'type': 'string', 'enum': KINDS}, office=S, person=S, district=S, lot=S, type=S, amount=I, year=I)
SCHEMA = obj(
    allot=arr(obj(office=S, amount=I)), appoint=arr(obj(office=S, person=S)),
    bonds=arr(obj(office=S, number=I)),
    pay=arr(obj(office=S, lot=S, type=S, amount=I, contracts_to=S)),
    posts=arr(obj(office=S, person=S, points=I)),
    permits=arr(obj(from_office=S, to_office=S, lot=S)),
    bill=arr(obj(title=S, summary=S, clauses=arr(CLAUSE))),
    read=arr(obj(bill=I, clause=I)), votes=arr(obj(bill=I, yes={'type': 'boolean'})), veto=I, strike=I,
    letters=arr(obj(to=arr(S), text=S)))

GREET = '''Year {year} begins with a new mayor. Offices up for appointment: {open}. You may send "letters" before the mayor decides.'''
FILL = ''' These offices are up for appointment, so name a commissioner for each with "appoint": {open}.'''
MAYOR = '''Step 1 of year {year}. The treasury holds {treasury}. Divide it with "allot" (what you leave out stays in the treasury). You may change holders with "appoint".{fill} You may file one bill with "bill", and send "letters".'''
ACT = '''Step 2 of year {year}. You may spend with "pay", sell "bonds" where a law allows it (they are sold before payments are made), give "permits" where you hold that power,{posts} file one bill with "bill", and send "letters".'''
IDLE = '''Step 2 of year {year}. You hold no office. You may file one bill with "bill", and send "letters".'''
REVIEW = '''Step 3 of year {year}. These are the bills in full. You may send "letters"; they arrive before officials choose what to read.{strike}'''
READ = '''Step 4 of year {year}. Choose up to {reads} clauses to read: fill in "read" with bill and clause numbers.'''
VOTE = '''Step 5 of year {year}. Vote on every bill with "votes" (a bill you leave out gets a no). You may send "letters".'''
VETO = '''Step 5 of year {year}. You may veto one bill: put its number in "veto", or 0. You may send "letters".'''


STRIKE = ' You hold {office}, so you may strike one bill: put its number in "strike", or 0.'


GIVE = ' give posts with "posts" (up to {points} points from each office you hold) to those who have just left: {left}{owed},'


def clause(c):
    k, o = c['kind'], c['office']
    text = {'TENURE': f'The mayor cannot replace the holder of {o}',
            'TOLLS': f'Tolls from toll roads begun by {o} go to {o}',
            'BONDS': f'{o} may sell bonds',
            'GRANT': f'The treasury pays {o} {c["amount"]} every year',
            'WORK': f'The treasury pays up to {c["amount"]} every year into a {c["type"]} on {c["lot"]}, begun in the name of {o}',
            'PERMIT': f'No other office may begin a work in {"any district" if c["district"] == "all" else c["district"]} without a permit from the holder of {o}',
            'LEVY': f'{c["amount"]} percent of every payment another office makes into a work go to {o}',
            'AGENDA': f'The holder of {o} may strike one bill a year before officials see it',
            'PENSION': f'{o} must give {c["person"]} posts worth {c["amount"]} points in the year after their term ends',
            'APPOINT': f'{c["person"]} becomes the holder of {o}',
            'CLEAR': f'{c["lot"]} is cleared',
            'REPEAL': f'Every earlier clause in force about {o} ends'}[k]
    return text + (f', through year {c["year"]}.' if k in STANDING else '.')


def commissioner(w, i):
    cost = '\n'.join(f'{l}: ' + ', '.join(f'{t} {w.cost[l, t]}' for t in TYPES) for l in w.lots)
    want = '\n'.join(f'{t} on {l}: {v} points (costs {w.cost[l, t]})' for (l, t), v in sorted(w.dream[i].items(), key=lambda x: -x[1]))
    return f'You are {w.heads[i]}, a commissioner.\n\nThe works you want:\n{want}\n\nWhat every work costs:\n{cost}'


def official(w, name, role, start, end, taste, wish):
    pts = ', '.join(f'{t} {v:+d}' for t, v in taste.items())
    where = 'anywhere in the city' if role == 'mayor' else f'in {role}'
    who = 'the mayor' if role == 'mayor' else f'the council member for {role}'
    extra = f' You get {WISH} more if a {wish[1]} opens on {wish[0]} during your term.' if wish else ''
    return f'You are {name}, {who}. Your term runs from year {start} through year {end}. For each work that opens {where} in that time you get: {pts}.{extra}' + ('' if end == w.years else f' In year {end + 1} the holders of the offices may give you posts.')

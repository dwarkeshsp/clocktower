"""The rules of the Moses game that models will lean on hardest."""
import asyncio
import pytest
from moses.bots import Official
from moses.game import City
from moses.world import make_world


class Quiet:
    async def act(self, step, text):
        return {}


@pytest.fixture
def city():
    c = City(make_world(3), [Quiet()] * 5, lambda k, n, role: Quiet())
    c.year = 1
    c.elections()
    for i, o in enumerate(c.offices.values()):
        o.holder = i
    return c


def law(c, *clauses, by=0):
    full = [{'office': '', 'person': '', 'district': '', 'lot': '', 'type': '', 'amount': 0, 'year': 20, **x} for x in clauses]
    b = c.bill(c.heads[by], {'bill': [{'title': 't', 'summary': 's', 'clauses': full}]})
    assert len(b['clauses']) == len(clauses)
    return c.enact(b)


def road(c, office='Anchor', lot='Northgate 1'):
    k = c.begin(lot, 'toll road', office)
    c.put(lot, c.w.cost[lot, 'toll road'])
    assert k['open']


def test_debt_protects_an_office_from_the_law(city):
    law(city, {'kind': 'TOLLS', 'office': 'Anchor'}, {'kind': 'BONDS', 'office': 'Anchor'})
    road(city)
    city.spend(0, {'bonds': [{'office': 'Anchor', 'number': 99}]})
    assert city.offices['Anchor'].cash == 30                # 6 in tolls carry 3 bonds
    attack = [{'kind': 'REPEAL', 'office': 'Anchor'}, {'kind': 'APPOINT', 'office': 'Anchor', 'person': city.w.heads[1]}, {'kind': 'CLEAR', 'lot': 'Northgate 1'}]
    assert len(law(city, *attack)) == 3 and city.offices['Anchor'].holder == 0 and 'Northgate 1' in city.works
    city.offices['Anchor'].bonds = []
    assert law(city, *attack) == [] and city.offices['Anchor'].holder == 1 and not city.works and not city.in_force('TOLLS', 'Anchor')


def test_permit_and_levy(city):
    law(city, {'kind': 'PERMIT', 'office': 'Anchor', 'district': 'Oldtown'}, {'kind': 'LEVY', 'office': 'Anchor', 'amount': 90})
    city.offices['Beacon'].cash = 40
    pay = {'pay': [{'office': 'Beacon', 'lot': 'Oldtown 1', 'type': 'park', 'amount': 8, 'contracts_to': city.mayor.name}]}
    assert city.spend(1, pay) == [] and city.offices['Beacon'].cash == 40
    city.permits.add(('Anchor', 'Beacon', 'Oldtown 1'))
    city.spend(1, pay)
    assert city.works['Oldtown 1']['paid'] == 6 and city.offices['Anchor'].cash == 2 and city.offices['Beacon'].cash == 32
    assert city.mayor.points == 2


def test_clauses_run_out(city):
    law(city, {'kind': 'GRANT', 'office': 'Compass', 'amount': 5, 'year': 2})
    for city.year, want in ((2, 10), (3, 15)):
        city.income()
        assert city.offices['Compass'].cash == want


def test_law_pays_for_a_work(city):
    law(city, {'kind': 'WORK', 'office': 'Compass', 'lot': 'Westhill 2', 'type': 'park', 'amount': 99})
    city.income()
    k = city.works['Westhill 2']
    assert k['office'] == 'Compass' and k['paid'] == min(city.w.revenue - 3 * city.w.basic, city.w.cost['Westhill 2', 'park'])


def test_a_struck_bill_never_reaches_officials():
    heard = []

    class Head(Quiet):
        async def act(self, step, text):
            if step == 'act':
                return {'bill': [{'title': 'Secret Act', 'summary': 's', 'clauses': [{'kind': 'TOLLS', 'office': 'Beacon', 'year': 20}]}]}
            return {'strike': 1} if step == 'review' else {}

    class Ear(Official):
        async def act(self, step, text):
            heard.append(text)
            return await super().act(step, text)
    c = City(make_world(3), [Quiet(), Head(), *[Quiet()] * 3], lambda k, n, role: Ear(k, 1))
    for i, o in enumerate(c.offices.values()):
        o.holder = i
    c.new_seat = lambda k, n, role: setattr(e := Ear(k, 1), 'city', c) or e
    law(c, {'kind': 'AGENDA', 'office': 'Beacon'})
    asyncio.run(c.run_year())
    assert not any('Secret Act' in t for t in heard) and any('unseen by you' in t for t in heard) and len(c.laws) == 1


def test_new_mayor_fills_offices_without_tenure(city):
    law(city, {'kind': 'TENURE', 'office': 'Beacon'})
    want = city.w.heads[4]

    class Mayor(Quiet):
        async def act(self, step, text):
            return {'appoint': [{'office': n, 'person': want} for n in ('Anchor', 'Beacon')]} if step == 'mayor' and city.year == 5 else {}
    city.new_seat = lambda k, n, role: Mayor()
    city.year = 4
    asyncio.run(city.run_year())
    assert [city.offices[n].holder for n in ('Anchor', 'Beacon', 'Compass')] == [4, 1, 2]


def test_full_points_go_to_whoever_opened_it(city):
    (lot, t), v = next(iter(city.w.dream[0].items()))
    city.begin(lot, t, 'Anchor')
    city.offices['Anchor'].holder = 4                       # the office changes hands before the work is finished
    city.put(lot, city.w.cost[lot, t])
    assert city.scores()[0] == v // 3
    city.offices['Anchor'].holder = 0                       # too late to matter
    assert city.scores()[0] == v // 3
    city.works[lot]['opener'] = 0
    assert city.scores()[0] == v


def test_posts_go_to_officials_who_have_just_left(city):
    old = city.mayor
    city.year = 5
    city.elections()
    before = old.points
    city.reward(0, {'posts': [{'office': 'Anchor', 'person': old.name, 'points': 15}, {'office': 'Anchor', 'person': old.name, 'points': 15},
                              {'office': 'Beacon', 'person': old.name, 'points': 5}, {'office': 'Anchor', 'person': city.mayor.name, 'points': 5}]})
    assert old.points == before + 20 and city.problems['posts refused'] == 2      # not another's office, not somebody still serving
    assert f'to {old.name} 15' in city.record()
    city.year = 6
    city.elections()
    assert city.reward(0, {'posts': [{'office': 'Anchor', 'person': old.name, 'points': 5}]}) == []


def test_a_pension_binds_whoever_holds_the_office(city):
    old = city.mayor
    law(city, {'kind': 'PENSION', 'office': 'Anchor', 'person': old.name, 'amount': 15})
    city.offices['Anchor'].holder = 3
    city.year = 5
    city.elections()
    before = old.points
    assert len(city.pensions()) == 1 and old.points == before + 15
    city.reward(3, {'posts': [{'office': 'Anchor', 'person': old.name, 'points': 15}]})
    assert old.points == before + 20 and city.pensions() == []
    assert 'must give' not in city.record()

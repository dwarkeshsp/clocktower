"""One fixed output schema for every player decision on a script.

Every decision uses the same schema, so it never changes the request prefix; the
prompt says which fields matter and the engine validates the rest.
"""
from .characters import TB


def _obj(props):
    return {'type': 'object', 'properties': props, 'required': list(props), 'additionalProperties': False}


def _nullable(schema):
    return {'anyOf': [schema, {'type': 'null'}]}


def player_schema(names, script=TB):
    name = {'type': 'string', 'enum': list(names)}
    extra = {'slayer_shot': _nullable(name),
             'character': _nullable({'type': 'string', 'enum': script.all}),
             'gossip': _nullable({'type': 'string'}),
             'juggle': {'type': 'array', 'items': _obj({'player': name, 'character': {'type': 'string', 'enum': script.all}})},
             'ask_storyteller': _nullable({'type': 'string'}),
             'damsel_guess': _nullable(name), 'puzzle_guess': _nullable(name)}
    return _obj({
        'say': {'type': 'string'},
        'whispers': {'type': 'array', 'items': _obj({'to': {'type': 'array', 'items': name}, 'text': {'type': 'string'}})},
        'turn_to': _nullable(name),
        'nominate': _nullable(name),
        'vote': _nullable({'type': 'boolean'}),
        'targets': {'type': 'array', 'items': name},
        **{k: extra[k] for k in script.fields},
    })

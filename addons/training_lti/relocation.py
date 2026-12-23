"""Complete configuration of one registration, including disabled deployments."""

from . import protocol


def checked(login, redirects, targets, expected):
    require = protocol.require
    require(all(isinstance(v, str) and v for v in (login, redirects, targets)))
    callbacks = redirects.splitlines()
    protocol.urls(login, login, callbacks)
    result = {}
    for line in targets.splitlines():
        key, space, url = line.partition(" ")
        require(space and key not in result and key in expected)
        protocol.identifier(key)
        protocol.urls(login, url, callbacks)
        result[key] = url
    require(result.keys() == set(expected) and result)
    return result

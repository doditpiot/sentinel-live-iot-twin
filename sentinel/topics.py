"""MQTT topic matching.

Topics are slash-separated levels. A subscription filter can use `+` to match
exactly one level and `#` to match the rest of the tree (it has to be the last
level). `home/+/temperature` matches `home/kitchen/temperature` but not
`home/kitchen/door`; `home/#` matches `home` and everything under it.
"""


def topic_matches(filter_, topic):
    f = filter_.split("/")
    t = topic.split("/")
    for i, level in enumerate(f):
        if level == "#":
            return True  # matches the remainder, including zero levels
        if i >= len(t):
            return False
        if level == "+":
            continue
        if level != t[i]:
            return False
    return len(f) == len(t)


def valid_filter(filter_):
    levels = filter_.split("/")
    for i, level in enumerate(levels):
        if "#" in level and (level != "#" or i != len(levels) - 1):
            return False
        if "+" in level and level != "+":
            return False
    return len(filter_) > 0

"""MQTT 3.1.1 wire format.

This is the real packet format, not a stand-in: a fixed header (packet type plus
flags, then a variable-length "remaining length" field), followed by the bytes
that header describes. Strings are length-prefixed UTF-8. Everything here turns
Python values into exactly the bytes a real MQTT broker would put on the wire,
and back.

Only the subset the pipeline needs is implemented, but what's implemented is to
spec. The round-trip tests encode a packet, push it through a real socket, and
check it decodes back unchanged.
"""

from dataclasses import dataclass, field

# control packet types (the high nibble of the first byte)
CONNECT = 1
CONNACK = 2
PUBLISH = 3
PUBACK = 4
SUBSCRIBE = 8
SUBACK = 9
UNSUBSCRIBE = 10
UNSUBACK = 11
PINGREQ = 12
PINGRESP = 13
DISCONNECT = 14


@dataclass
class Packet:
    type: int
    client_id: str = None
    keepalive: int = 60
    return_code: int = 0
    session_present: bool = False
    topic: str = None
    payload: bytes = b""
    qos: int = 0
    retain: bool = False
    dup: bool = False
    packet_id: int = None
    topics: list = field(default_factory=list)  # subscribe: [(filter, qos)]; suback: [code]


# --- low-level helpers ---

def _remaining_length(n):
    out = bytearray()
    while True:
        byte = n % 128
        n //= 128
        if n:
            byte |= 0x80
        out.append(byte)
        if not n:
            return bytes(out)


def _str(s):
    b = s.encode("utf-8")
    return len(b).to_bytes(2, "big") + b


def _read_str(buf, i):
    length = int.from_bytes(buf[i:i + 2], "big")
    i += 2
    return buf[i:i + length].decode("utf-8"), i + length


def _frame(packet_type, flags, body):
    return bytes([(packet_type << 4) | flags]) + _remaining_length(len(body)) + body


# --- encoders ---

def encode_connect(client_id, keepalive=60):
    body = _str("MQTT") + bytes([4, 0x02]) + keepalive.to_bytes(2, "big") + _str(client_id)
    return _frame(CONNECT, 0, body)


def encode_connack(session_present=False, return_code=0):
    return _frame(CONNACK, 0, bytes([1 if session_present else 0, return_code]))


def encode_publish(topic, payload, qos=0, packet_id=None, retain=False, dup=False):
    flags = (dup << 3) | (qos << 1) | (1 if retain else 0)
    body = _str(topic)
    if qos > 0:
        body += packet_id.to_bytes(2, "big")
    body += payload
    return _frame(PUBLISH, flags, body)


def encode_puback(packet_id):
    return _frame(PUBACK, 0, packet_id.to_bytes(2, "big"))


def encode_subscribe(packet_id, filters):
    body = packet_id.to_bytes(2, "big")
    for f, qos in filters:
        body += _str(f) + bytes([qos])
    return _frame(SUBSCRIBE, 2, body)  # flags are 0b0010 by spec


def encode_suback(packet_id, return_codes):
    return _frame(SUBACK, 0, packet_id.to_bytes(2, "big") + bytes(return_codes))


def encode_unsuback(packet_id):
    return _frame(UNSUBACK, 0, packet_id.to_bytes(2, "big"))


def encode_pingreq():
    return _frame(PINGREQ, 0, b"")


def encode_pingresp():
    return _frame(PINGRESP, 0, b"")


def encode_disconnect():
    return _frame(DISCONNECT, 0, b"")


# --- decoding ---

def parse(packet_type, flags, body):
    p = Packet(type=packet_type)
    if packet_type == CONNECT:
        _, i = _read_str(body, 0)          # protocol name
        i += 1                              # protocol level
        i += 1                              # connect flags
        p.keepalive = int.from_bytes(body[i:i + 2], "big"); i += 2
        p.client_id, i = _read_str(body, i)
    elif packet_type == CONNACK:
        p.session_present = bool(body[0] & 1)
        p.return_code = body[1]
    elif packet_type == PUBLISH:
        p.dup = bool(flags & 0x08)
        p.qos = (flags >> 1) & 0x03
        p.retain = bool(flags & 0x01)
        p.topic, i = _read_str(body, 0)
        if p.qos > 0:
            p.packet_id = int.from_bytes(body[i:i + 2], "big"); i += 2
        p.payload = body[i:]
    elif packet_type in (PUBACK, UNSUBACK):
        p.packet_id = int.from_bytes(body[0:2], "big")
    elif packet_type == SUBSCRIBE:
        p.packet_id = int.from_bytes(body[0:2], "big"); i = 2
        while i < len(body):
            f, i = _read_str(body, i)
            p.topics.append((f, body[i])); i += 1
    elif packet_type == SUBACK:
        p.packet_id = int.from_bytes(body[0:2], "big")
        p.topics = list(body[2:])
    elif packet_type == UNSUBSCRIBE:
        p.packet_id = int.from_bytes(body[0:2], "big"); i = 2
        while i < len(body):
            f, i = _read_str(body, i)
            p.topics.append(f)
    # PINGREQ, PINGRESP, DISCONNECT have no body
    return p


def _recv_exact(sock, n):
    chunks = []
    have = 0
    while have < n:
        chunk = sock.recv(n - have)
        if not chunk:
            return None
        chunks.append(chunk)
        have += len(chunk)
    return b"".join(chunks)


def read_packet(sock):
    """Read one full MQTT packet from a socket. Returns None on clean close."""
    first = _recv_exact(sock, 1)
    if first is None:
        return None
    packet_type = first[0] >> 4
    flags = first[0] & 0x0F

    multiplier = 1
    remaining = 0
    while True:
        b = _recv_exact(sock, 1)
        if b is None:
            return None
        remaining += (b[0] & 0x7F) * multiplier
        if not (b[0] & 0x80):
            break
        multiplier *= 128

    body = b""
    if remaining:
        body = _recv_exact(sock, remaining)
        if body is None:
            return None
    return parse(packet_type, flags, body)

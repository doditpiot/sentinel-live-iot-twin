"""Create lightweight documentation figures for the project.

Author: HAMAILI Ahmed-Imad
"""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FIGURES = ROOT / "docs" / "figures"
SCREENSHOTS = ROOT / "docs" / "screenshots"

INK = "#1b2535"
SOFT = "#f3f6fb"
LINE = "#ccd6e5"
BLUE = "#4f63e0"
MQTT = "#2f6df6"
STOMP = "#ef4444"
SCORE = "#f0a000"
OK = "#16b170"


def font(size: int, bold: bool = False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def rounded(draw, box, fill, outline=LINE, radius=18, width=2):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def arrow(draw, start, end, color=LINE, width=4):
    draw.line([start, end], fill=color, width=width)
    x1, y1 = start
    x2, y2 = end
    direction = 1 if x2 >= x1 else -1
    draw.polygon([(x2, y2), (x2 - 14 * direction, y2 - 8), (x2 - 14 * direction, y2 + 8)], fill=color)


def save_architecture():
    img = Image.new("RGB", (1400, 760), "#eef2f8")
    d = ImageDraw.Draw(img)
    d.text((50, 42), "Sentinel IoT Twin - Runtime Architecture", fill=INK, font=font(34, True))
    d.text((50, 86), "Telemetry enters through MQTT, is scored by the gateway, and leaves as STOMP alerts.", fill="#526174", font=font(18))

    boxes = [
        ((70, 220, 300, 340), "Machines", "temperature / vibration", OK),
        ((380, 220, 610, 340), "MQTT Broker", "topic routing + wildcards", MQTT),
        ((675, 220, 955, 340), "Scoring Gateway", "Mahalanobis scoring", SCORE),
        ((1040, 220, 1270, 340), "STOMP Server", "alert destination", STOMP),
        ((710, 480, 950, 600), "Web Dashboard", "SSE + controls", BLUE),
    ]
    for box, title, subtitle, color in boxes:
        rounded(d, box, "#ffffff", outline=color)
        d.text((box[0] + 22, box[1] + 28), title, fill=INK, font=font(24, True))
        d.text((box[0] + 22, box[1] + 66), subtitle, fill="#617084", font=font(16))

    arrow(d, (300, 280), (380, 280), MQTT)
    d.text((318, 247), "MQTT PUBLISH", fill=MQTT, font=font(14, True))
    arrow(d, (610, 280), (675, 280), MQTT)
    d.text((620, 247), "SUBSCRIBE", fill=MQTT, font=font(14, True))
    arrow(d, (955, 280), (1040, 280), STOMP)
    d.text((965, 247), "STOMP SEND", fill=STOMP, font=font(14, True))
    arrow(d, (835, 340), (835, 480), BLUE)
    d.text((860, 408), "SSE stream", fill=BLUE, font=font(14, True))
    arrow(d, (835, 480), (835, 340), BLUE)
    d.text((520, 526), "fault injection / add device", fill=BLUE, font=font(14, True))

    FIGURES.mkdir(parents=True, exist_ok=True)
    img.save(FIGURES / "runtime-architecture.png")


def save_protocol_flow():
    img = Image.new("RGB", (1400, 820), "#f7f9fd")
    d = ImageDraw.Draw(img)
    d.text((54, 44), "Message Flow for One Reading", fill=INK, font=font(34, True))
    steps = [
        ("1", "Device samples sensors", "A machine creates a JSON reading with temperature and vibration."),
        ("2", "MQTT publish", "The reading is encoded as MQTT PUBLISH on factory/<id>/telemetry."),
        ("3", "Gateway subscription", "The gateway receives matching topics through factory/+/telemetry."),
        ("4", "Anomaly score", "The detector computes a Mahalanobis score against healthy training data."),
        ("5", "STOMP alert", "If the score is above threshold, the gateway sends /topic/alerts."),
        ("6", "Dashboard update", "The browser receives telemetry, trace entries and alerts through SSE."),
    ]
    y = 135
    for number, title, body in steps:
        d.ellipse((70, y, 118, y + 48), fill=BLUE if number not in ("2", "5") else (MQTT if number == "2" else STOMP))
        d.text((86, y + 9), number, fill="white", font=font(22, True))
        d.text((145, y - 3), title, fill=INK, font=font(24, True))
        d.text((145, y + 31), body, fill="#526174", font=font(17))
        if number != "6":
            d.line((94, y + 54, 94, y + 92), fill=LINE, width=4)
        y += 110
    img.save(FIGURES / "protocol-flow.png")


def save_dashboard_like_screens():
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    for name, alarm in [("dashboard-live.png", False), ("dashboard-fault-and-protocol-trace.png", True)]:
        img = Image.new("RGB", (1440, 960), "#eef2f8")
        d = ImageDraw.Draw(img)
        d.rectangle((0, 0, 1440, 66), fill="#ffffff", outline=LINE)
        d.rounded_rectangle((24, 15, 58, 49), radius=9, fill=BLUE)
        d.text((76, 16), "Sentinel IoT Twin", fill=INK, font=font(20, True))
        d.text((76, 40), "MQTT telemetry · Anomaly scoring · STOMP alerts", fill="#748296", font=font(12))
        d.text((1060, 22), "4 devices   1 alarms   7 alerts" if alarm else "4 devices   0 alarms   0 alerts", fill=INK, font=font(18, True))

        # Scene area
        d.rounded_rectangle((24, 90, 1010, 925), radius=24, fill="#f8fbff", outline=LINE)
        d.rounded_rectangle((48, 112, 390, 160), radius=14, fill="#ffffff", outline=LINE)
        d.text((68, 126), "Add device", fill="#526174", font=font(12, True))
        d.rounded_rectangle((160, 120, 224, 150), radius=8, fill="#f7f9fd", outline=LINE)
        d.text((174, 127), "m5", fill=INK, font=font(13))
        d.rounded_rectangle((236, 120, 374, 150), radius=8, fill=BLUE)
        d.text((255, 127), "Add to MQTT", fill="white", font=font(13, True))

        # Cables and gateway
        d.rounded_rectangle((465, 440, 640, 530), radius=18, fill=BLUE, outline="#3446b8")
        d.text((497, 470), "SCORING GATEWAY", fill="white", font=font(20, True))
        d.text((505, 499), "MQTT → SCORE → STOMP", fill="#cfd6ff", font=font(12, True))

        positions = [(170, 300), (350, 230), (725, 260), (805, 455)]
        for idx, (x, y) in enumerate(positions, start=1):
            d.line((x + 80, y + 80, 520, 480), fill="#c5cfdd", width=7)
            d.line((x + 80, y + 80, 520, 480), fill="#e5ebf4", width=2)
            is_bad = alarm and idx == 2
            color = "#f0b3ae" if is_bad else "#d7e1ef"
            outline = STOMP if is_bad else "#9fb0c6"
            d.rounded_rectangle((x, y, x + 150, y + 100), radius=16, fill=color, outline=outline, width=3)
            d.text((x + 24, y + 22), f"M-{idx:02d}", fill=INK, font=font(20, True))
            d.text((x + 24, y + 54), "ALARM" if is_bad else "OK", fill=STOMP if is_bad else OK, font=font(14, True))
            d.text((x + 24, y + 76), "score 41.8" if is_bad else "score 1.4", fill="#526174", font=font(12))

        # Side panel
        d.rounded_rectangle((1035, 90, 1414, 925), radius=20, fill="#ffffff", outline=LINE)
        d.text((1060, 116), "Live protocol path", fill=INK, font=font(18, True))
        labels = [("DEVICE", OK), ("MQTT", MQTT), ("SCORE", SCORE), ("STOMP", STOMP), ("OPERATOR", BLUE)]
        x = 1060
        for label, color in labels:
            d.rounded_rectangle((x, 156, x + 65, 184), radius=8, fill="#f2f5fa", outline=color)
            d.text((x + 9, 163), label, fill=color, font=font(10, True))
            x += 70
        d.text((1060, 220), "Anomaly scoring", fill=INK, font=font(18, True))
        d.rounded_rectangle((1060, 254, 1388, 266), radius=8, fill="#e5eaf3")
        d.rounded_rectangle((1060, 254, 1350 if alarm else 1120, 266), radius=8, fill=STOMP if alarm else OK)
        d.text((1060, 286), "Last score", fill="#617084", font=font(13))
        d.text((1300, 286), "41.8" if alarm else "1.4", fill=STOMP if alarm else INK, font=font(13, True))
        d.text((1060, 314), "Decision", fill="#617084", font=font(13))
        d.text((1300, 314), "anomaly" if alarm else "normal", fill=STOMP if alarm else OK, font=font(13, True))
        d.text((1060, 365), "Protocol trace", fill=INK, font=font(18, True))
        rows = [
            ("MQTT", "factory/m2/telemetry", MQTT),
            ("SCORE", "Mahalanobis score compared", SCORE),
            ("STOMP", "/topic/alerts", STOMP),
        ] if alarm else [
            ("MQTT", "factory/m1/telemetry", MQTT),
            ("SCORE", "healthy score below threshold", SCORE),
            ("MQTT", "factory/m3/telemetry", MQTT),
        ]
        y = 405
        for title, body, color in rows:
            d.rounded_rectangle((1060, y, 1390, y + 68), radius=12, fill="#f9fbfe", outline=LINE)
            d.rectangle((1060, y, 1065, y + 68), fill=color)
            d.text((1078, y + 10), title, fill=color, font=font(13, True))
            d.text((1078, y + 34), body, fill="#526174", font=font(13))
            y += 82
        d.text((1060, 690), "STOMP alerts", fill=INK, font=font(18, True))
        if alarm:
            d.rounded_rectangle((1060, 730, 1390, 805), radius=12, fill="#fff7f7", outline=LINE)
            d.text((1080, 748), "M-02", fill=INK, font=font(16, True))
            d.text((1080, 775), "64.2 °C · 0.88 g · score 41.8", fill=STOMP, font=font(13, True))
        else:
            d.text((1100, 745), "No alerts yet. Click a device to inject a fault.", fill="#8593a8", font=font(13))
        img.save(SCREENSHOTS / name)


if __name__ == "__main__":
    save_architecture()
    save_protocol_flow()
    print("Documentation figures created.")

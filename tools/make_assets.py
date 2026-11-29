#!/usr/bin/env python3
"""Regenerates the app sounds and the app icon. Needs Pillow:  pip install pillow

Run from anywhere:  python3 tools/make_assets.py
"""
import math
import pathlib
import struct
import wave

from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP = ROOT / 'ios/VerboteneWoerter'
RATE = 44100


def osc(kind, phase):
    x = phase % 1.0
    if kind == 'sine':
        return math.sin(2 * math.pi * x)
    if kind == 'square':
        return 1.0 if x < 0.5 else -1.0
    if kind == 'sawtooth':
        return 2 * x - 1
    return 4 * abs(x - 0.5) - 1  # triangle


def render(tones, gain=2.2):
    """tones: (frequency, duration, waveform, volume, start) with an exponential fade-out."""
    total = max(start + dur for _, dur, _, _, start in tones) + 0.05
    buf = [0.0] * int(total * RATE)
    for freq, dur, kind, vol, start in tones:
        first = int(start * RATE)
        for i in range(int(dur * RATE)):
            t = i / RATE
            buf[first + i] += osc(kind, freq * t) * vol * ((0.001 / vol) ** (t / dur))
    return [max(-1.0, min(1.0, x * gain)) for x in buf]


SOUNDS = {
    'ok': [(660, .12, 'sine', .25, 0), (990, .2, 'sine', .25, .1)],
    'skip': [(330, .1, 'triangle', .2, 0)],
    'buzz': [(140, .55, 'sawtooth', .35, 0), (147, .55, 'square', .2, 0)],
    'tick': [(880, .05, 'square', .1, 0)],
    'end': [(220, .25, 'square', .3, 0), (165, .7, 'square', .3, .25)],
    'win': [(523, .14, 'square', .2, 0), (659, .14, 'square', .2, .13), (784, .14, 'square', .2, .26), (1047, .5, 'square', .22, .39),
            (784, .9, 'triangle', .2, .95), (1047, .9, 'triangle', .2, .95), (1319, .9, 'triangle', .2, .95)],
}
for name, tones in SOUNDS.items():
    with wave.open(str(APP / 'Web' / (name + '.wav')), 'wb') as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(b''.join(struct.pack('<h', int(x * 32000)) for x in render(tones)))

# Icon: night violet ground, three rounded bars in the sunset gradient, the middle one struck out.
SIZE = 1024
NIGHT, STOPS = (22, 10, 44), [(255, 210, 63), (255, 138, 61), (255, 61, 139)]
gradient = Image.new('RGB', (SIZE, SIZE))
for x in range(SIZE):
    f = x / (SIZE - 1) * 2
    lo, hi, part = (STOPS[0], STOPS[1], f) if f < 1 else (STOPS[1], STOPS[2], f - 1)
    ImageDraw.Draw(gradient).line([(x, 0), (x, SIZE)], fill=tuple(round(lo[i] + (hi[i] - lo[i]) * part) for i in range(3)))
mask = Image.new('L', (SIZE, SIZE), 0)
bars = ImageDraw.Draw(mask)
for top, right in ((210, 874), (450, 700), (690, 560)):
    bars.rounded_rectangle([150, top, right, top + 130], radius=65, fill=255)
icon = Image.new('RGB', (SIZE, SIZE), NIGHT)
icon.paste(gradient, (0, 0), mask)
ImageDraw.Draw(icon).line([(110, 600), (760, 430)], fill=NIGHT, width=44)
icon.save(APP / 'Assets.xcassets/AppIcon.appiconset/icon.png')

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
    'heard': [(520, .1, 'triangle', .25, 0), (520, .1, 'triangle', .25, .16)],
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

# Icon: a prohibition sign, drawn at 4x and scaled down.
SIZE = 4096
# Ground: the sky of the app, from night violet down to the glow on the horizon.
STOPS = [(0.0, (22, 10, 44)), (0.45, (74, 22, 104)), (0.78, (255, 61, 139)), (1.0, (255, 138, 61))]
column = Image.new('RGB', (1, SIZE))
for y in range(SIZE):
    pos = y / (SIZE - 1)
    for (start, low), (end, high) in zip(STOPS, STOPS[1:]):
        if start <= pos <= end:
            part = (pos - start) / (end - start)
            column.putpixel((0, y), tuple(round(a + (b - a) * part) for a, b in zip(low, high)))
            break
icon = column.resize((SIZE, SIZE))
draw = ImageDraw.Draw(icon)
centre, radius, stroke = SIZE // 2, int(SIZE * 0.30), int(SIZE * 0.085)
draw.ellipse([centre - radius, centre - radius, centre + radius, centre + radius], outline='white', width=stroke)
reach = (radius - stroke / 2) / math.sqrt(2)
draw.line([centre - reach, centre - reach, centre + reach, centre + reach], fill='white', width=stroke)
icon.resize((1024, 1024), Image.LANCZOS).save(APP / 'Assets.xcassets/AppIcon.appiconset/icon.png')
print('sounds and icon written')

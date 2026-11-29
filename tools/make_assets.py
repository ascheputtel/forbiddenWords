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

# Icon: a censored document. Paper, three black bars and one line marked with the highlighter.
SIZE = 1024
PAPER, INK, MARK = (243, 240, 232), (11, 11, 11), (255, 230, 0)
icon = Image.new('RGB', (SIZE, SIZE), PAPER)
draw = ImageDraw.Draw(icon)
left, bar = 150, 124
for top, right, colour in ((170, 874, INK), (350, 700, INK), (530, 874, MARK), (710, 560, INK)):
    draw.rectangle([left, top, right, top + bar], fill=colour)
draw.rectangle([left, 530, 874, 530 + bar], outline=INK, width=14)
icon.save(APP / 'Assets.xcassets/AppIcon.appiconset/icon.png')

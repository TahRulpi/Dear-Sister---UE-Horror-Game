"""Makes every sound for Dear Sister into SourceArt/Audio (32 kHz mono WAV). Pure Python, no packages.

    python make_audio.py            all sounds
    python make_audio.py V_         only names starting with V_ (voices), A_ (ambience/effects) ...

Effects and ambience are synthesized. Voice lines are spoken by Windows text-to-speech (System.Speech) and then
processed (whisper / phone / tape / room), so they are placeholders: record real voices with the same file names
and the game picks them up after a re-import.
"""
import array
import base64
import math
import os
import random
import subprocess
import sys
import wave

SR = 32000
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "Audio")
TMP = os.path.join(HERE, "_tts")
rng = random.Random(1987)


# ------------------------------------------------------------------ basics
def silence(sec):
    return [0.0] * int(sec * SR)


def noise(n):
    return [rng.uniform(-1.0, 1.0) for _ in range(n)]


def mix(*parts):
    n = max(len(p) for p, _ in parts)
    out = [0.0] * n
    for p, gain in parts:
        for i, v in enumerate(p):
            out[i] += v * gain
    return out


def place(dst, src, at, gain=1.0):
    i0 = int(at * SR)
    if len(dst) < i0 + len(src):
        dst.extend([0.0] * (i0 + len(src) - len(dst)))
    for i, v in enumerate(src):
        dst[i0 + i] += v * gain
    return dst


def scale(x, g):
    return [v * g for v in x]


def normalize(x, peak=0.89):
    m = max(1e-9, max(abs(v) for v in x))
    return scale(x, peak / m)


def fade(x, fin=0.01, fout=0.05):
    a, b = int(fin * SR), int(fout * SR)
    x = list(x)
    for i in range(min(a, len(x))):
        x[i] *= i / a
    for i in range(min(b, len(x))):
        x[-1 - i] *= i / b
    return x


def decay_env(n, t60):
    k = math.log(1000.0) / (t60 * SR)
    return [math.exp(-k * i) for i in range(n)]


def sine(freq, sec, phase=0.0):
    w = 2 * math.pi * freq / SR
    return [math.sin(phase + w * i) for i in range(int(sec * SR))]


def soft_clip(x, drive=2.0):
    t = math.tanh(drive)
    return [math.tanh(v * drive) / t for v in x]


# ------------------------------------------------------------------ filters
def biquad(x, kind, f, q=0.707, gain_db=0.0):
    w = 2 * math.pi * f / SR
    cw, sw = math.cos(w), math.sin(w)
    al = sw / (2 * q)
    A = 10 ** (gain_db / 40)
    if kind == "lp":
        b0, b1, b2, a0, a1, a2 = (1 - cw) / 2, 1 - cw, (1 - cw) / 2, 1 + al, -2 * cw, 1 - al
    elif kind == "hp":
        b0, b1, b2, a0, a1, a2 = (1 + cw) / 2, -(1 + cw), (1 + cw) / 2, 1 + al, -2 * cw, 1 - al
    elif kind == "bp":
        b0, b1, b2, a0, a1, a2 = al, 0.0, -al, 1 + al, -2 * cw, 1 - al
    elif kind == "peak":
        b0, b1, b2, a0, a1, a2 = 1 + al * A, -2 * cw, 1 - al * A, 1 + al / A, -2 * cw, 1 - al / A
    else:
        raise ValueError(kind)
    b0, b1, b2, a1, a2 = b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0
    y = [0.0] * len(x)
    x1 = x2 = y1 = y2 = 0.0
    for i, v in enumerate(x):
        o = b0 * v + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1, y2, y1 = x1, v, y1, o
        y[i] = o
    return y


def lowpass1(x, f):
    a = 1 - math.exp(-2 * math.pi * f / SR)
    y, s = [0.0] * len(x), 0.0
    for i, v in enumerate(x):
        s += a * (v - s)
        y[i] = s
    return y


def brown(n, f=200.0):
    return normalize(lowpass1(noise(n), f), 1.0)


def reverb(x, wet=0.35, size=1.0, damp=0.3, tail=1.5):
    """Small Schroeder reverb: four damped combs into two allpasses."""
    x = list(x) + [0.0] * int(tail * SR)
    combs = [int(d * size * SR / 44100) for d in (1557, 1617, 1491, 1422)]
    out = [0.0] * len(x)
    for d in combs:
        buf, idx, filt = [0.0] * d, 0, 0.0
        for i, v in enumerate(x):
            o = buf[idx]
            filt = o * (1 - damp) + filt * damp
            buf[idx] = v + filt * 0.82
            idx = (idx + 1) % d
            out[i] += o * 0.25
    for d in (int(225 * SR / 44100), int(556 * SR / 44100)):
        buf, idx = [0.0] * d, 0
        for i, v in enumerate(out):
            b = buf[idx]
            o = -v + b
            buf[idx] = v + b * 0.5
            idx = (idx + 1) % d
            out[i] = o
    return [d * (1 - wet) + w * wet for d, w in zip(x, out)]


def resample(x, ratio):
    """ratio > 1 = slower and lower."""
    n = int(len(x) * ratio)
    out = [0.0] * n
    for i in range(n):
        p = i / ratio
        j = int(p)
        f = p - j
        a = x[j] if j < len(x) else 0.0
        b = x[j + 1] if j + 1 < len(x) else 0.0
        out[i] = a + (b - a) * f
    return out


def loopable(x, xfade=1.5):
    """Crossfade the tail into the head so the file loops without a click."""
    n = int(xfade * SR)
    head, body, tail = x[:n], x[n:-n], x[-n:]
    joined = [t * (1 - i / n) + h * (i / n) for i, (h, t) in enumerate(zip(head, tail))]
    return body + joined


# ------------------------------------------------------------------ voice processing
def lpc(frame, order):
    r = [sum(frame[i] * frame[i + k] for i in range(len(frame) - k)) for k in range(order + 1)]
    if r[0] <= 1e-9:
        return [0.0] * order, 0.0
    a, err = [0.0] * (order + 1), r[0]
    a[0] = 1.0
    for i in range(1, order + 1):
        acc = r[i] + sum(a[j] * r[i - j] for j in range(1, i))
        k = -acc / err
        new = a[:]
        for j in range(1, i):
            new[j] = a[j] + k * a[i - j]
        new[i] = k
        a = new
        err *= (1 - k * k)
        if err <= 1e-12:
            break
    return a[1:], max(err, 0.0)


def whisper(x, order=18, hop=256, breath=0.0):
    """Keep the voice's formants, replace the voiced buzz with noise: a real whisper, and the TTS robot goes away."""
    pre = [x[0]] + [x[i] - 0.94 * x[i - 1] for i in range(1, len(x))]
    win = [0.5 - 0.5 * math.cos(2 * math.pi * i / (2 * hop - 1)) for i in range(2 * hop)]
    out, mem = [0.0] * len(x), [0.0] * order
    for start in range(0, len(x), hop):
        seg = pre[max(0, start - hop // 2): start - hop // 2 + 2 * hop]
        seg = [s * w for s, w in zip(seg, win)]
        if len(seg) < order + 2:
            continue
        a, err = lpc(seg, order)
        g = math.sqrt(err / len(seg)) * 1.6
        for i in range(start, min(start + hop, len(x))):
            e = rng.gauss(0.0, 1.0) * g
            y = e - sum(a[k] * mem[k] for k in range(order))
            mem = [y] + mem[:-1]
            out[i] = y
    y, s = [0.0] * len(out), 0.0  # de-emphasis
    for i, v in enumerate(out):
        s = v + 0.94 * s
        y[i] = s
    y = biquad(y, "hp", 180)
    if breath:
        y = mix((y, 1.0), (biquad(noise(len(y)), "bp", 1800, 0.6), breath * 0.02))
    return normalize(y, 0.8)


def phone(x, static=0.04):
    y = biquad(biquad(x, "hp", 320, 0.8), "lp", 3300, 0.8)
    y = biquad(y, "peak", 1500, 1.2, 4.0)
    y = soft_clip(normalize(y, 0.9), 2.2)
    crackle = [rng.uniform(-1, 1) if rng.random() < 0.002 else 0.0 for _ in y]
    hiss = biquad(noise(len(y)), "bp", 2200, 0.5)
    return normalize(mix((y, 1.0), (hiss, static), (crackle, 0.3)), 0.8)


def tape(x):
    n, out = len(x), []
    for i in range(int(n * 1.0)):
        wow = 1.0 + 0.004 * math.sin(2 * math.pi * 0.55 * i / SR) + 0.0015 * math.sin(2 * math.pi * 6.1 * i / SR)
        p = i * wow
        j = int(p)
        out.append(x[j] if j < n else 0.0)
    y = biquad(biquad(out, "hp", 160), "lp", 5200)
    hiss = biquad(noise(len(y)), "hp", 3000)
    hum = [0.02 * math.sin(2 * math.pi * 50 * i / SR) for i in range(len(y))]
    return normalize(mix((soft_clip(normalize(y), 1.4), 1.0), (hiss, 0.035), (hum, 1.0)), 0.8)


# ------------------------------------------------------------------ text to speech
TTS_PS = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(32000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$s.SetOutputToWaveFile('{out}', $fmt)
$s.SpeakSsml('{ssml}')
$s.Dispose()
"""


def speak(name, voice, text, rate="slow", pitch="default"):
    os.makedirs(TMP, exist_ok=True)
    out = os.path.join(TMP, name + ".wav")
    ssml = ('<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="en-US">'
            '<voice name="{v}"><prosody rate="{r}" pitch="{p}">{t}</prosody></voice></speak>').format(
        v=voice, r=rate, p=pitch, t=text)
    ps = TTS_PS.format(out=out.replace("'", "''"), ssml=ssml.replace("'", "''"))
    enc = base64.b64encode(ps.encode("utf-16-le")).decode("ascii")
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", enc], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return read(out)


def read(path):
    with wave.open(path, "rb") as w:
        assert w.getsampwidth() == 2 and w.getnchannels() == 1, path
        sr = w.getframerate()
        data = array.array("h", w.readframes(w.getnframes()))
    x = [v / 32768.0 for v in data]
    return resample(x, SR / sr) if sr != SR else x


def trim(x, thresh=0.01):
    idx = [i for i, v in enumerate(x) if abs(v) > thresh]
    return x[max(0, idx[0] - 800): idx[-1] + 1600] if idx else x


# ------------------------------------------------------------------ sounds
def house_drone():
    n = int(46 * SR)
    lfo = [0.6 + 0.4 * math.sin(2 * math.pi * 0.05 * i / SR) for i in range(n)]
    tones = mix((sine(38.0, 46), 0.5), (sine(38.6, 46), 0.45), (sine(57.2, 46), 0.25), (sine(76.9, 46), 0.08))
    rumble = brown(n, 90)
    wind = biquad(noise(n), "bp", 420, 0.9)
    swell = [0.5 + 0.5 * math.sin(2 * math.pi * 0.031 * i / SR + 1.0) for i in range(n)]
    x = [t * l * 0.5 + r * 0.35 + w * s * s * 0.05 for t, l, r, w, s in zip(tones, lfo, rumble, wind, swell)]
    return normalize(loopable(x, 3.0), 0.7)


def creak(sec=1.1, f0=210, spread=1.6, seed=0):
    """Stick-slip friction: a buzzy pulse train whose pitch wanders, through wooden resonances."""
    r = random.Random(seed)
    n = int(sec * SR)
    out, ph, f = [0.0] * n, 0.0, f0
    target = f0 * spread
    for i in range(n):
        t = i / n
        f += (f0 + (target - f0) * math.sin(math.pi * t) - f) * 0.002 + r.uniform(-3, 3)
        ph += f / SR
        if ph >= 1.0:
            ph -= 1.0
        amp = math.sin(math.pi * t) ** 0.7 * (0.6 + 0.4 * r.random())
        out[i] = (1.0 - 2 * ph) * amp
    y = mix((biquad(out, "bp", 900, 2.5), 1.0), (biquad(out, "bp", 2300, 3.0), 0.6), (biquad(out, "bp", 450, 2.0), 0.7))
    return normalize(fade(reverb(y, 0.18, 0.7, tail=0.6), 0.02, 0.2), 0.7)


def thump(f=68, sec=0.5, click=0.25):
    n = int(sec * SR)
    body = [math.sin(2 * math.pi * f * (1 + 0.6 * math.exp(-i / (0.01 * SR))) * i / SR) for i in range(n)]
    e = decay_env(n, sec * 0.6)
    hit = biquad(noise(n), "lp", 900)
    he = decay_env(n, 0.05)
    return [b * a + h * c * click for b, a, h, c in zip(body, e, hit, he)]


def footstep(seed):
    r = random.Random(seed)
    x = thump(r.uniform(58, 72), 0.45, 0.4)
    board = creak(0.22, r.uniform(300, 420), 1.2, seed + 50)
    x = place(x, scale(board, 0.18), 0.03)
    return normalize(fade(reverb(x, 0.2, 0.8, tail=0.4), 0.0, 0.1), 0.85)


def door_shut():
    x = thump(55, 0.7, 0.8)
    rattle = biquad(noise(int(0.25 * SR)), "bp", 2600, 4.0)
    x = place(x, [v * e for v, e in zip(rattle, decay_env(len(rattle), 0.15))], 0.01, 0.4)
    return normalize(reverb(x, 0.3, 1.0, tail=1.0), 0.9)


def lock_click():
    def tick(f):
        n = int(0.06 * SR)
        return [math.sin(2 * math.pi * f * i / SR) * e + rng.uniform(-1, 1) * e * 0.4 for i, e in enumerate(decay_env(n, 0.03))]
    x = silence(0.5)
    place(x, tick(3200), 0.05)
    place(x, tick(2500), 0.22, 0.8)
    place(x, scale(thump(120, 0.15, 0.6), 0.3), 0.23)
    return normalize(reverb(x, 0.2, 0.6, tail=0.4), 0.8)


def light_pop():
    n = int(0.9 * SR)
    pop = [rng.uniform(-1, 1) * e for e in decay_env(int(0.08 * SR), 0.04)]
    fizz = [rng.uniform(-1, 1) * (0.3 if rng.random() < 0.3 else 0.0) * e for e in decay_env(n, 0.6)]
    x = place(biquad(fizz, "hp", 3000), pop, 0.0, 1.2)
    return normalize(reverb(x, 0.25, 0.8, tail=0.5), 0.8)


def heartbeat():
    period = 60.0 / 72
    x = silence(period * 4)
    for k in range(4):
        place(x, thump(48, 0.25, 0.05), k * period)
        place(x, scale(thump(44, 0.22, 0.03), 0.7), k * period + 0.28)
    return normalize(biquad(x, "lp", 160), 0.9)


def stinger():
    n = int(3.5 * SR)
    freqs = (110, 116.5, 155.6, 233.1, 246.9, 329.6)
    tone = [0.0] * n
    for f in freqs:
        s = sine(f, 3.5, rng.uniform(0, 6))
        saw = [((i * f / SR) % 1.0) * 2 - 1 for i in range(n)]
        for i in range(n):
            tone[i] += s[i] * 0.5 + saw[i] * 0.15
    e = [min(1.0, i / (0.015 * SR)) * math.exp(-i / (1.4 * SR)) for i in range(n)]
    hit = [rng.uniform(-1, 1) * math.exp(-i / (0.08 * SR)) for i in range(n)]
    x = [t * a * 0.25 + h * 0.8 for t, a, h in zip(biquad(tone, "lp", 2500), e, biquad(hit, "lp", 1500))]
    x = place(x, scale(thump(40, 1.5, 0.3), 0.9), 0.0)
    return normalize(reverb(x, 0.4, 1.3, tail=2.0), 0.95)


def caught():
    n = int(2.2 * SR)
    burst = [rng.uniform(-1, 1) * math.exp(-i / (0.5 * SR)) for i in range(n)]
    tone = [math.sin(2 * math.pi * 61 * i / SR) * math.exp(-i / (0.9 * SR)) for i in range(n)]
    x = soft_clip(mix((biquad(burst, "lp", 3000), 0.8), (tone, 1.0), (thump(35, 1.8, 0.8), 1.0)), 3.0)
    return normalize(reverb(x, 0.35, 1.2, tail=1.5), 0.95)


def phone_ring():
    """Classic double ring, twice: 400+450 Hz, 0.4 on / 0.2 off / 0.4 on / 2.0 off."""
    x = silence(6.0)
    for start in (0.0, 3.0):
        for on in (0.0, 0.6):
            n = int(0.4 * SR)
            b = [(math.sin(2 * math.pi * 400 * i / SR) + math.sin(2 * math.pi * 450 * i / SR)) * 0.5 for i in range(n)]
            b = fade(soft_clip(b, 1.5), 0.005, 0.02)
            place(x, b, start + on)
    return normalize(reverb(biquad(x, "bp", 1200, 0.7), 0.15, 0.6, tail=0.4), 0.8)


def phone_buzz():
    n = int(1.4 * SR)
    x = [math.sin(2 * math.pi * 165 * i / SR) * (1.0 if (i / SR) % 0.35 < 0.25 else 0.0) for i in range(n)]
    rattle = [v * (1 + 0.5 * rng.uniform(-1, 1)) for v in x]
    return normalize(fade(biquad(rattle, "lp", 1200), 0.01, 0.05), 0.8)


def phone_click():
    x = silence(0.6)
    place(x, [rng.uniform(-1, 1) * e for e in decay_env(int(0.03 * SR), 0.015)], 0.02)
    place(x, scale(biquad(noise(int(0.5 * SR)), "bp", 1800, 0.6), 0.08), 0.05)
    return normalize(phone(x, 0.0), 0.7)


def breath():
    n = int(4.4 * SR)
    x = [0.0] * n
    for start, length, f in ((0.0, 1.5, 700), (1.7, 2.2, 520)):  # in, out
        m = int(length * SR)
        seg = biquad(noise(m), "bp", f, 0.8)
        seg = [v * math.sin(math.pi * i / m) ** 1.5 for i, v in enumerate(seg)]
        place(x, seg, start)
    return normalize(loopable(biquad(x, "lp", 2400) + silence(0.4), 0.4), 0.6)


def house_creak(seed):
    r = random.Random(seed)
    x = creak(r.uniform(0.8, 1.8), r.uniform(150, 260), r.uniform(1.3, 2.0), seed)
    return normalize(reverb(x, 0.45, 1.4, tail=1.4), 0.7)


# ------------------------------------------------------------------ voice lines (from the story)
MAYA, MAN = "Microsoft Zira Desktop", "Microsoft David Desktop"
LINES = {
    # Chapter 1: the phone call
    "V_Call_Maya": (MAYA, 'Lena... <break time="700ms"/> please... <break time="500ms"/> you have to save your sister.', "phone_whisper"),
    "V_Call_Stranger": (MAN, "Don't come here. <break time=\"450ms\"/> She's not alone.", "phone_deep"),
    # Chapter 2: the whisper in the hall
    "V_Maya_FinallyHere": (MAYA, 'Lena... <break time="600ms"/> you\'re finally here.', "whisper"),
    # Chapter 3: one of Maya's old voice recordings (placeholder wording: the story doesn't give it)
    "V_Maya_Recording1": (MAYA, 'If anyone finds this... <break time="600ms"/> he\'s getting worse. <break time="500ms"/> '
                                'Last night he locked me in the cellar again. <break time="700ms"/> '
                                'He says if I ever try to leave... <break time="400ms"/> no one will ever find me.', "tape"),
    # Chapter 5: Maya's final recording
    "V_Maya_FinalRecording": (MAYA, 'Lena, <break time="300ms"/> if you\'re hearing this, <break time="250ms"/> I\'m sorry. '
                                    '<break time="700ms"/> I wanted to see you one last time. <break time="900ms"/> '
                                    'Please... <break time="300ms"/> don\'t let him hurt anyone else.', "tape"),
    # Ending: The Last Goodbye
    "V_Maya_ThankYou": (MAYA, 'Thank you, little sister. <break time="700ms"/> You can go home now.', "whisper_room"),
    "V_Maya_LoveYou": (MAYA, "I love you, <break time=\"300ms\"/> little sister.", "phone_whisper"),
}


def voice(name):
    who, text, style = LINES[name]
    x = trim(speak(name, who, text, rate="slow", pitch="low" if who == MAN else "default"))
    if style == "whisper":
        y = reverb(whisper(x, breath=1.0), 0.35, 1.2, tail=1.6)
    elif style == "whisper_room":
        y = reverb(whisper(x, breath=1.0), 0.5, 1.6, tail=2.5)
    elif style == "phone_whisper":
        w = whisper(x, breath=0.5)
        y = phone(mix((w, 0.75), (normalize(x, 0.8), 0.3)), 0.05)
    elif style == "phone_deep":
        y = phone(resample(x, 1.18), 0.06)  # slower and lower than the TTS voice
    elif style == "tape":
        y = tape(mix((normalize(x, 0.8), 0.7), (whisper(x), 0.35)))
    else:
        y = x
    return normalize(fade(silence(0.25) + y + silence(0.3), 0.02, 0.3), 0.85)


SOUNDS = {
    "A_Amb_HouseDrone": house_drone,
    "A_Heartbeat": heartbeat,
    "A_Husband_Breath": breath,
    "A_Stinger_Chase": stinger,
    "A_Caught": caught,
    "A_Door_Creak_01": lambda: creak(1.0, 200, 1.7, 11),
    "A_Door_Creak_02": lambda: creak(1.3, 170, 2.1, 12),
    "A_Door_Creak_03": lambda: creak(0.8, 240, 1.4, 13),
    "A_Door_Shut": door_shut,
    "A_Lock_Click": lock_click,
    "A_Light_Pop": light_pop,
    "A_Phone_Ring": phone_ring,
    "A_Phone_Buzz": phone_buzz,
    "A_Phone_Click": phone_click,
}
for k in range(4):
    SOUNDS["A_Step_Husband_0{}".format(k + 1)] = (lambda s: lambda: footstep(s))(100 + k)
for k in range(5):
    SOUNDS["A_House_Creak_0{}".format(k + 1)] = (lambda s: lambda: house_creak(s))(200 + k)
for k in LINES:
    SOUNDS[k] = (lambda name: lambda: voice(name))(k)


def write(name, x):
    os.makedirs(OUT, exist_ok=True)
    data = array.array("h", (int(max(-1.0, min(1.0, v)) * 32767) for v in x))
    with wave.open(os.path.join(OUT, name + ".wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    return len(x) / SR


if __name__ == "__main__":
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    for name, make in SOUNDS.items():
        if name.startswith(only):
            print("{:28s} {:6.2f} s".format(name, write(name, make())), flush=True)

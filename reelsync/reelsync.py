#!/usr/bin/env python3
"""reelsync – ersetzt den Ton eines Handyvideos durch die passende Ableton-Aufnahme
und schneidet das Video auf den Teil, in dem Musik läuft.

  python3 reelsync.py VIDEO AUDIO [OUT.mp4]   einmalig am Rechner
  python3 reelsync.py serve AUDIO_ORDNER      Handy-Modus: Video hochladen, fertiges Video kommt zurück
                                              (neueste Audiodatei im Ordner oder eine auf der Seite gewählte)
"""
import html
import json
import re
import shutil
import socket
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import numpy as np

SR = 8000  # alignment resolution 1/8000 s, far below one video frame
# shortcut: synthetic tests gave 50+ for a match and 5-6 for a miss, but the first real take
# (phone in the room, 2 min) only scored 16; lower this if the right file ever gets refused
MIN_SCORE = 8
QUIET_DB = -45  # "silence" = this far below the loudest moment of the master; shortcut: untuned, as MIN_SCORE
PRE, POST = 0.2, 0.5  # seconds kept before the music starts and after it has died away
PEAK_DB = -1  # highest true peak the finished file may have, so that a platform's re-encode does not clip
PORT = 8765
AUDIO_EXT = {".wav", ".aif", ".aiff", ".flac", ".mp3", ".m4a"}


def run(*cmd):
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode:
        raise RuntimeError(p.stderr.decode(errors="replace").strip() or f"{cmd[0]} fehlgeschlagen")
    return p.stdout


def load(path):
    """Audio of any media file as mono float32 at SR, starting at container time 0."""
    raw = run("ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(SR),
              "-af", "aresample=async=1:first_pts=0", "-f", "f32le", "-")
    return np.frombuffer(raw, np.float32)


def find_offset(cam, master):
    """(seconds into master where the video starts, score). Negative: master starts after the video."""
    # diff = cheap high-pass: bass alone gives a broad peak that can land a cycle off
    cam, master = np.diff(cam), np.diff(master)
    n = 1 << (len(cam) + len(master)).bit_length()
    corr = np.fft.irfft(np.fft.rfft(master, n) * np.conj(np.fft.rfft(cam, n)), n)
    valid = np.r_[corr[:len(master)], corr[n - len(cam) + 1:]]  # the rest is zero padding
    lag = int(np.argmax(corr))
    score = (corr[lag] - valid.mean()) / valid.std()
    if lag >= len(master):
        lag -= n
    return lag / SR, score


def music_span(master):
    """(start, end) in seconds of the part of master that is not silence."""
    win = SR // 20
    rms = np.sqrt((master[:len(master) // win * win].reshape(-1, win) ** 2).mean(axis=1))
    loud = np.flatnonzero(rms > rms.max() * 10 ** (QUIET_DB / 20))
    return loud[0] * win / SR, (loud[-1] + 1) * win / SR


def true_peak(path):
    """True peak in dBFS of a file's audio as a decoder puts it out; lossy audio can exceed 0."""
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn",
                        "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True)
    found = re.findall(r"Peak:\s+(\S+) dBFS", p.stderr.decode(errors="replace"))
    if not found:
        raise RuntimeError(f"Pegel von {Path(path).name} nicht messbar")
    return float(found[-1])


def aac_encoder():
    """Apple's AAC encoder where ffmpeg has it (macOS) – the one iMovie uses – else ffmpeg's own."""
    return "aac_at" if b" aac_at " in run("ffmpeg", "-v", "error", "-encoders") else "aac"


def sync(video, master, out):
    """Writes out; returns offset, score, cut and end (kept part in video time), encoder, peak and gain."""
    cam, mas = load(video), load(master)
    if min(len(cam), len(mas)) < SR:
        raise RuntimeError("Video oder Audiodatei hat keinen (ausreichend langen) Ton")
    offset, score = find_offset(cam, mas)
    if not score >= MIN_SCORE:  # also catches nan from a silent file
        raise RuntimeError(f"{Path(master).name} passt nicht zum Video (Score {score:.1f}, nötig {MIN_SCORE})")
    info = json.loads(run("ffprobe", "-v", "error", "-select_streams", "v:0",
                          "-show_entries", "stream=codec_name:format=duration", "-of", "json", str(video)))
    start, end = music_span(mas)
    cut = max(0.0, start - PRE - offset)
    end = min(float(info["format"]["duration"]), end + POST - offset)
    pos = offset + cut  # the moment in the master that belongs to the first kept frame
    if pos >= 0:
        audio_in, af = ["-ss", f"{pos:.4f}", "-i", str(master)], "apad"
    else:
        audio_in, af = ["-i", str(master)], f"adelay={round(-pos * 1000)}:all=1,apad"
    # iPhone/QuickTime only play HEVC in mp4 with the hvc1 tag
    tag = ["-tag:v", "hvc1"] if info["streams"][0]["codec_name"] == "hevc" else []
    # video is copied untouched, so quality and portrait rotation stay as recorded
    # shortcut: the cut is frame-exact only in players that honour mp4 edit lists (Apple's do);
    # if one shows extra frames and drifts at the start, snap cut to the previous keyframe instead
    encoder = aac_encoder()

    def mux(gain):
        # Always 48 kHz, the rate video uses and iMovie writes. A 192 kHz export otherwise ends up as
        # 96 kHz AAC (ffmpeg's encoder) or is refused (Apple's), and a 96 kHz upload crackled on Instagram.
        run("ffmpeg", "-v", "error", "-y", "-ss", f"{cut:.4f}", "-i", str(video), *audio_in,
            "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", *tag,
            "-c:a", encoder, "-ar", "48000", "-b:a", "320k", "-af", f"volume={gain:.2f}dB,{af}",
            "-t", f"{end - cut:.4f}", "-movflags", "+faststart", str(out))

    # A loud master can come out of an AAC encoder with peaks above full scale. They play fine here
    # but get cut off, audibly, when a platform decodes and re-encodes the file. So measure the
    # result and, if it is too hot, write it again 1 dB below the limit. Pure gain, no limiting.
    try:
        mux(0)
    except RuntimeError as e:
        if encoder == "aac":
            raise
        print(f"{encoder} ging nicht, nehme aac: {str(e).splitlines()[0]}")
        encoder = "aac"  # ffmpeg's own encoder takes any format
        mux(0)
    peak = true_peak(out)
    gain = PEAK_DB - 1 - peak if peak > PEAK_DB else 0.0
    if gain:
        mux(gain)
    return {"offset": offset, "score": score, "cut": cut, "end": end, "encoder": encoder, "peak": peak, "gain": gain}


def report(name, r):
    return (f"{name}: Versatz {r['offset']:.3f} s, Score {r['score']:.0f}, "
            f"Video {r['cut']:.1f}–{r['end']:.1f} s behalten, "
            f"Ton {r['encoder']}, Spitze {r['peak']:+.1f} dBFS, Pegel {r['gain']:+.1f} dB")


def audio_files(folder):
    """Audio files below folder, newest first."""
    files = [p for p in Path(folder).rglob("*") if p.suffix.lower() in AUDIO_EXT]
    return sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)


PAGE = """<!doctype html><html lang=de><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>reelsync</title>
<body style="font:1.2rem system-ui;margin:2rem">
<h1>reelsync</h1>
<p><label for=m>Ton aus Ableton:</label><br>
<select id=m style="font:inherit;max-width:100%"><option value="">Neueste Datei</option>OPTIONS</select></p>
<p><label for=f>Video:</label><br>
<input type=file accept="video/*" id=f style="font:inherit"></p>
<button id=b style="font:inherit;padding:.5rem 1rem">Synchronisieren</button>
<p id=s role=status></p>
<a id=a hidden download="reel.mp4">Fertiges Video speichern</a>
<script>
b.onclick = async () => {
  if (!f.files[0]) { s.textContent = "Bitte erst ein Video auswählen."; return; }
  a.hidden = true; s.textContent = "Lade hoch und synchronisiere …";
  try {
    const r = await fetch("/?audio=" + encodeURIComponent(m.value), {method: "POST", body: f.files[0]});
    if (!r.ok) throw new Error(await r.text());
    a.href = URL.createObjectURL(await r.blob()); a.hidden = false; s.textContent = "Fertig.";
  } catch (e) { s.textContent = "Fehler: " + e.message; }
};
</script>"""


# shortcut: no login, anyone in the same Wi-Fi can use it – add a token before running it on shared networks
class Handler(BaseHTTPRequestHandler):
    def reply(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def names(self):
        """Audio files by the name the page shows for them, newest first."""
        folder = self.server.audio_dir
        return {str(p.relative_to(folder)): p for p in audio_files(folder)}

    def do_GET(self):
        options = "".join(f'<option value="{n}">{n}</option>' for n in map(html.escape, self.names()))
        self.reply(200, "text/html; charset=utf-8", PAGE.replace("OPTIONS", options).encode())

    def do_POST(self):  # body = the raw video file, ?audio=NAME picks a file other than the newest
        with tempfile.TemporaryDirectory() as tmp:
            video, out = Path(tmp, "in"), Path(tmp, "out.mp4")
            try:
                left = int(self.headers["Content-Length"])
                with open(video, "wb") as f:
                    while left:
                        chunk = self.rfile.read(min(left, 1 << 20))
                        if not chunk:
                            raise RuntimeError("Upload abgebrochen")
                        f.write(chunk)
                        left -= len(chunk)
                names = self.names()
                wanted = parse_qs(urlsplit(self.path).query).get("audio", [""])[0] or next(iter(names), "")
                if wanted not in names:  # only names from our own list, so no path outside the folder
                    raise RuntimeError(f"Audiodatei nicht gefunden: {wanted or self.server.audio_dir}")
                master = names[wanted]
                result = sync(video, master, out)
            except Exception as e:
                print("Fehler:", e)
                return self.reply(422, "text/plain; charset=utf-8", str(e).encode())
            print(report(master.name, result))
            self.send_response(200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Length", str(out.stat().st_size))
            self.send_header("Content-Disposition", 'attachment; filename="reel.mp4"')
            self.end_headers()
            with open(out, "rb") as f:
                shutil.copyfileobj(f, self.wfile)


def main(argv):
    if len(argv) == 2 and argv[0] == "serve":
        server = ThreadingHTTPServer(("", PORT), Handler)
        server.audio_dir = argv[1]
        print(f"Am Handy öffnen: http://{socket.gethostname()}:{PORT}  (neuestes Audio aus {argv[1]})")
        server.serve_forever()
    elif len(argv) in (2, 3):
        video, master = argv[:2]
        out = argv[2] if len(argv) == 3 else str(Path(video).with_name(Path(video).stem + "_reel.mp4"))
        print(report(out, sync(video, master, out)))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except RuntimeError as e:
        sys.exit(f"Fehler: {e}")

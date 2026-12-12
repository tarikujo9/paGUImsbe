"""python3 test_reelsync.py – fakes a take (portrait phone video + master audio) and checks the sync."""
import json
import subprocess
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import numpy as np

import reelsync

SR = 16000
rng = np.random.default_rng(1)
tmp = Path(tempfile.mkdtemp())


def music(seconds):
    """Irregular noise hits over a bass tone: not periodic, like a live take."""
    x = 0.3 * np.sin(2 * np.pi * 55 * np.arange(seconds * SR) / SR)
    for start in rng.integers(0, len(x) - SR, seconds * 4):
        x[start:start + SR // 4] += rng.standard_normal(SR // 4) * np.exp(-np.arange(SR // 4) / (SR * 0.05))
    return x


def room(x):
    """What a phone mic makes of it: reverb, noise, much quieter."""
    ir = 0.3 * rng.standard_normal(SR // 5) * np.exp(-np.arange(SR // 5) / (SR * 0.04))
    ir[0] = 1
    return 0.1 * (np.convolve(x, ir)[:len(x)] + 0.5 * rng.standard_normal(len(x)))


def wav(name, x):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                    str(tmp / name)], input=x.astype(np.float32).tobytes(), check=True)
    return tmp / name


def phone_video(name, cam):
    """Portrait clip the way phones store it: landscape frames plus a rotation flag."""
    flat = tmp / "flat.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=30",
                    "-i", str(wav("cam.wav", cam)), "-shortest", "-c:a", "aac", str(flat)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-display_rotation", "90", "-i", str(flat),
                    "-c", "copy", str(tmp / name)], check=True)
    return tmp / name


def probe(path):
    return json.loads(reelsync.run("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)))


def rotation(path):
    return [s["side_data_list"][0]["rotation"] for s in probe(path)["streams"] if s["codec_type"] == "video"]


take = music(20)
master = wav("master.wav", take)
video = phone_video("cam.mov", room(take[int(3.21 * SR):int(11.21 * SR)]))
assert rotation(video) == [90] or rotation(video) == [-90], rotation(video)

# master starts before the video
out = tmp / "out.mp4"
offset, score = reelsync.sync(video, master, out)
print(f"offset {offset:.4f} score {score:.0f}")
assert abs(offset - 3.21) < 0.005, offset
assert rotation(out) == rotation(video), "portrait rotation lost"
assert abs(float(probe(out)["format"]["duration"]) - 8) < 0.1
again, _ = reelsync.find_offset(reelsync.load(out), reelsync.load(master))
assert abs(again - 3.21) < 0.005, f"muxed audio is off: {again}"

# master starts after the video (camera was rolling first)
late = wav("late.wav", take[int(4.71 * SR):])
offset, score = reelsync.sync(video, late, out)
print(f"offset {offset:.4f} score {score:.0f}")
assert abs(offset + 1.5) < 0.005, offset
again, _ = reelsync.find_offset(reelsync.load(out), reelsync.load(late))
assert abs(again + 1.5) < 0.005, f"muxed audio is off: {again}"
assert np.abs(reelsync.load(out)[:reelsync.SR]).max() < 1e-3, "expected silence before the master starts"

# a different take must be refused, not silently mis-synced
other = wav("other.wav", music(20))
try:
    reelsync.sync(video, other, out)
    raise AssertionError("unrelated audio was accepted")
except RuntimeError as e:
    print("refused:", e)

# phone mode: upload the video, get the finished one back
folder = tmp / "audio"
(folder / "old").mkdir(parents=True)
master.rename(folder / "old" / "master & co.wav")
server = ThreadingHTTPServer(("127.0.0.1", 0), reelsync.Handler)
server.audio_dir = folder
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}/"


def post(query="", data=video.read_bytes()):
    return urllib.request.urlopen(urllib.request.Request(url + query, data=data)).read()


def refused(*args):
    try:
        post(*args)
    except urllib.error.HTTPError as e:
        return e.code == 422


got = tmp / "got.mp4"
got.write_bytes(post())  # newest file in the folder wins
assert rotation(got) == rotation(video)
assert refused("", b"not a video")

# an older export can be picked by the name the page lists; anything else is refused
other.rename(folder / "other.wav")  # written later than the master, so now the newest
assert 'value="old/master &amp; co.wav"' in urllib.request.urlopen(url).read().decode()
assert refused(), "newest file is a different take and must not sync"
got.write_bytes(post("?audio=old/master%20%26%20co.wav"))
assert rotation(got) == rotation(video)
assert refused("?audio=../cam.wav") and refused("?audio=nope.wav")

print("ok")

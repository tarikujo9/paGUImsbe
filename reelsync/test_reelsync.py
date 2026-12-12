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
                    "-i", str(wav("cam.wav", cam)), "-shortest", "-g", "30", "-c:a", "aac", str(flat)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-display_rotation", "90", "-i", str(flat),
                    "-c", "copy", str(tmp / name)], check=True)
    return tmp / name


def probe(path):
    return json.loads(reelsync.run("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)))


def rotation(path):
    return [s["side_data_list"][0]["rotation"] for s in probe(path)["streams"] if s["codec_type"] == "video"]


def frames(path, *limit):
    """One hash per displayed frame."""
    out = reelsync.run("ffmpeg", "-v", "error", "-noautorotate", "-i", str(path), "-map", "0:v", *limit, "-f", "framemd5", "-")
    return [line.split(",")[-1] for line in out.decode().splitlines() if not line.startswith("#")]


def sync(*args):
    r = reelsync.sync(*args)
    print(reelsync.report(args[1].name, r))
    return r["offset"], r["cut"], r["end"], r["gain"]


take = music(20)
master = wav("master.wav", take)
video = phone_video("cam.mov", room(take[int(3.21 * SR):int(11.21 * SR)]))
assert rotation(video) == [90] or rotation(video) == [-90], rotation(video)

# master starts before the video and plays past its end: nothing to trim
out = tmp / "out.mp4"
offset, cut, end, gain = sync(video, master, out)
assert abs(offset - 3.21) < 0.005, offset
assert (cut, end) == (0, 8)
assert rotation(out) == rotation(video), "portrait rotation lost"
assert abs(float(probe(out)["format"]["duration"]) - 8) < 0.1
again, _ = reelsync.find_offset(reelsync.load(out), reelsync.load(master))
assert abs(again - 3.21) < 0.005, f"muxed audio is off: {again}"

# master starts after the video (camera was rolling first): video starts PRE before the master does
late = wav("late.wav", take[int(4.71 * SR):])
offset, cut, end, gain = sync(video, late, out)
assert abs(offset + 1.5) < 0.005, offset
assert abs(cut - 1.3) < 0.005 and end == 8
again, _ = reelsync.find_offset(reelsync.load(out), reelsync.load(late))
assert abs(again + reelsync.PRE) < 0.005, f"muxed audio is off: {again}"
assert np.abs(reelsync.load(out)[:int(0.15 * reelsync.SR)]).max() < 1e-3, "expected silence before the master starts"

# the usual take: camera rolls, Ableton records, then play ... stop, tail, camera off
hiss = 1e-4 * rng.standard_normal(20 * SR)  # hardware noise floor, about -65 dB below the music
session = hiss.copy()
session[4 * SR:14 * SR] += music(10)
long_video = phone_video("long.mov", room(session[1 * SR:19 * SR]))  # video time = master time - 1 s
offset, cut, end, gain = sync(long_video, wav("session.wav", session), out)
assert abs(cut - (4 - reelsync.PRE - 1)) < 0.06 and abs(end - (14 + reelsync.POST - 1)) < 0.06, (cut, end)
# stream copy ends on a packet boundary, so the picture may run a few frames past the audio
assert -0.05 < float(probe(out)["format"]["duration"]) - (end - cut) < 0.25
first = frames(long_video).index(frames(out, "-frames:v", "1")[0])
assert abs(first / 30 - cut) < 1 / 30, f"video starts at source frame {first}, wanted {cut * 30:.1f}"
again, _ = reelsync.find_offset(reelsync.load(out), reelsync.load(tmp / "session.wav"))
assert abs(again - (offset + cut)) < 0.005, f"muxed audio is off: {again}"

# this master is clipped at full scale, so it must come out turned down, with headroom to spare
assert gain < 0 and reelsync.true_peak(out) <= reelsync.PEAK_DB, (gain, reelsync.true_peak(out))
# a master that already has headroom is left alone
offset, cut, end, gain = sync(video, wav("quiet.wav", 0.02 * take), out)
assert gain == 0 and reelsync.true_peak(out) < -15

# a 192 kHz export still gives ordinary 48 kHz video sound
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp / "quiet.wav"), "-ar", "192000", str(tmp / "hi.wav")], check=True)
sync(video, tmp / "hi.wav", out)
assert [s["sample_rate"] for s in probe(out)["streams"] if s["codec_type"] == "audio"] == ["48000"]
again, _ = reelsync.find_offset(reelsync.load(out), reelsync.load(master))
assert abs(again - 3.21) < 0.005, f"muxed audio is off: {again}"

# when Apple's encoder is offered but refuses the file, ffmpeg's own steps in
real_encoder, reelsync.aac_encoder = reelsync.aac_encoder, lambda: "no_such_encoder"
assert reelsync.sync(video, tmp / "quiet.wav", out)["encoder"] == "aac"
assert reelsync.true_peak(out) < -15
reelsync.aac_encoder = real_encoder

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

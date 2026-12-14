"""Build the demo video: text-to-speech narration over a real browser session.

    python -m uvicorn blackbox.server:app --port 8765     (in another terminal, live on Meko)
    python demo/make_video.py all                          narrate + record + build

Needs: pip install playwright edge-tts, `playwright install chromium`, ffmpeg on PATH.
The recording drives the live app, so the crash-and-resume scene makes real
Meko and model calls. Output: demo/out/blackbox-demo.mp4
"""

import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
AUDIO, RAW, OUT = HERE / "audio", HERE / "raw", HERE / "out"
TIMELINE = HERE / "timeline.json"
SIZE = {"width": 1600, "height": 900}
VOICE = "en-US-AndrewNeural"
GAP = 0.7
IDLE_SPEED = 5  # footage left after a scene's narration ends is played this much faster

sys.path.insert(0, str(HERE))
from scenes import SCENES, URL  # noqa: E402


def run(cmd):
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(f"command failed: {' '.join(map(str, cmd))}\n{result.stderr[-1500:]}")
    return result.stdout


def duration(path):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)]).strip())


def narrate():
    import edge_tts

    AUDIO.mkdir(exist_ok=True)
    durations = {}
    for scene in SCENES:
        path = AUDIO / f"{scene['id']}.mp3"
        for attempt in range(5):
            try:
                asyncio.run(edge_tts.Communicate(scene["narration"], VOICE, rate="-3%").save(str(path)))
                break
            except Exception as error:
                if attempt == 4:
                    raise
                print(f"  retrying {scene['id']} ({type(error).__name__})")
                time.sleep(3 * (attempt + 1))
        durations[scene["id"]] = round(duration(path), 2)
        print(f"{scene['id']:<12} {durations[scene['id']]:>6.2f}s")
    total = sum(durations.values()) + GAP * (len(SCENES) - 1)
    print(f"narration with gaps: {total:.1f}s ({total / 60:.2f} min)")
    (AUDIO / "durations.json").write_text(json.dumps(durations, indent=2))


def record():
    from playwright.sync_api import sync_playwright

    durations = json.loads((AUDIO / "durations.json").read_text())
    RAW.mkdir(exist_ok=True)
    for old in RAW.glob("*.webm"):
        old.unlink()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport=SIZE, record_video_dir=str(RAW), record_video_size=SIZE)
        page = context.new_page()
        page.goto(URL)
        page.get_by_test_id("incident-row").first.wait_for(timeout=120_000)
        started = time.time()
        timeline = []
        for scene in SCENES:
            start = time.time() - started
            need = durations[scene["id"]]
            print(f"scene {scene['id']} at {start:.1f}s (narration {need:.1f}s)")
            try:
                scene["act"](page, need)
            except Exception:
                page.screenshot(path=str(HERE / f"stuck-{scene['id']}.png"))
                context.close()
                raise
            used = time.time() - started - start
            if used < need + GAP:
                page.wait_for_timeout(int((need + GAP - used) * 1000))
            timeline.append({"id": scene["id"], "start": round(start, 2), "narration": need})
        page.wait_for_timeout(1200)
        video = page.video
        context.close()
        browser.close()
        path = Path(video.path())
    TIMELINE.write_text(json.dumps({"video": str(path), "offset": 0, "scenes": timeline}, indent=2))
    print(f"recorded {path.name}, {duration(path):.1f}s")


def build():
    data = json.loads(TIMELINE.read_text())
    OUT.mkdir(exist_ok=True)
    target = OUT / "blackbox-demo.mp4"
    scenes = data["scenes"]
    raw_length = duration(data["video"])
    # the recording starts when the page opens; the scenes start once the list has loaded
    lead = max(0.0, raw_length - (scenes[-1]["start"] + scenes[-1]["narration"] + GAP + 1.2) - 0.3)

    segments = []  # idle footage after a scene's narration, sped up
    for scene, following in zip(scenes, scenes[1:]):
        a, b = scene["start"] + scene["narration"] + 1.2, following["start"] - 0.3
        if b - a > 3:
            segments.append({"from": round(a + lead, 2), "to": round(b + lead, 2)})

    cmd = ["ffmpeg", "-y", "-i", data["video"]]
    filters, pieces, cursor = [], [], lead
    for n, seg in enumerate(segments):
        filters.append(f"[0:v]trim={cursor}:{seg['from']},setpts=PTS-STARTPTS[n{n}]")
        filters.append(f"[0:v]trim={seg['from']}:{seg['to']},setpts=(PTS-STARTPTS)/{IDLE_SPEED}[f{n}]")
        pieces += [f"[n{n}]", f"[f{n}]"]
        cursor = seg["to"]
    filters.append(f"[0:v]trim={cursor},setpts=PTS-STARTPTS[tail]")
    pieces.append("[tail]")
    filters.append(f"{''.join(pieces)}concat=n={len(pieces)}:v=1:a=0[vout]")

    def shifted(t):
        t += lead
        saved = 0.0
        for seg in segments:
            if t >= seg["to"]:
                saved += (seg["to"] - seg["from"]) * (1 - 1 / IDLE_SPEED)
            elif t > seg["from"]:
                saved += (t - seg["from"]) * (1 - 1 / IDLE_SPEED)
        return t - saved - lead

    labels = []
    for i, scene in enumerate(scenes, start=1):
        cmd += ["-i", str(AUDIO / f"{scene['id']}.mp3")]
        filters.append(f"[{i}:a]adelay={int(shifted(scene['start']) * 1000) + 350}:all=1[a{i}]")
        labels.append(f"[a{i}]")
    filters.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0[aout]")
    cmd += ["-filter_complex", ";".join(filters), "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p", "-r", "30",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(target)]
    run(cmd)
    length = duration(target)
    print(f"built {target} ({length:.1f}s = {length / 60:.2f} min, {target.stat().st_size / 1e6:.1f} MB)")
    for seg in segments:
        print(f"  sped up {seg['to'] - seg['from']:.0f}s of waiting by {IDLE_SPEED}x")
    if length >= 300:
        print("WARNING: 5 minutes or longer; the limit is under 5 minutes.")


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else "help"
    steps = {"narrate": [narrate], "record": [record], "build": [build], "all": [narrate, record, build]}
    if step not in steps:
        print(__doc__)
    for fn in steps.get(step, []):
        fn()

"""Local files use sidecar or embedded captions before any speech fallback."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from download import local_captions

WATCH = Path(__file__).resolve().parent.parent / "skills" / "watch" / "scripts" / "watch.py"

VTT = "WEBVTT\n\n00:00.500 --> 00:01.500\nHello from the sidecar.\n\n00:01.600 --> 00:02.800\nSecond line.\n"
SRT = "1\n00:00:00,500 --> 00:00:01,500\nHola desde SRT.\n\n2\n00:00:01,600 --> 00:00:02,800\nSegunda linea.\n"


def _clip(static_clip: Path, tmp_path: Path, name: str = "clip.mp4") -> Path:
    dest = tmp_path / name
    shutil.copy(static_clip, dest)
    return dest


def _watch(clip: Path, *args: str) -> str:
    env = dict(os.environ)
    env.pop("WATCH_DETAIL", None)
    proc = subprocess.run([sys.executable, str(WATCH), str(clip), "--no-whisper", *args],
                          capture_output=True, text=True, env=env)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


def test_sidecar_vtt_feeds_transcript(static_clip, tmp_path):
    clip = _clip(static_clip, tmp_path)
    (tmp_path / "clip.vtt").write_bytes(VTT.encode())
    out = _watch(clip, "--detail", "transcript")
    assert "Hello from the sidecar." in out
    assert "sidecar, clip.vtt" in out
    assert "fallback disabled" not in out


def test_srt_sidecar_and_requested_language(static_clip, tmp_path):
    clip = _clip(static_clip, tmp_path)
    (tmp_path / "clip.en.vtt").write_bytes(VTT.encode())
    (tmp_path / "clip.es.srt").write_bytes(SRT.encode())
    out = _watch(clip, "--detail", "transcript", "--sub-lang", "es")
    assert "Hola desde SRT." in out
    assert "captions (es, sidecar, clip.es.srt)" in out


def test_sidecar_ranking_and_unrelated_files(static_clip, tmp_path):
    clip = _clip(static_clip, tmp_path)
    (tmp_path / "clip2.vtt").write_bytes(VTT.encode())  # different stem: ignored
    assert local_captions(str(clip), tmp_path / "work") == {}
    (tmp_path / "clip.fr.vtt").write_bytes(VTT.encode())
    (tmp_path / "clip.en.vtt").write_bytes(VTT.encode())
    assert local_captions(str(clip), tmp_path / "work")["caption_track"]["language"] == "en"
    (tmp_path / "clip.vtt").write_bytes(VTT.encode())
    assert local_captions(str(clip), tmp_path / "work")["subtitle_path"].endswith("clip.vtt")


def test_embedded_mov_text_track(static_clip, tmp_path):
    srt = tmp_path / "subs.srt"
    srt.write_bytes(SRT.replace("Hola desde SRT.", "Embedded caption.").encode())
    clip = tmp_path / "soft.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(static_clip), "-i", str(srt),
                    "-map", "0:v", "-map", "1:s", "-c:v", "copy", "-c:s", "mov_text",
                    "-metadata:s:s:0", "language=eng", str(clip)], check=True)
    out = _watch(clip, "--detail", "transcript")
    assert "Embedded caption." in out
    assert "captions (eng, embedded, stream 1 (mov_text))" in out


def test_no_local_captions_keeps_existing_behavior(static_clip, tmp_path):
    out = _watch(_clip(static_clip, tmp_path), "--detail", "transcript")
    assert "fallback disabled; no captions available" in out

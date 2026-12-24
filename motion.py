"""Hareket ve ses son islemleri (24 Ara 2026).

- hook_frames: acilis kanca yazisini HyperFrames (HTML + GSAP -> video) ile hareketli
  canlandirir; seffaf PNG kareleri dondurur. Basarisiz olursa None: eski ASS kancasi kullanilir.
- finish: son videoya (Fliki ya da ucretsiz) tek ffmpeg gecisinde
    * hareketli kanca katmani,
    * ustte izlenme ilerleme cubugu,
    * YouTube'un hedefi olan -14 LUFS ses seviyesi (iki gecisli loudnorm)
  ekler. Herhangi bir adim hata verirse video oldugu gibi kalir; yayin hicbir zaman bunun
  yuzunden durmaz.
"""
import html
import json
import os
import re
import shutil
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK_DIR = os.path.join(HERE, "hyperframes", "hook")
HF_VERSION = "0.10.68"
ACCENT = "#FFE500"          # altyazi vurgusu ile ayni sari
TARGET_LUFS = -14.0


def _hf_cmd():
    exe = shutil.which("hyperframes")
    return [exe] if exe else ["npx", "--yes", "hyperframes@" + HF_VERSION]


def hook_frames(text, dur, work):
    """Kanca yazisini canlandirir. Donus: PNG kare deseni (ffmpeg -i icin) ya da None."""
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text or os.environ.get("HOOK_MOTION", "1") == "0":
        return None
    proj = os.path.join(work, "hf_hook")
    frames = os.path.join(work, "hf_frames")
    shutil.rmtree(proj, ignore_errors=True)
    shutil.rmtree(frames, ignore_errors=True)
    try:
        shutil.copytree(HOOK_DIR, proj)
        words = text.split()
        n = len(words)
        hi = max(range(n), key=lambda i: len(re.sub(r"\W", "", words[i])))
        size = 150 if n <= 3 else 126 if n <= 5 else 108 if n <= 7 else 92
        spans = "".join('<span class="w%s">%s</span>' % (" hi" if i == hi else "", html.escape(w))
                        for i, w in enumerate(words))
        p = os.path.join(proj, "index.html")
        s = open(p, encoding="utf-8").read()
        s = (s.replace("__WORDS__", spans).replace("__DUR__", "%.2f" % dur)
              .replace("__SIZE__", str(size)).replace("__ACCENT__", ACCENT))
        with open(p, "w", encoding="utf-8") as f:
            f.write(s)
        subprocess.run(_hf_cmd() + ["render", "--format", "png-sequence", "-o", frames,
                                    "--fps", "30", "--workers", "2", "--quiet", proj],
                       check=True, timeout=240, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        got = sorted(x for x in os.listdir(frames) if x.endswith(".png"))
        if len(got) < int(dur * 30) - 3:
            print("[hareket] eksik kare: %d" % len(got))
            return None
        print("[hareket] kanca animasyonu hazir: %d kare" % len(got))
        return os.path.join(frames, "frame_%06d.png")
    except subprocess.CalledProcessError as e:
        print("[hareket] HyperFrames hatasi:", (e.stderr or b"")[-400:].decode("utf-8", "ignore"))
    except Exception as e:
        print("[hareket] kanca animasyonu yapilamadi:", e)
    return None


def _duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "default=nw=1:nk=1", path])
    return float(out.strip())


def _loudnorm_args():
    return "loudnorm=I=%.1f:TP=-1.5:LRA=11" % TARGET_LUFS


def _measure(path):
    """1. gecis: sesin olculen degerleri (loudnorm linear modu icin)."""
    r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-i", path, "-vn",
                        "-af", _loudnorm_args() + ":print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True, timeout=180)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S)
    return json.loads(m.group(0)) if m else None


def overlay_filters(src, hook_idx, dur, progress=True):
    """Kanca katmani (hook_idx girdisi) ve ilerleme cubugu icin filtre zinciri. Donus: (parcalar, son etiket).
    Renk kaynagi sureyle sinirlidir: sonsuz kaynak + shortest, runner'daki ffmpeg 8.0'da donmaya yol acti."""
    chain, last = [], src
    if hook_idx is not None:
        chain.append("[%s][%d:v]overlay=0:0:eof_action=pass:format=auto[vh]" % (last, hook_idx))
        last = "vh"
    if progress and dur > 3:
        # ustte ince sari cubuk: video ilerledikce soldan saga dolar
        chain.append("color=c=0xFFE500@0.85:s=1080x10:r=30:d=%.3f,format=rgba[pb]" % (dur + 1))
        chain.append("[%s][pb]overlay=x='-W+W*t/%.3f':y=0:eof_action=pass:format=auto[vp]" % (last, dur))
        last = "vp"
    return chain, last


def finish(mp4, hook=None, progress=True, video_done=False):
    """mp4'u yerinde gunceller. video_done: goruntu katmanlari zaten islendi, yalnizca ses ayarlanir.
    Donus: True (islendi) / False (oldugu gibi kaldi)."""
    tmp = mp4 + ".fin.mp4"
    try:
        dur = _duration(mp4)
        af = _loudnorm_args()
        meas = _measure(mp4)
        if meas:
            af += (":measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:linear=true"
                   % (meas["input_i"], meas["input_tp"], meas["input_lra"], meas["input_thresh"],
                      meas["target_offset"]))
            print("[ses] olculen %s LUFS -> %.0f LUFS" % (meas["input_i"], TARGET_LUFS))
        af += ",aresample=48000"

        inputs = ["-i", mp4]
        if video_done:
            hook, progress = None, False
        if hook:
            inputs += ["-framerate", "30", "-i", hook]
        chain, last = overlay_filters("0:v", 1 if hook else None, dur, progress)
        cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error"] + inputs
        if chain:
            chain.append("[%s]format=yuv420p[vo]" % last)
            cmd += ["-filter_complex", ";".join(chain), "-map", "[vo]", "-map", "0:a",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", "30"]
        else:
            cmd += ["-map", "0:v", "-map", "0:a", "-c:v", "copy"]
        cmd += ["-af", af, "-c:a", "aac", "-b:a", "192k", "-t", "%.3f" % dur,
                "-movflags", "+faststart", tmp]
        subprocess.run(cmd, check=True, timeout=240)
        new = _duration(tmp)
        if abs(new - dur) > 0.5:
            print("[son islem] sure degisti (%.1f -> %.1f), iptal" % (dur, new))
            return False
        os.replace(tmp, mp4)
        print("[son islem] tamam: %s%s-14 LUFS" % ("kanca animasyonu + " if hook else "",
                                                 "ilerleme cubugu + " if progress and dur > 3 else ""))
        return True
    except Exception as e:
        print("[son islem] atlandi, video oldugu gibi yuklenecek:", e)
        return False
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)

"""Hareket/ses son islemlerinin runner'daki ffmpeg ile hizli denemesi (yukleme yok, kredi yok)."""
import os, sys, subprocess, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("CHANNEL", "tr")
import make_video as mv, motion
W = "/tmp/mt"; os.makedirs(W, exist_ok=True); mv.WORK = W
def run(c): subprocess.run(c, check=True, timeout=300)
run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30:d=45",
     "-c:v", "libx264", "-preset", "ultrafast", W + "/v.mp4"])
run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=f=300:d=45", W + "/a.mp3"])
words = [{"word": w, "start": 0.4 * i, "dur": 0.35} for i, w in enumerate(("Olympos Dağı'nın zirvesinden aşağı fırlatıldı " * 22).split())]
mv.build_ass(words, W + "/s.ass", "")
t = time.time(); hook = motion.hook_frames("Olympos'tan Düşen Demirci Tanrı", mv.HOOK_SECONDS, W); print("kanca", round(time.time() - t, 1), hook)
t = time.time(); mv.render(W + "/v.mp4", W + "/a.mp3", W + "/s.ass", W + "/r.mp4", 44.7, hook); print("render", round(time.time() - t, 1))
t = time.time(); ok = motion.finish(W + "/r.mp4", video_done=True); print("ses", ok, round(time.time() - t, 1))
run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", W + "/v.mp4", "-i", W + "/a.mp3", "-c:v", "copy", "-shortest", W + "/fl.mp4"])
t = time.time(); ok2 = motion.finish(W + "/fl.mp4", hook); print("fliki-yolu", ok2, round(time.time() - t, 1))
assert hook and ok and ok2

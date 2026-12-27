#!/usr/bin/env bash
# Encode rendered PNG frames into FINAL_VIDEO.mp4 (H.264, 1280x720, 24 fps, 15 s)
# and validate the result. Usage: scripts/encode.sh <frames_dir> <out_mp4> [--keep]
set -euo pipefail
FRAMES="${1:?frames dir}"
OUT="${2:?output mp4}"
FF="${FFMPEG:-ffmpeg}"

n=$(ls "$FRAMES"/frame_*.png 2>/dev/null | wc -l | tr -d ' ')
echo "== frames found: $n"
if [ "$n" -ne 360 ]; then
  echo "ERROR: expected 360 frames, found $n" >&2
  exit 1
fi

# short disclaimers: fade in from black (0.35 s) and fade out to black (0.65 s)
"$FF" -y -hide_banner -loglevel warning -framerate 24 -start_number 1 -i "$FRAMES/frame_%04d.png" \
  -vf "fade=t=in:st=0:d=0.35,fade=t=out:st=14.35:d=0.65,format=yuv420p" \
  -c:v libx264 -preset slow -crf 15 -profile:v high -level 4.1 -pix_fmt yuv420p \
  -r 24 -g 48 -movflags +faststart -an "$OUT"

echo "== ffprobe"
"${FFPROBE:-ffprobe}" -v error -select_streams v:0 -count_frames \
  -show_entries stream=codec_name,profile,width,height,r_frame_rate,nb_read_frames,duration,pix_fmt:format=duration,size,bit_rate \
  -of default=noprint_wrappers=1 "$OUT" | tee "${OUT%.mp4}.ffprobe.txt"

dur=$("${FFPROBE:-ffprobe}" -v error -show_entries format=duration -of csv=p=0 "$OUT")
fps=$("${FFPROBE:-ffprobe}" -v error -select_streams v:0 -show_entries stream=r_frame_rate -of csv=p=0 "$OUT")
nf=$("${FFPROBE:-ffprobe}" -v error -select_streams v:0 -count_frames -show_entries stream=nb_read_frames -of csv=p=0 "$OUT")
echo "== result: duration=${dur}s fps=${fps} frames=${nf}"
python3 - "$dur" "$fps" "$nf" <<'PY'
import sys
dur=float(sys.argv[1]); fps=sys.argv[2]; nf=int(sys.argv[3])
num,den=fps.split('/'); f=float(num)/float(den)
ok = abs(dur-15.0) < 0.15 and abs(f-24.0) < 0.01 and nf == 360
print("VALIDATION", "OK" if ok else "FAILED", "duration=%.3f fps=%.3f frames=%d" % (dur, f, nf))
sys.exit(0 if ok else 1)
PY
echo "== wrote $OUT ($(du -h "$OUT" | cut -f1))"

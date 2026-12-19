import os, json, time, wave, math, struct, requests, feedparser
import numpy as np
from io import BytesIO
from google import genai
from google.genai import types
from moviepy.editor import VideoFileClip, ImageClip, AudioFileClip, CompositeAudioClip, concatenate_videoclips
from PIL import Image, ImageOps

GEMINI_KEY = os.environ["GEMINI_API_KEY"]
PIXABAY_KEY = os.environ.get("PIXABAY_API_KEY", "")
TG_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TG_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

trends_url = "".join(["https://", "trends.", "google.", "com/trending/rss?geo=BD"])
feed = feedparser.parse(trends_url)
topics = [entry.title for entry in feed.entries[:5]]
topic_list = ", ".join(topics) if topics else "বাংলাদেশের ক্রিকেটের ইতিহাস"

client = genai.Client(api_key=GEMINI_KEY)
prompt = f"""
Pick the best documentary topic from these trending topics: {topic_list}.
Write a gripping, 100% natural human-style Bengali documentary script (around 1.5 to 2 minutes) in the dramatic storytelling style of 'ROOTS Bangla' (Hook -> Problem -> Turning Point -> Solution -> Climax).
Return ONLY valid JSON in this exact format:
{{
  "title": "Video Title in Bengali",
  "full_script": "Complete Bengali narration script",
  "scenes": [
    {{"narration": "Bengali lines for scene 1", "search_query": "cricket stadium crowd", "wiki_keyword": "Bangladesh cricket stadium"}},
    {{"narration": "Bengali lines for scene 2", "search_query": "old books history", "wiki_keyword": "Dhaka history"}}
  ]
}}
Create 7 to 8 scenes total. Keep search_query strictly 2 to 3 simple English words for stock video search. Keep Bengali sentences short, emotional, and natural.
"""

script_text = None
last_err = ""
for script_model in ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.0-flash", "gemini-2.5-flash"]:
    try:
        response = client.models.generate_content(model=script_model, contents=prompt)
        if response and response.text:
            script_text = response.text
            break
    except Exception as e:
        last_err = str(e)
        time.sleep(2)

if not script_text:
    raise RuntimeError(f"All script models failed. Last error: {last_err}")

raw_text = script_text.strip().removeprefix("```json").removesuffix("```").strip()
data = json.loads(raw_text)

def generate_gemini_voice(text, filename):
    voice_prompt = f"Read this Bengali documentary narration with deep human emotion, dramatic pauses, and natural storytelling expression:\n\n{text}"
    res = client.models.generate_content(
        model="gemini-2.5-flash-preview-tts",
        contents=voice_prompt,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Charon")
                )
            )
        )
    )
    pcm_data = res.candidates[0].content.parts[0].inline_data.data
    with wave.open(filename, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(pcm_data)

def apply_sepia_to_frame(frame):
    sepia = frame.astype(np.float32)
    sepia[:, :, 0] = np.clip(sepia[:, :, 0] * 1.08 + 10, 0, 255)
    sepia[:, :, 1] = np.clip(sepia[:, :, 1] * 1.00 + 5, 0, 255)
    sepia[:, :, 2] = np.clip(sepia[:, :, 2] * 0.80, 0, 255)
    return sepia.astype(np.uint8)

def fetch_scene_visual(scene, idx, duration):
    if PIXABAY_KEY:
        pixa_vid_url = "".join(["https://", "pixabay.", "com/api/videos/"])
        params = {"key": PIXABAY_KEY, "q": scene.get("search_query", "history"), "per_page": 5, "video_type": "film"}
        try:
            res = requests.get(pixa_vid_url, params=params, timeout=15).json()
            hits = res.get("hits", [])
            if hits:
                chosen = hits[idx % len(hits)]["videos"]
                vid_link = chosen.get("medium", {}).get("url") or chosen.get("small", {}).get("url")
                if vid_link:
                    vid_data = requests.get(vid_link, timeout=30).content
                    v_path = f"raw_vid_{idx}.mp4"
                    with open(v_path, "wb") as f:
                        f.write(vid_data)
                    clip = VideoFileClip(v_path).without_audio().resize((1280, 720))
                    if clip.duration < duration:
                        clip = clip.loop(duration=duration)
                    else:
                        clip = clip.subclip(0, duration)
                    return clip.fl_image(apply_sepia_to_frame)
        except Exception:
            pass

    img_path = f"scene_{idx}.jpg"
    if PIXABAY_KEY:
        pixa_img_url = "".join(["https://", "pixabay.", "com/api/"])
        params = {"key": PIXABAY_KEY, "q": scene.get("search_query", "history"), "image_type": "photo", "orientation": "horizontal", "per_page": 5}
        try:
            res = requests.get(pixa_img_url, params=params, timeout=15).json()
            hits = res.get("hits", [])
            if hits:
                img_link = hits[idx % len(hits)].get("largeImageURL")
                pic = requests.get(img_link, timeout=20)
                if pic.status_code == 200:
                    raw = Image.open(BytesIO(pic.content)).convert("RGB").resize((1180, 620))
                    r, g, b = raw.split()
                    sepia = Image.merge("RGB", (r.point(lambda i: min(255, int(i*1.08))), g, b.point(lambda i: int(i*0.82))))
                    framed = Image.new("RGB", (1280, 720), color=(242, 234, 218))
                    framed.paste(ImageOps.expand(sepia, border=6, fill=(25, 22, 20)), (44, 44))
                    framed.save(img_path)
                    return ImageClip(img_path).set_duration(duration).resize(lambda t: 1 + 0.04 * t)
        except Exception:
            pass

    wiki_api = "".join(["https://", "commons.", "wikimedia.", "org/w/api.php"])
    headers = {"User-Agent": "Mozilla/5.0"}
    params = {
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": f"filetype:bitmap {scene.get('wiki_keyword', 'Bangladesh history')}",
        "gsrnamespace": 6, "gsrlimit": 3, "prop": "imageinfo", "iiprop": "url"
    }
    saved = False
    try:
        w_resp = requests.get(wiki_api, params=params, headers=headers, timeout=15).json()
        for p in w_resp.get("query", {}).get("pages", {}).values():
            url = p.get("imageinfo", [{}])[0].get("url", "")
            if url.lower().endswith((".jpg", ".jpeg", ".png")):
                pic = requests.get(url, headers=headers, timeout=20)
                if pic.status_code == 200:
                    raw = Image.open(BytesIO(pic.content)).convert("RGB").resize((1180, 620))
                    r, g, b = raw.split()
                    sepia = Image.merge("RGB", (r.point(lambda i: min(255, int(i*1.08))), g, b.point(lambda i: int(i*0.82))))
                    framed = Image.new("RGB", (1280, 720), color=(242, 234, 218))
                    framed.paste(ImageOps.expand(sepia, border=6, fill=(25, 22, 20)), (44, 44))
                    framed.save(img_path)
                    saved = True
                    break
    except Exception:
        pass

    if not saved:
        Image.new("RGB", (1280, 720), color=(242, 234, 218)).save(img_path)
    return ImageClip(img_path).set_duration(duration).resize(lambda t: 1 + 0.04 * t)

def create_cinematic_bgm(filename, duration_sec):
    sample_rate = 44100
    n_samples = int(sample_rate * duration_sec)
    freqs = [110.0, 130.81, 164.81, 220.0]
    with wave.open(filename, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_samples):
            t = i / sample_rate
            swell = 0.6 + 0.4 * math.sin(2 * math.pi * 0.12 * t)
            val = sum(math.sin(2 * math.pi * f * t) for f in freqs) / len(freqs)
            sample = int(val * swell * 32767 * 0.14)
            frames.extend(struct.pack("<h", max(-32768, min(32767, sample))))
        wf.writeframes(frames)

def create_whoosh_sfx(filename):
    sample_rate = 44100
    duration_sec = 0.6
    n_samples = int(sample_rate * duration_sec)
    with wave.open(filename, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_samples):
            t = i / sample_rate
            env = math.sin(math.pi * (t / duration_sec))
            freq = 90 + 180 * env
            val = math.sin(2 * math.pi * freq * t) * env
            sample = int(val * 32767 * 0.22)
            frames.extend(struct.pack("<h", max(-32768, min(32767, sample))))
        wf.writeframes(frames)

create_whoosh_sfx("whoosh.wav")
whoosh_clip = AudioFileClip("whoosh.wav")

clips = []
for i, scene in enumerate(data["scenes"]):
    audio_file = f"scene_{i}.wav"
    generate_gemini_voice(scene["narration"], audio_file)
    voice_clip = AudioFileClip(audio_file)
    
    visual_clip = fetch_scene_visual(scene, i, voice_clip.duration).crossfadein(0.5)
    scene_audio = CompositeAudioClip([voice_clip, whoosh_clip.set_start(0)]) if i > 0 else voice_clip
    clips.append(visual_clip.set_audio(scene_audio))
    time.sleep(2)

concat_video = concatenate_videoclips(clips, method="compose", padding=-0.4)
create_cinematic_bgm("bgm.wav", concat_video.duration + 1)
bgm_clip = AudioFileClip("bgm.wav").set_duration(concat_video.duration)

final_video = concat_video.set_audio(CompositeAudioClip([concat_video.audio, bgm_clip]))
final_video.write_videofile("output.mp4", fps=24, codec="libx264", audio_codec="aac")

tg_base = "".join(["https://", "api.", "telegram.", "org/bot"])
requests.post(f"{tg_base}{TG_TOKEN}/sendMessage", data={"chat_id": TG_CHAT_ID, "text": f"🎬 আজকের প্রফেশনাল ট্রেন্ডিং ভিডিও তৈরি!\n\n📌 শিরোনাম: {data['title']}\n\n📝 সম্পূর্ণ স্ক্রিপ্ট:\n{data['full_script'][:3500]}"})

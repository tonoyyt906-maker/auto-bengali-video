import os, json, time, wave, math, struct, requests, feedparser
from io import BytesIO
from google import genai
from google.genai import types
from moviepy.editor import ImageClip, AudioFileClip, CompositeAudioClip, concatenate_videoclips
from PIL import Image, ImageDraw, ImageOps

GEMINI_KEY = os.environ["GEMINI_API_KEY"]
TG_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TG_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

trends_url = "".join(["https://", "trends.", "google.", "com/trending/rss?geo=BD"])
feed = feedparser.parse(trends_url)
topics = [entry.title for entry in feed.entries[:5]]
topic_list = ", ".join(topics) if topics else "বাংলাদেশের ক্রিকেটের ইতিহাস"

client = genai.Client(api_key=GEMINI_KEY)

# 1. Human-Style Bengali Documentary Script (Gemini 3.8 Flash)
prompt = f"""
Pick the best documentary topic from these trending topics: {topic_list}.
Write a gripping, 100% natural human-style Bengali documentary script (around 1.5 to 2 minutes) in the dramatic storytelling style of 'ROOTS Bangla' (Hook -> Problem -> Turning Point -> Solution -> Climax).
Return ONLY valid JSON in this exact format:
{{
  "title": "Video Title in Bengali",
  "full_script": "Complete Bengali narration script",
  "scenes": [
    {{"narration": "Bengali lines for scene 1", "image_prompt": "Vintage comic-book 2D graphic novel illustration, bold black ink outlines, warm sepia earthy tones, dramatic cinematic lighting, paper grain texture, 16:9 widescreen, strictly NO text or words"}},
    {{"narration": "Bengali lines for scene 2", "image_prompt": "Vintage comic-book 2D graphic novel illustration, bold black ink outlines, warm sepia earthy tones, dramatic cinematic lighting, paper grain texture, 16:9 widescreen, strictly NO text or words"}}
  ]
}}
Create 7 to 8 scenes total. Keep Bengali sentences short, emotional, and natural.
"""

script_text = None
for script_model in ["gemini-3.8-flash", "gemini-3.5-flash-lite"]:
    try:
        response = client.models.generate_content(model=script_model, contents=prompt)
        script_text = response.text
        break
    except Exception:
        continue

raw_text = script_text.strip().removeprefix("```json").removesuffix("```").strip()
data = json.loads(raw_text)

# 2. Google AI Studio Expressive Voice (Gemini 3.8 Flash TTS - Charon)
def generate_gemini_voice(text, filename):
    voice_prompt = f"Read this Bengali documentary narration with deep human emotion, dramatic pauses, and natural storytelling expression:\n\n{text}"
    for tts_model in ["gemini-3.8-flash-tts", "gemini-2.5-flash-preview-tts"]:
        try:
            res = client.models.generate_content(
                model=tts_model,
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
            return
        except Exception:
            time.sleep(2)

# 3. Nano Banana Image + ROOTS Vintage Paper Frame Styling
def generate_styled_scene_image(img_prompt, filename):
    for model_name in ["gemini-2.5-flash-image", "gemini-2.0-flash-exp-image-generation"]:
        try:
            res = client.models.generate_content(
                model=model_name,
                contents=img_prompt,
                config=types.GenerateContentConfig(response_modalities=["IMAGE"])
            )
            for part in res.candidates[0].content.parts:
                if part.inline_data is not None:
                    raw_img = Image.open(BytesIO(part.inline_data.data)).convert("RGB")
                    # Add ROOTS-style cream paper frame with black ink border
                    framed = Image.new("RGB", (1280, 720), color=(242, 234, 218))
                    inner = ImageOps.expand(raw_img.resize((1180, 620)), border=6, fill=(25, 22, 20))
                    framed.paste(inner, (44, 44))
                    framed.save(filename)
                    return True
        except Exception:
            time.sleep(3)
    return False

# 4. Cinematic Ambient BGM & Whoosh SFX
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
    img_file = f"scene_{i}.jpg"
    
    generate_gemini_voice(scene["narration"], audio_file)
    ok = generate_styled_scene_image(scene["image_prompt"], img_file)
    if not ok:
        fallback = Image.new("RGB", (1280, 720), color=(242, 234, 218))
        draw = ImageDraw.Draw(fallback)
        draw.rectangle([44, 44, 1236, 676], fill=(55, 42, 30), outline=(25, 22, 20), width=6)
        fallback.save(img_file)
        
    voice_clip = AudioFileClip(audio_file)
    if i > 0:
        scene_audio = CompositeAudioClip([voice_clip, whoosh_clip.set_start(0)])
    else:
        scene_audio = voice_clip
        
    # Dynamic Ken Burns zoom + crossfade transition
    zoom_speed = 0.04 if i % 2 == 0 else 0.03
    img_clip = (
        ImageClip(img_file)
        .set_duration(voice_clip.duration)
        .resize(lambda t: 1 + zoom_speed * t)
        .crossfadein(0.5)
    )
    video_clip = img_clip.set_audio(scene_audio)
    clips.append(video_clip)
    time.sleep(3)

concat_video = concatenate_videoclips(clips, method="compose", padding=-0.4)
create_cinematic_bgm("bgm.wav", concat_video.duration + 1)
bgm_clip = AudioFileClip("bgm.wav").set_duration(concat_video.duration)

final_audio = CompositeAudioClip([concat_video.audio, bgm_clip])
final_video = concat_video.set_audio(final_audio)
final_video.write_videofile("output.mp4", fps=24, codec="libx264", audio_codec="aac")

tg_base = "".join(["https://", "api.", "telegram.", "org/bot"])
requests.post(f"{tg_base}{TG_TOKEN}/sendMessage", data={
    "chat_id": TG_CHAT_ID,
    "text": f"🎬 আজকের ট্রেন্ডিং ভিডিও তৈরি!\n\n📌 শিরোনাম: {data['title']}\n\n📝 সম্পূর্ণ স্ক্রিপ্ট:\n{data['full_script'][:3500]}"
})
with open("output.mp4", "rb") as video:
    requests.post(f"{tg_base}{TG_TOKEN}/sendVideo", data={"chat_id": TG_CHAT_ID}, files={"video": video})

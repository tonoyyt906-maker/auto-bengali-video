import os, json, time, requests, feedparser, asyncio, edge_tts
from google import genai
from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips
from PIL import Image

GEMINI_KEY = os.environ["GEMINI_API_KEY"]
TG_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TG_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

trends_url = "".join(["https://", "trends.", "google.", "com/trending/rss?geo=BD"])
feed = feedparser.parse(trends_url)
topics = [entry.title for entry in feed.entries[:5]]
topic_list = ", ".join(topics) if topics else "বাংলাদেশের ক্রিকেটের ইতিহাস"

client = genai.Client(api_key=GEMINI_KEY)
prompt = f"""
Pick the best documentary topic from these trending topics: {topic_list}.
Write a gripping, 100% natural human-style Bengali documentary script (around 2 minutes) in the dramatic storytelling style of 'ROOTS Bangla' (Hook -> Problem -> Turning Point -> Solution -> Climax).
Return ONLY valid JSON in this exact format:
{{
  "title": "Video Title in Bengali",
  "full_script": "Complete Bengali narration script",
  "scenes": [
    {{"narration": "Bengali lines for scene 1", "image_prompt": "Detailed English prompt for vintage comic-book 2D graphic novel illustration, clean black ink outlines, warm sepia earthy colors, paper texture, no text"}},
    {{"narration": "Bengali lines for scene 2", "image_prompt": "Detailed English prompt in the exact same vintage comic-book sepia style, no text"}}
  ]
}}
Create 8 to 10 scenes total. Keep Bengali sentences short, emotional, and natural.
"""

response = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt)
raw_text = response.text.strip().removeprefix("```json").removesuffix("```").strip()
data = json.loads(raw_text)

async def generate_audio(text, filename):
    communicate = edge_tts.Communicate(text, "bn-BD-PradeepNeural", rate="-5%", pitch="-2Hz")
    await communicate.save(filename)

clips = []
img_base = "".join(["https://", "image.", "pollinations.", "ai/prompt/"])
for i, scene in enumerate(data["scenes"]):
    audio_file = f"scene_{i}.mp3"
    img_file = f"scene_{i}.png"
    
    asyncio.run(generate_audio(scene["narration"], audio_file))
    
    encoded_prompt = requests.utils.quote(scene["image_prompt"])
    img_url = f"{img_base}{encoded_prompt}?width=1280&height=720&nologo=true&seed={i+10}"
    
    saved = False
    for attempt in range(3):
        try:
            img_resp = requests.get(img_url, timeout=45)
            if img_resp.status_code == 200 and "image" in img_resp.headers.get("Content-Type", ""):
                with open(img_file, "wb") as f:
                    f.write(img_resp.content)
                Image.open(img_file).verify()
                saved = True
                break
        except Exception:
            time.sleep(3)
            
    if not saved:
        Image.new("RGB", (1280, 720), color=(218, 200, 170)).save(img_file)
        
    audio_clip = AudioFileClip(audio_file)
    img_clip = ImageClip(img_file).set_duration(audio_clip.duration).resize(lambda t: 1 + 0.04 * t)
    video_clip = img_clip.set_audio(audio_clip)
    clips.append(video_clip)
    time.sleep(2)

final_video = concatenate_videoclips(clips, method="compose")
final_video.write_videofile("output.mp4", fps=24, codec="libx264", audio_codec="aac")

tg_base = "".join(["https://", "api.", "telegram.", "org/bot"])
requests.post(f"{tg_base}{TG_TOKEN}/sendMessage", data={
    "chat_id": TG_CHAT_ID,
    "text": f"🎬 আজকের ট্রেন্ডিং ভিডিও তৈরি!\n\n📌 শিরোনাম: {data['title']}\n\n📝 সম্পূর্ণ স্ক্রিপ্ট:\n{data['full_script'][:3500]}"
})
with open("output.mp4", "rb") as video:
    requests.post(f"{tg_base}{TG_TOKEN}/sendVideo", data={"chat_id": TG_CHAT_ID}, files={"video": video})

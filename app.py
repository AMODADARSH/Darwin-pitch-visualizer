"""
The Pitch Visualizer — app.py
- Prompt engineering : Google Gemini 1.5 Flash (free, optional)
- Image generation   : Stable Horde (free, community-powered)
"""

import os, json, re, time, base64, requests
from flask import Flask, render_template, request, Response, stream_with_context
from dotenv import load_dotenv

try:
    import nltk
    nltk.download("punkt_tab", quiet=True)
    nltk.download("punkt", quiet=True)
    USE_NLTK = True
except ImportError:
    USE_NLTK = False

load_dotenv()
app = Flask(__name__)

# ── Style system ──────────────────────────────────────────────────────────────
# Each style: suffix (how to render), negative (what to suppress), models (single = consistent)
STYLES = {
    "digital_art": {
        "label":    "Digital Art",
        "suffix":   "((digital art)), ((concept art)), ArtStation trending, cel-shaded, "
                    "vivid saturated colors, clean bold ink outlines, flat graphic shading, "
                    "professional 2D illustration, NOT photorealistic, NOT photograph",
        "negative": "photograph, photo, realistic, hyperrealistic, photorealistic, "
                    "skin texture, DSLR, lens, bokeh, film grain, 3D render",
        "models":   ["Dreamshaper"],
    },
    "photorealistic": {
        "label":    "Photorealistic",
        "suffix":   "photorealistic photograph, Canon EOS R5, 85mm f/1.4 portrait lens, "
                    "natural soft light, shallow depth of field, 8K resolution, hyperrealistic skin",
        "negative": "painting, illustration, drawing, cartoon, anime, sketch, "
                    "digital art, watercolor, flat design, cel-shading",
        "models":   ["AbsoluteReality"],
    },
    "watercolor": {
        "label":    "Watercolor",
        "suffix":   "((watercolor painting)), traditional watercolor on textured paper, "
                    "soft wet-on-wet color blooms, loose expressive brushwork, "
                    "muted warm pastel tones, visible paper grain, editorial illustration",
        "negative": "photograph, digital art, sharp hard edges, 3D render, neon, "
                    "dark gritty, cartoon thick outline, photorealistic",
        "models":   ["Dreamshaper"],
    },
    "corporate": {
        "label":    "Corporate",
        "suffix":   "((flat vector illustration)), clean minimal corporate design, "
                    "bold geometric shapes, 4-color limited palette, modern business infographic, "
                    "Dribbble featured, crisp anti-aliased edges, no gradients",
        "negative": "photograph, watercolor, gritty, dark, complex texture, "
                    "photorealistic, pencil, noisy, blurry",
        "models":   ["Deliberate"],
    },
    "cinematic": {
        "label":    "Cinematic",
        "suffix":   "cinematic 35mm film still, anamorphic widescreen, "
                    "dramatic Rembrandt chiaroscuro lighting, deep teal-orange color grade, "
                    "subtle film grain, professional color correction",
        "negative": "cartoon, flat illustration, overexposed, flat lighting, "
                    "digital art, watercolor, bright cheerful colors",
        "models":   ["AbsoluteReality"],
    },
}

# Universal negative — applied to every generation
UNIVERSAL_NEGATIVE = (
    "text, watermark, logo, signature, speech bubble, caption, label, words, letters, "
    "blurry, out of focus, low quality, deformed, ugly, disfigured, "
    "bad anatomy, extra limbs, missing limbs, duplicate, "
    "bad face, asymmetric face, cross-eyed, poorly drawn eyes, poorly drawn face, "
    "grainy, noisy, oversaturated, overexposed, underexposed"
)

HORDE_API = "https://stablehorde.net/api/v2"


# ── Text segmentation ─────────────────────────────────────────────────────────
def segment_text(text):
    sentences = []
    if USE_NLTK:
        try: sentences = nltk.sent_tokenize(text)
        except Exception: pass
    if not sentences:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    if len(sentences) < 3:
        expanded = []
        for s in sentences:
            sub = [p.strip() for p in re.split(r"[;—]", s) if p.strip()]
            expanded.extend(sub if len(sub) > 1 else [s])
        sentences = expanded
    if len(sentences) < 3:
        words = text.split()
        chunk = max(1, len(words) // 3)
        sentences = [" ".join(words[i:i+chunk]) for i in range(0, len(words), chunk)]
    return sentences


# ── Prompt assembly ───────────────────────────────────────────────────────────
def build_final_prompt(scene: str, style_key: str) -> str:
    """Scene FIRST (subject), style LAST (rendering). Never the other way."""
    suffix = STYLES[style_key]["suffix"]
    return f"{scene}, {suffix}, masterpiece, highly detailed, sharp focus"


def build_negative(style_key: str) -> str:
    return f"{UNIVERSAL_NEGATIVE}, {STYLES[style_key]['negative']}"


# ── Narrative-arc scene library ───────────────────────────────────────────────
# Redesigned around STORY ARCS, not industries.
# Works for any business narrative: SaaS, healthcare, logistics, food service, etc.
# Gender-neutral throughout — "a professional", "the team", never "she/he/female/male".
#
# Each entry: (keyword_list, scene_description, shot_type, lighting)
# Scoring: count how many keywords appear in the segment. Highest score wins.
# Tie-break: entries listed earlier win ties (put more specific entries first).

SCENE_LIBRARY = [

    # ── ARC 1: PROBLEM / CHAOS ────────────────────────────────────────────────
    (
        ["deadline", "missed", "overwhelm", "drowning", "chaos", "endless", "scattered",
         "no single", "thread", "email", "struggling", "behind", "manual", "juggling"],
        "((a stressed office worker)), head in hands, sitting at a desk buried in sticky notes "
        "and scattered papers, visible exhaustion on their face, "
        "chaotic open-plan office visible behind them",
        "medium shot, subject filling the frame",
        "harsh cool fluorescent overhead lighting, dark bags under eyes"
    ),
    (
        ["slow", "frustrat", "wait", "bottleneck", "inefficien", "broken", "wrong", "error",
         "mistake", "losing", "wasting", "problem", "issue", "pain"],
        "((a frustrated professional)), arms crossed, glaring at a loading screen on a monitor, "
        "jaw clenched with impatient disbelief, "
        "blurred colleagues looking stressed in the background",
        "medium shot, subject in foreground",
        "cold blue-white fluorescent office lighting, tense atmosphere"
    ),

    # ── ARC 2: ADOPTION / SOLUTION ────────────────────────────────────────────
    (
        ["replaced", "adopted", "integrat", "platform", "unified", "single", "dashboard",
         "board", "tool", "software", "system", "deploying", "launched", "switched"],
        "((a focused professional)), leaning toward a laptop screen showing a colorful "
        "unified project dashboard with task cards and progress bars, "
        "engaged and attentive expression, clean modern desk, plant in background",
        "medium shot, person prominently in frame",
        "soft warm natural light from a large window on the left"
    ),
    (
        ["team", "collaborat", "together", "sync", "chain", "spreadsheet", "connect",
         "shared", "real-time", "centrali"],
        "((three professionals)) gathered around a large monitor showing a shared "
        "real-time project board, all pointing at the screen with excited expressions, "
        "modern bright open office behind them",
        "wide medium shot, all three people visible",
        "bright even natural daylight, energetic collaborative mood"
    ),

    # ── ARC 3: RESULTS / METRICS ──────────────────────────────────────────────
    (
        ["jumped", "rose", "increased", "soared", "hit all-time", "all-time high",
         "satisfaction", "score", "rating", "record", "best ever", "highest"],
        "((a proud smiling professional)), standing at a presentation wall, "
        "arm extended pointing to a large upward-trending bar chart, "
        "beaming with confidence, colleagues applauding in the background",
        "wide shot, person on left third of frame, chart on right",
        "bright warm presentation room lighting, optimistic atmosphere"
    ),
    (
        ["dropped", "fell", "reduced", "cut", "down", "saved", "eliminated",
         "percent", "%", "61", "94", "80", "55", "38", "40", "70"],
        "((a satisfied professional)), holding a tablet showing glowing green upward metrics, "
        "leaning back in their chair with a relieved confident smile, "
        "tidy modern office with plants visible behind them",
        "medium close-up, person and tablet both in focus",
        "soft diffused daylight, bright optimistic mood"
    ),
    (
        ["expanded", "opened", "new location", "new market", "growth", "second",
         "launch", "ribbon", "celebrat", "milestone", "achievement"],
        "((a proud professional in business attire)), cutting a red ceremonial ribbon "
        "at a bright new office or store entrance, big genuine smile, "
        "two colleagues clapping behind them, glass-front building in background",
        "wide shot, person centered, ribbon in foreground",
        "warm golden afternoon sunlight, festive celebratory atmosphere"
    ),

    # ── ARC 4: TRANSFORMATION / AFTER STATE ───────────────────────────────────
    (
        ["now", "today", "morning", "spends", "instead", "finally", "no longer",
         "reviewing", "wins", "firefight", "focus", "sync", "works in"],
        "((a calm relaxed professional)), sitting at a minimal tidy desk, "
        "holding a warm coffee mug, glancing at a laptop with a quiet satisfied smile, "
        "soft morning light on their face, small plant on the windowsill beside them",
        "medium shot, person fills left half of frame",
        "warm golden hour morning light streaming in from the right"
    ),
    (
        ["peace", "free", "liberat", "ambition", "mission", "dream", "passion",
         "meaningful", "creative", "vision", "future", "plan"],
        "((a confident professional)), standing at a floor-to-ceiling window, "
        "gazing out at a city skyline with a calm hopeful expression, "
        "arms relaxed, subtle smile",
        "wide shot, person on right third silhouetted against city view",
        "dramatic soft golden backlight from the window, warm city glow"
    ),
]


# ── Prompt engineering ────────────────────────────────────────────────────────
def engineer_prompt_gemini(segment: str, style_key: str, full_text: str, api_key: str) -> str:
    style = STYLES[style_key]
    instruction = (
        "You are an expert Stable Diffusion prompt engineer for a professional sales storyboard.\n\n"
        f'FULL STORY: "{full_text}"\n'
        f'THIS PANEL: "{segment}"\n'
        f'RENDERING STYLE (appended automatically — do NOT write this): {style["suffix"]}\n\n'
        "Write ONLY the SCENE DESCRIPTION for this panel.\n\n"
        "CRITICAL RULES:\n"
        "1. START with the PERSON using double brackets: ((a professional)), ((a team leader)), etc.\n"
        "   This is the most important rule — SD drops humans if they are not the first token.\n"
        "2. Then describe their ACTION and EXPRESSION vividly\n"
        "3. Then describe the ENVIRONMENT briefly — office, desk, background\n"
        "4. End with SHOT TYPE and LIGHTING\n"
        "5. GENDER-NEUTRAL — use 'a professional', 'a leader', never 'she' or 'he'\n"
        "6. NEVER include style words — added automatically\n"
        "7. NO text, signs, logos, watermarks\n"
        "8. Under 200 characters\n\n"
        "GOOD: '((a stressed professional)), head in hands at a cluttered desk, sticky notes everywhere, medium shot, harsh overhead lighting'\n"
        "BAD: 'a clean modern office desk with a laptop' — no person, SD will generate an empty room\n\n"
        "Return ONLY the scene description. No quotes, no labels."
    )
    url  = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={api_key}"
    body = {
        "contents": [{"parts": [{"text": instruction}]}],
        "generationConfig": {"maxOutputTokens": 200, "temperature": 0.65}
    }
    r = requests.post(url, json=body, timeout=30)
    r.raise_for_status()
    scene = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip().strip('"\'')
    return build_final_prompt(scene[:200], style_key)


def engineer_prompt_fallback(segment: str, style_key: str) -> str:
    """
    Score every SCENE_LIBRARY entry against the segment keywords.
    Highest score wins. Gender-neutral, narrative-arc based.
    """
    seg_lower = segment.lower()
    best_scene, best_shot, best_light, best_score = None, None, None, -1

    for (keywords, scene, shot, light) in SCENE_LIBRARY:
        score = sum(1 for kw in keywords if kw in seg_lower)
        if score > best_score:
            best_score, best_scene, best_shot, best_light = score, scene, shot, light

    if best_scene and best_score > 0:
        scene_desc = f"{best_scene}, {best_shot}, {best_light}"
    else:
        # True fallback: person token first, gender-neutral
        stop = {"the","and","was","for","with","that","this","from","our","are",
                "not","but","its","has","been","after","into","their","because"}
        words = [w.strip(".,—\"'") for w in segment.split()
                 if len(w) > 4 and w.lower() not in stop][:4]
        topic = " and ".join(words) if words else "a business challenge"
        scene_desc = (
            f"((a focused professional)), dealing with {topic}, "
            f"determined expression visible on their face, modern office environment behind them, "
            f"medium shot, person fills frame, soft natural side lighting"
        )

    return build_final_prompt(scene_desc, style_key)


# ── Image generation via Stable Horde ────────────────────────────────────────
def generate_image_horde(prompt: str, negative: str, style_key: str) -> str:
    api_key = os.getenv("HORDE_API_KEY", "0000000000")
    headers = {
        "apikey":       api_key,
        "Content-Type": "application/json",
        "Client-Agent": "PitchVisualizer:1.0:github",
    }

    combined = f"{prompt} ### {negative}"

    payload = {
        "prompt": combined,
        "params": {
            "width":            768,
            "height":           448,
            "steps":            40,
            "sampler_name":     "k_dpmpp_2m",
            "cfg_scale":        8.5,     # higher adherence to prompt
            "n":                1,
            "karras":           True,
            "clip_skip":        1,
            "face_restoration": True,    # GFPGAN for clean faces
        },
        "models":          STYLES[style_key]["models"],
        "r2":              True,
        "nsfw":            False,
        "trusted_workers": False,
        "slow_workers":    True,
    }

    r = requests.post(f"{HORDE_API}/generate/async", headers=headers, json=payload, timeout=30)
    r.raise_for_status()
    job_id = r.json()["id"]

    for _ in range(36):
        time.sleep(5)
        check = requests.get(f"{HORDE_API}/generate/check/{job_id}", headers=headers, timeout=15)
        check.raise_for_status()
        data = check.json()
        if data.get("done"):    break
        if data.get("faulted"): raise RuntimeError("Horde job faulted — try again")
    else:
        raise RuntimeError("Generation timed out after 3 minutes")

    result = requests.get(f"{HORDE_API}/generate/status/{job_id}", headers=headers, timeout=30)
    result.raise_for_status()
    generations = result.json().get("generations", [])
    if not generations:
        raise RuntimeError("No image returned from Horde")

    gen = generations[0]
    if "img" in gen and gen["img"].startswith("http"):
        img_resp = requests.get(gen["img"], timeout=60)
        img_resp.raise_for_status()
        b64 = base64.b64encode(img_resp.content).decode()
        ct  = img_resp.headers.get("content-type", "image/webp")
        return f"data:{ct};base64,{b64}"

    return f"data:image/webp;base64,{gen['img']}"


# ── Routes ────────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    style_labels = {k: v["label"] for k, v in STYLES.items()}
    return render_template("index.html", styles=style_labels)


@app.route("/generate", methods=["POST"])
def generate():
    data      = request.get_json(force=True)
    text      = (data.get("text") or "").strip()
    style_key = data.get("style", "digital_art")
    if style_key not in STYLES:
        style_key = "digital_art"

    if not text:
        return Response('data: {"type":"error","message":"No text provided."}\n\n',
                        mimetype="text/event-stream")

    gemini_key = os.getenv("GEMINI_API_KEY")
    segments   = segment_text(text)

    def stream():
        yield f"data: {json.dumps({'type':'start','total':len(segments),'style':style_key})}\n\n"

        for i, segment in enumerate(segments):
            yield f"data: {json.dumps({'type':'processing','index':i,'segment':segment})}\n\n"

            try:
                if gemini_key:
                    prompt = engineer_prompt_gemini(segment, style_key, text, gemini_key)
                    method = "gemini"
                else:
                    prompt = engineer_prompt_fallback(segment, style_key)
                    method = "keyword"
            except Exception:
                prompt = engineer_prompt_fallback(segment, style_key)
                method = "keyword-fallback"

            negative = build_negative(style_key)

            image_url = None
            error     = None
            try:
                image_url = generate_image_horde(prompt, negative, style_key)
            except Exception as e:
                error = str(e)

            yield f"data: {json.dumps({'type':'panel','index':i,'original_text':segment,'enhanced_prompt':prompt,'prompt_method':method,'image_url':image_url,'error':error})}\n\n"

        yield f"data: {json.dumps({'type':'done'})}\n\n"

    return Response(
        stream_with_context(stream()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


if __name__ == "__main__":
    app.run(debug=True, threaded=True)

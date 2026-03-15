# 🎬 The Pitch Visualizer — From Words to Storyboard

**Challenge 2 Submission**

---

## 📌 What I Built

The Pitch Visualizer is a web application I built that takes any sales narrative or customer success story as plain text input and automatically generates a multi-panel visual storyboard from it — one image per scene, displayed panel by panel in real time.

The core idea is to eliminate the manual effort of translating a written pitch into visual content. You paste your story, pick a visual style, hit Generate, and watch the storyboard build itself scene by scene — each panel showing an AI-generated image matched to that moment in the narrative, with the engineered prompt visible for transparency.

### What it can do

| Requirement | Status | How I implemented it |
|---|---|---|
| Text input | ✅ | Textarea with a sample story loader |
| Narrative segmentation (≥ 3 scenes) | ✅ | NLTK `sent_tokenize` with 3-tier fallback |
| Intelligent prompt engineering | ✅ | Narrative-arc keyword library + optional Gemini LLM |
| Image generation | ✅ | Stable Horde (free, community-powered Stable Diffusion) |
| HTML storyboard presentation | ✅ | Responsive panel grid with captions |
| **Bonus** — Style consistency across panels | ✅ | Single model locked per style, suffix appended to every prompt |
| **Bonus** — User-selectable visual styles | ✅ | Digital Art · Photorealistic · Watercolor · Corporate · Cinematic |
| **Bonus** — LLM-powered prompt refinement | ✅ | Google Gemini 1.5 Flash engineers each scene description |
| **Bonus** — Dynamic panel-by-panel UI | ✅ | Server-Sent Events, skeleton loaders, staggered reveal animations |

---

## 🗂 Project Structure

```
pitch-visualizer/
├── app.py                  # Flask backend — segmentation, prompt engineering, image gen, SSE
├── templates/
│   └── index.html          # Single-page UI — input form, style selector, animated storyboard
├── requirements.txt        # Python dependencies
├── .env          
├── .gitignore
└── README.md
```

---

## 🚀 Setup & Running the App

### What you need
- Python 3.10 or higher
- A **Stable Horde account** (free) — for image generation
- A **Google Gemini API key** (free, optional) — for better prompt engineering

> Both services are completely free. No credit card required for either.

---

### Step 1 — Get your API keys

**Stable Horde key (image generation — free)**
1. Go to [stablehorde.net](https://stablehorde.net) and click **Register**
2. Verify your email and log in
3. Go to your profile → copy your **API Key**

> Using a registered key gives you priority in the generation queue. Without it the app still works but waits longer.

**Google Gemini key (prompt engineering — free, optional)**
1. Go to [aistudio.google.com](https://aistudio.google.com)
2. Sign in with any Google account
3. Click **Get API Key** → **Create API key**
4. Copy the key (starts with `AIza...`)

> The app works without the Gemini key — it falls back to keyword-based prompt engineering. But with Gemini, each scene prompt is much richer and more contextually accurate.

---

### Step 2 — Clone the repository

```bash
git clone https://github.com/<your-username>/pitch-visualizer.git
cd pitch-visualizer
```

---

### Step 3 — Create a virtual environment

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
```

---

### Step 4 — Install dependencies

```bash
pip install -r requirements.txt
```

This installs Flask, Requests, python-dotenv, and NLTK. NLTK tokenization data downloads automatically on first run.

---

### Step 5 — Configure your API keys

```bash
cp .env.example .env
```

Open `.env` in any text editor and fill in your keys:

```
HORDE_API_KEY=your_key_here       # From stablehorde.net
GEMINI_API_KEY=AIza...            # From aistudio.google.com (optional but recommended)
```

> **Important:** Never commit your `.env` file. It is already listed in `.gitignore` so it will not be pushed to GitHub accidentally. For any deployment, set these as environment variables in your hosting platform instead.

---

### Step 6 — Run the app

```bash
python app.py
```

Open your browser and go to `http://127.0.0.1:5000`

> **Note on generation time:** Each image takes 1–3 minutes because Stable Horde queues jobs across community-contributed GPUs. Panels appear one by one as they complete — which makes for a nice reveal effect in demos.

---

## 🎯 How It Works — Full Pipeline

```
User pastes narrative text
         │
         ▼
1. TEXT SEGMENTATION
   NLTK sent_tokenize → regex fallback → semicolon split → word-chunk fallback
   Guarantees ≥ 3 segments regardless of input format
         │
         ▼
2. PROMPT ENGINEERING (per segment)
   Narrative-arc keyword scoring → picks best scene from library
   OR Gemini 1.5 Flash writes a custom scene description
   → Assembled as: ((person)), action, environment, shot type, lighting, [style suffix]
         │
         ▼
3. IMAGE GENERATION
   Stable Horde async job → poll until done → fetch base64 result
   Style-specific model, 40 steps, cfg_scale 8.5, face restoration enabled
         │
         ▼
4. SSE STREAM TO BROWSER
   Each panel revealed as its image completes
   Skeleton shimmer while waiting, staggered animation on reveal
```

---

## 💡 Design Choices & Prompt Engineering Methodology

### Why Stable Horde?

I initially tried DALL-E 3 (requires paid OpenAI credits) and Hugging Face Inference API (the free models I needed kept returning 404/410/500 errors as they got removed). I settled on Stable Horde because it is genuinely free with no credit card required, supports async job submission with polling, and lets me specify exactly which Stable Diffusion model to use per style — which turned out to be critical for visual consistency.

---

### Why one model locked per style?

Early on I gave Horde a list of models to pick from. The problem was that different panels would get assigned to different workers running different models, so Scene 1 might come back as a cartoon and Scene 2 as a photograph even when the user had selected "Digital Art". Locking to a single model per style fixed this completely:

| Style | Model |
|---|---|
| Digital Art | Dreamshaper |
| Watercolor | Dreamshaper |
| Photorealistic | AbsoluteReality |
| Cinematic | AbsoluteReality |
| Corporate | Deliberate |

---

### Scene-first, style-last prompt structure

This was the most important thing I learned through trial and error. My early prompts looked like:

```
watercolor illustration, soft brushwork, bakery owner at counter...
```

The problem: Stable Diffusion's CLIP encoder weights earlier tokens more heavily. When I led with style keywords like "watercolor illustration", the model interpreted that as the *subject* and generated scenes of someone doing watercolor painting rather than a bakery scene rendered in watercolor style. Inverting the structure fixed it:

```
((a stressed bakery owner)) at a cluttered counter, handwritten order slips everywhere,
medium shot, harsh overhead lighting, watercolor painting, soft wet washes...
```

Scene description first so SD anchors on the right subject. Style suffix last so it controls *how* to render rather than *what* to draw.

---

### The `((double bracket))` person-first rule

A recurring bug was SD generating empty rooms or desks with no person in them, even when the prompt clearly described a human. The cause: when the scene description is long — office, desk, plant, laptop, coffee mug, window, morning light — the person token gets diluted. Wrapping the subject in `((double brackets))` increases its CLIP attention weight, making the human the compositional anchor. Every scene in my library opens with `((a professional))` or `((three professionals))`.

---

### Narrative-arc scene library

Instead of hardcoding bakery-specific scenes I redesigned the keyword library around four universal narrative arcs that appear in virtually any B2B success story:

- **Arc 1 — Problem:** Stress, overwhelm, manual processes, chaos
- **Arc 2 — Adoption:** Switching tools, integrating platforms, team collaborating  
- **Arc 3 — Results:** Metrics improving, milestones, celebrations
- **Arc 4 — Transformation:** Peaceful "after" state, new possibilities

Each arc has multiple entries scored by keyword frequency. The highest-scoring entry wins. This means the same pipeline works correctly for a bakery story, a marketing agency story, a healthcare story, or a logistics story without any code changes.

---

### Per-style negative prompts

Each visual style has its own negative prompt on top of the universal negative. For example Watercolor negates `"photograph, digital art, sharp hard edges, 3D render"` to actively push the model away from realism. Digital Art negates `"photograph, realistic skin, photorealistic"` and also adds `NOT photorealistic, NOT photograph` to the positive prompt for extra weight. This was necessary because most Horde models default toward realism unless explicitly blocked.

---

### Gemini for LLM-powered prompt engineering

When a Gemini API key is present, instead of the keyword library I send the full narrative context and the current segment to Gemini 1.5 Flash with a detailed instruction: write the scene description only — no style keywords, no quality boosters, no generic phrases. Style suffix is appended automatically. This produces much more contextually accurate prompts because Gemini understands the narrative arc and can write a description specific to that exact story moment rather than pattern-matching keywords.

---

### Server-Sent Events for the streaming UI

I used SSE instead of WebSockets because it is simpler — no library required, works over plain HTTP, and suits this use case perfectly since communication is one-directional. The `/generate` endpoint streams events: `start` (pre-creates skeleton cards), `processing` (updates skeleton label), `panel` (fills in the image), and `done` (unlocks the Generate button). The skeleton shimmer animations keep the UI lively during the 1–3 minute wait.

---

## ⚠️ Known Limitations

- Generation takes 1–3 minutes per panel due to the Stable Horde community queue
- The keyword scene library is tuned for B2B business narratives — very abstract stories may fall through to the generic fallback
- Stable Horde model availability varies; if a preferred model has no workers online, Horde falls back to the next model in the list

---


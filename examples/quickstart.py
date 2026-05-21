"""
Quickstart example — influencer-ai package
Run from the repo root after: pip install -e .
Credentials are loaded from .env automatically.
"""
import logging
from influencer_ai import Influencer

logging.basicConfig(level=logging.INFO)

# ── 1. Initialize ─────────────────────────────────────────────────────────────
# All credentials are read from .env if not passed explicitly
kai = Influencer()

# ── 2. Define persona ─────────────────────────────────────────────────────────
kai.set_persona(
    name="Kai",
    gender="female",
    age=24,
    niche="fitness & lifestyle",
    tone="energetic and motivating",
    language="en",
    # Up to 5 reference images — the model will keep the influencer's look
    # consistent across all posts. Latest 5 generated posts are added automatically.
    sample_images=[
        # Replace with real URLs of your influencer's reference photos
        "https://res.cloudinary.com/demo/image/upload/sample.jpg",
    ],
)

# ── 3. Post a Reel (AI-generated via two-step pipeline) ───────────────────────
print("\n--- Posting Reel ---")
result = kai.post_reel(
    prompt="Dancing in vibrant Navratri attire in a beautifully decorated hall",
    caption="auto",
    hashtags=["#navratri", "#dance", "#festivities", "#reels"],
    improve_prompt=True,   # LLM enhances the prompt before sending to Kie
    duration=15,
    resolution="720p",
)
print("Reel posted:", result)

# ── 4. Post a single AI-generated image ───────────────────────────────────────
print("\n--- Posting Image ---")
result = kai.post_image(
    prompt="Sitting in a cosy café, morning coffee, warm sunlight",
    caption="auto",
    hashtags=["#morningvibes", "#coffeetime"],
)
print("Image posted:", result)

# ── 5. Post a carousel (AI-generates each slide, same theme throughout) ───────
print("\n--- Posting Carousel ---")
result = kai.post_carousel(
    prompts=[
        "At the entrance of Taj Mahal at sunrise, excited expression",
        "Close-up selfie with Taj Mahal in background, smiling",
        "Walking along the reflecting pool, same outfit",
    ],
    caption="auto",
    hashtags=["#tajmahal", "#travel", "#agra"],
)
print("Carousel posted:", result)

# ── 6. Schedule a future post ─────────────────────────────────────────────────
print("\n--- Scheduling a post ---")
result = kai.post_image(
    prompt="Sunset beach yoga, golden hour, peaceful",
    caption="Finding my zen 🧘‍♀️✨",
    hashtags=["#yoga", "#beachlife"],
    schedule="2025-12-01 07:00",
)
print("Scheduled:", result)

# ── 7. Check credits ──────────────────────────────────────────────────────────
credits = kai.get_credits()
print(f"\nKie.ai credits remaining: {credits}")

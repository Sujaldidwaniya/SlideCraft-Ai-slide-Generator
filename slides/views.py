from django.shortcuts import render
import json
import random
import string

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.decorators import login_required

from google import genai
from google.genai import types

from .models import SharedSlides

from dotenv import load_dotenv
import os

load_dotenv()

client = genai.Client(api_key=os.environ.get('GOOGLE_API_KEY'))

# Text-only model. This is free-tier friendly (no billing needed for
# reasonable usage), unlike the image-generation models which require a
# paid/billed API key.
TEXT_MODEL = "gemini-2.5-flash"

# The fixed 8-slide structure every deck follows.
SECTIONS = [
    "Title",
    "Introduction",
    "Key Concepts",
    "Current Applications",
    "Benefits",
    "Challenges",
    "Future Trends",
    "Conclusion & Key Takeaways",
]

# Between this many slides (inclusive) get a reserved bottom-right image
# placeholder box, chosen at random each time a deck is generated.
MIN_IMAGE_SLIDES = 3
MAX_IMAGE_SLIDES = 6


# Create your views here.
@login_required
def slide_builder(request):
    return render(request, 'slide_builder.html')


def _make_code(length=6):
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=length))


@csrf_exempt
@login_required
def share_slides(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Only POST allowed'}, status=405)
    try:
        body = json.loads(request.body.decode('utf-8'))
        slides = body.get('slides', [])
    except:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)

    code = _make_code()
    while SharedSlides.objects.filter(share_code=code).exists():
        code = _make_code()
    SharedSlides.objects.create(share_code=code, slides_json=slides)

    return JsonResponse({'code': code})


def view_shared(request, code):
    try:
        record = SharedSlides.objects.get(share_code=code)
    except SharedSlides.DoesNotExist:
        return render(request, 'not_found.html')

    return render(request, "slide_builder.html", {"shared_slides": json.dumps(record.slides_json)})


def _assign_image_placeholders(slides: list[dict]) -> list[dict]:
    """Randomly picks between MIN_IMAGE_SLIDES and MAX_IMAGE_SLIDES slides
    (out of all slides) to reserve a small bottom-right corner space for a
    user-added image later."""
    count = random.randint(MIN_IMAGE_SLIDES, min(MAX_IMAGE_SLIDES, len(slides)))
    chosen = set(random.sample(range(len(slides)), count))
    for idx, slide in enumerate(slides):
        slide["has_image_placeholder"] = idx in chosen
    return slides


def _fallback_slides(topic: str) -> list[dict]:
    """Used only if the Gemini call fails for some reason, so the app
    never leaves the user with an empty deck."""
    generic = {
        "Title": {
            "definition": f"{topic} — a quick, structured overview of what it is "
                           f"and why it matters. This deck walks through the essentials.",
            "bullets": [
                "A beginner-friendly walkthrough of the topic.",
                "Covers concepts, applications, benefits and challenges.",
                "Ends with future trends and key takeaways.",
                "Designed to be quick to read and easy to present.",
                "No prior expertise required to follow along.",
            ],
        },
        "Introduction": {
            "definition": f"{topic} is an important and widely discussed subject today. "
                           "This section sets the stage for the rest of the deck.",
            "bullets": [
                f"What {topic} is, in simple terms.",
                "Why it's relevant right now.",
                "Who typically uses or benefits from it.",
                "A short history or background, if useful.",
                "What the rest of this deck will cover.",
            ],
        },
        "Key Concepts": {
            "definition": f"The fundamental ideas and terminology behind {topic}, "
                           "explained simply so the rest of the deck makes sense.",
            "bullets": [
                "Core definition of the main concept.",
                "Key terminology you should know.",
                "How the main components fit together.",
                "A simple analogy to aid understanding.",
                "Common misconceptions, clarified.",
            ],
        },
        "Current Applications": {
            "definition": f"Real-world ways {topic} is being used today across "
                           "different industries and everyday scenarios.",
            "bullets": [
                "Industry use case #1.",
                "Industry use case #2.",
                "Everyday / consumer-facing example.",
                "Notable companies or products using it.",
                "Scale of adoption today.",
            ],
        },
        "Benefits": {
            "definition": f"The main advantages {topic} offers, and why "
                           "people and organizations are adopting it.",
            "bullets": [
                "Improves efficiency and saves time.",
                "Opens up new possibilities that weren't feasible before.",
                "Scales well and reduces manual effort.",
                "Often reduces cost in the long run.",
                "Improves accuracy or consistency of outcomes.",
            ],
        },
        "Challenges": {
            "definition": f"The main limitations and open problems that still "
                           f"make {topic} difficult in practice.",
            "bullets": [
                "Technical limitations that still need solving.",
                "Cost, complexity, or adoption barriers.",
                "Ethical, safety, or regulatory concerns.",
                "Skill or knowledge gaps needed to use it well.",
                "Risks if implemented poorly.",
            ],
        },
        "Future Trends": {
            "definition": f"Where {topic} is likely headed next, based on "
                           "current research directions and industry momentum.",
            "bullets": [
                "Where research and development are heading next.",
                "Emerging tools and techniques to watch.",
                "Predicted impact over the next few years.",
                "Areas likely to see the fastest growth.",
                "How this could reshape related fields.",
            ],
        },
        "Conclusion & Key Takeaways": {
            "definition": f"{topic} is a fast-moving, high-impact area worth "
                           "understanding — here's a quick recap of what matters most.",
            "bullets": [
                f"{topic} is a fast-moving, high-impact area.",
                "Understanding the basics helps you keep up with it.",
                "Benefits are significant, but challenges remain.",
                "Future developments will likely address current gaps.",
                "Keep learning — this space keeps evolving quickly.",
            ],
        },
    }

    slides = []
    for idx, section in enumerate(SECTIONS):
        content = generic.get(section, {"definition": "", "bullets": []})
        slides.append({
            "id": idx,
            "section": section,
            "title": topic.title() if section == "Title" else section,
            "definition": content["definition"],
            "bullets": content["bullets"],
        })
    return _assign_image_placeholders(slides)


def _generate_slide_content(topic: str) -> list[dict]:
    """Single Gemini call that returns text content for all 8 slides:
    Title, Introduction, Key Concepts, Current Applications, Benefits,
    Challenges, Future Trends, Conclusion & Key Takeaways.
    """

    prompt = f"""
You are creating the text content for an 8-slide presentation deck on the topic: "{topic}".

The slides MUST be in this exact order and use these exact section names:
1. Title
2. Introduction
3. Key Concepts
4. Current Applications
5. Benefits
6. Challenges
7. Future Trends
8. Conclusion & Key Takeaways

Rules for EVERY one of the 8 slides, including the Title slide:
- "title": for the Title slide, a short punchy presentation title based on the topic.
  For all other slides, this equals the section name.
- "definition": exactly 2 short lines (about 1-2 sentences total) that define or summarize
  what this slide's topic/section means in the context of "{topic}".
- "bullets": exactly 5 concise, informative, presentation-style bullet points (not full
  paragraphs) expanding on this slide's section. Where useful, include short definitions
  of key terms (e.g. "Term — a short definition.").

Keep language beginner-friendly and clear.

Return ONLY valid JSON, no markdown fences, no commentary, in exactly this structure:

{{
  "slides": [
    {{"section": "Title", "title": "...", "definition": "...", "bullets": ["...", "...", "...", "...", "..."]}},
    {{"section": "Introduction", "title": "Introduction", "definition": "...", "bullets": ["...", "...", "...", "...", "..."]}},
    {{"section": "Key Concepts", "title": "Key Concepts", "definition": "...", "bullets": ["...", "...", "...", "...", "..."]}},
    {{"section": "Current Applications", "title": "Current Applications", "definition": "...", "bullets": ["...", "...", "...", "...", "..."]}},
    {{"section": "Benefits", "title": "Benefits", "definition": "...", "bullets": ["...", "...", "...", "...", "..."]}},
    {{"section": "Challenges", "title": "Challenges", "definition": "...", "bullets": ["...", "...", "...", "...", "..."]}},
    {{"section": "Future Trends", "title": "Future Trends", "definition": "...", "bullets": ["...", "...", "...", "...", "..."]}},
    {{"section": "Conclusion & Key Takeaways", "title": "Conclusion & Key Takeaways", "definition": "...", "bullets": ["...", "...", "...", "...", "..."]}}
  ]
}}
"""

    try:
        response = client.models.generate_content(
            model=TEXT_MODEL,
            contents=[{"text": prompt}],
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )

        raw = ""
        for part in response.parts:
            if part.text:
                raw += part.text.strip()

        print("Raw slide content response:", raw[:500])

        data = json.loads(raw)
        raw_slides = data.get("slides", [])

        if len(raw_slides) == len(SECTIONS):
            slides = []
            for idx, s in enumerate(raw_slides):
                slides.append({
                    "id": idx,
                    "section": s.get("section", SECTIONS[idx]),
                    "title": s.get("title") or SECTIONS[idx],
                    "definition": s.get("definition", ""),
                    "bullets": (s.get("bullets", []) or [])[:5],
                })
            return _assign_image_placeholders(slides)

    except Exception as e:
        print("Slide content generation failed:", e)

    return _fallback_slides(topic)


@csrf_exempt
@login_required
def generate_slides(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Only POST allowed'}, status=405)

    try:
        body = json.loads(request.body.decode('utf-8'))
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)

    topic = (body.get('topic') or '').strip()
    if not topic:
        topic = "Random topic"

    print(f"Topic from client: {topic}")

    slides = _generate_slide_content(topic)
    print("Generated slides:", slides)

    return JsonResponse({"slides": slides})

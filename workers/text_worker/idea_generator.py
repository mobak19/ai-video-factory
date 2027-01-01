"""Batch idea generator capable of seeding 1,000+ deduplicated video ideas."""

from __future__ import annotations

from typing import List

from app.schemas.schemas import IdeaCreate

TOPIC_TEMPLATES = [
    ("Why {subject} Happens Faster Than You Think", "Explains the hidden physics behind {subject}."),
    ("The Forgotten Story of {subject}", "A 60-second look at how {subject} changed history."),
    ("How {subject} Actually Works Inside", "Breaks down {subject} with clear visual metaphors."),
    ("3 Surprising Facts About {subject}", "Highlights verified, lesser-known details of {subject}."),
    ("What Happens If {subject} Stops Tomorrow", "Explores the real-world consequences of {subject}."),
    ("The Strange Math Behind {subject}", "Reveals the surprising numbers governing {subject}."),
    ("How Engineers Solved {subject}", "Shows the clever design breakthroughs behind {subject}."),
    ("Why Nobody Talks About {subject}", "Uncovers an overlooked aspect of {subject}."),
    ("Can {subject} Survive Extreme Conditions", "Tests the limits of {subject} in extreme environments."),
    ("From Ancient Myth to {subject}", "Traces how early ideas evolved into {subject}."),
    ("One Tiny Flaw in {subject}", "Examines a subtle edge case in {subject}."),
    ("How Nature Invented {subject} First", "Compares human tech with natural {subject}."),
    ("Inside the Secret Physics of {subject}", "Explores the forces driving {subject}."),
    ("What {subject} Looks Like Under a Microscope", "Reveals hidden structure in {subject}."),
]

SUBJECT_SEEDS = {
    "Science": ["Bioluminescence", "Superconductors", "Quantum Tunneling", "Glass Bending", "Icebergs Floating", "Sound Waves", "Static Electricity", "Photosynthesis", "CRISPR", "Crystal Growth"],
    "Technology": ["Fiber Optics", "GPS Satellites", "Solid State Drives", "E-Ink Displays", "Noise Cancellation", "LIDAR Mapping", "Capacitive Touchscreens", "Li-Ion Batteries", "QR Codes", "Transistors"],
    "Space": ["Neutron Stars", "Lagrange Points", "Solar Flares", "Saturn Rings", "Voyager 1", "Tidal Locking", "Red Dwarfs", "Gravitational Lensing", "Kuiper Belt", "Martian Dust"],
    "Nature": ["Monarch Migration", "Mycelium Networks", "Tardigrades", "Coral Bleaching", "Leafcutter Ants", "Mangrove Roots", "Octopus Camouflage", "Arctic Foxes", "Whale Songs", "Baobab Trees"],
    "History": ["Roman Concrete", "Antikythera Mechanism", "Silk Road", "Printing Press", "Library of Alexandria", "Polynesian Wayfinding", "Bronze Age", "Sundials", "Aqueducts", "Paper Money"],
    "Engineering": ["Suspension Bridges", "Canal Locks", "Jet Turbines", "Earthquake Dampers", "Wind Turbines", "Bullet Trains", "Submarine Ballast", "Dam Spillways", "Gyroscopes", "Heat Pipes"],
    "Psychology": ["Confirmation Bias", "Spacing Effect", "Circadian Rhythm", "Flow State", "Anchoring Bias", "Zeigarnik Effect", "Decision Fatigue", "Chunking Memory", "Color Perception", "Patternicity"],
    "Geography": ["Mariana Trench", "Dead Sea", "Atacama Desert", "Gulf Stream", "Ring of Fire", "Fjord Formation", "Amazon Basin", "Rift Valley", "Monsoon Winds", "Permafrost"],
    "Education": ["Feynman Technique", "Pomodoro Method", "Active Recall", "Socratic Method", "Mind Mapping", "Interleaving", "Dual Coding", "Retrieval Practice", "Cornell Notes", "Metacognition"],
    "General Knowledge": ["Leap Years", "Time Zones", "Metric System", "Compass Navigation", "Morse Code", "Barcodes", "Traffic Signals", "Shipping Containers", "Lightning Rods", "Optical Illusions"],
}


async def generate_idea_batch(categories: List[str], count_per_category: int = 10) -> List[IdeaCreate]:
    """Generate a deterministic, high-variety batch of video ideas across categories."""
    ideas: List[IdeaCreate] = []
    for cat in categories:
        subjects = SUBJECT_SEEDS.get(cat, [f"{cat} Concept {i}" for i in range(1, 15)])
        idx = 0
        generated_for_cat = 0
        while generated_for_cat < count_per_category:
            subj = subjects[idx % len(subjects)]
            tmpl_title, tmpl_desc = TOPIC_TEMPLATES[(idx // len(subjects)) % len(TOPIC_TEMPLATES)]
            suffix = "" if idx < len(subjects) * len(TOPIC_TEMPLATES) else f" (Part {(idx // (len(subjects) * len(TOPIC_TEMPLATES))) + 1})"
            topic = tmpl_title.format(subject=subj) + suffix
            ideas.append(
                IdeaCreate(
                    topic=topic,
                    category=cat,
                    description=tmpl_desc.format(subject=subj),
                    suggested_hook=f"Most people overlook this about {subj}.",
                    priority=5 + (generated_for_cat % 5),
                    estimated_duration=60,
                    source="ai_batch_generator",
                    tags=[cat.lower(), subj.lower().replace(" ", "_")],
                )
            )
            idx += 1
            generated_for_cat += 1
    return ideas

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime
from dateutil.parser import parse as parse_date
from collections import Counter
import math

app = FastAPI(title="ReviewGuard API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["POST", "GET"],
    allow_headers=["*"],
)

class ReviewDate(BaseModel):
    date_str: str
    rating: Optional[float] = None

class BurstRequest(BaseModel):
    reviews: List[ReviewDate]
    product_name: Optional[str] = ""

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/analyze/burst")
def analyze_burst(req: BurstRequest):
    """Detect if many reviews appeared in a suspicious short window."""
    if len(req.reviews) < 5:
        return {"burst_detected": False, "burst_score": 0.0, "details": []}

    # Parse dates
    dated = []
    for r in req.reviews:
        try:
            dt = parse_date(r.date_str)
            dated.append({"dt": dt, "rating": r.rating})
        except:
            continue

    if not dated:
        return {"burst_detected": False, "burst_score": 0.0, "details": []}

    dated.sort(key=lambda x: x["dt"])
    total = len(dated)

    # Count reviews per day
    day_counts = Counter(d["dt"].date().isoformat() for d in dated)
    max_in_day = max(day_counts.values())
    avg_per_day = total / max(len(day_counts), 1)

    # Count reviews per week
    week_counts = Counter(
        f"{d['dt'].isocalendar()[0]}-W{d['dt'].isocalendar()[1]}"
        for d in dated
    )
    max_in_week = max(week_counts.values())

    # 5-star ratio during burst days (top 3 busiest days)
    top_days = sorted(day_counts, key=day_counts.get, reverse=True)[:3]
    burst_reviews = [d for d in dated if d["dt"].date().isoformat() in top_days]
    five_star_burst = sum(1 for d in burst_reviews if d.get("rating") == 5.0)
    five_star_ratio = five_star_burst / max(len(burst_reviews), 1)

    # Burst score: normalized 0–1
    day_spike_ratio = max_in_day / max(avg_per_day, 1)
    week_spike_ratio = max_in_week / max(total * 0.15, 1)  # 15% of total in one week = suspicious

    burst_score = min(1.0, (
        0.4 * min(day_spike_ratio / 10, 1.0) +
        0.3 * min(week_spike_ratio, 1.0) +
        0.3 * five_star_ratio
    ))

    burst_detected = burst_score > 0.45

    details = []
    if max_in_day > avg_per_day * 3:
        details.append(f"{max_in_day} reviews in a single day (avg {avg_per_day:.1f}/day)")
    if five_star_ratio > 0.8 and len(burst_reviews) > 5:
        details.append(f"{five_star_ratio*100:.0f}% 5-star reviews during peak period")
    if max_in_week > total * 0.4:
        details.append(f"{max_in_week} of {total} reviews in a single week")

    return {
        "burst_detected": burst_detected,
        "burst_score": round(burst_score, 3),
        "max_reviews_per_day": max_in_day,
        "max_reviews_per_week": max_in_week,
        "total_reviews": total,
        "details": details
    }
"""Report summary and session quality. Derived from stored records, with no model."""

import math
import statistics


def spread(numbers):
    a = sorted(numbers)
    return dict(
        count=len(a),
        median=round(statistics.median(a), 1) if a else None,
        p95=round(a[math.ceil(0.95 * len(a)) - 1], 1) if a else None,
    )


def overview(s, rubric, turns, report):
    """Group criteria by proposed level. This never recommends a decision."""
    if not report:
        return None
    groups = dict(strengths=[], partial=[], concerns=[], unassessed=[])
    for i, (q, item) in enumerate(zip(rubric["questions"], report["items"])):
        name = {2: "strengths", 1: "partial", 0: "concerns", None: "unassessed"}
        groups[name[item["level"]]].append(
            dict(question=i, criterion=q["criterion"], reason=item["reason"])
        )
    total = len(report["items"])
    assessed = total - len(groups["unassessed"])
    answers = [t for t in turns if t["speaker"] == "candidate"]
    cautions = []
    if s.get("end") != "Completed":
        cautions.append(f"The interview ended early ({s.get('end')}).")
    if groups["unassessed"]:
        cautions.append(f"{total - assessed} of {total} questions have no rating.")
    disputed = sum(t["quality"] == "disputed" for t in answers)
    if disputed:
        cautions.append(f"The candidate disputed {disputed} transcript item(s).")
    partly = sum(
        item["level"] is not None and bool(item.get("left_out"))
        for item in report["items"]
    )
    if partly:
        cautions.append(
            f"{partly} rating(s) leave out a disputed or cut-off answer. "
            "Read the full transcript for those questions."
        )
    errors = sum(bool(t.get("model_error")) for t in answers)
    if errors:
        cautions.append(f"{errors} possible follow-up(s) skipped after model errors.")
    share = assessed / total if total else 0
    confidence = (
        "High"
        if not cautions
        else "Medium"
        if share >= 0.6 and s.get("end") == "Completed"
        else "Low"
    )
    return dict(
        **groups,
        assessed=assessed,
        total=total,
        confidence=confidence,
        cautions=cautions,
    )


def quality(s, turns):
    """Conversation health for one session."""
    actions = [t.get("action") for t in turns]
    return dict(
        **{k: spread(s.get(k, [])) for k in ("reply", "interrupt", "stt", "tts")},
        analysis=spread([t["model_ms"] for t in turns if "model_ms" in t]),
        repeats=actions.count("REPEAT"),
        checkins=actions.count("CHECKIN") + actions.count("NUDGE"),
        followups=actions.count("PROBE"),
        errors=sum(bool(t.get("model_error")) for t in turns),
    )


def integrity(s, turns):
    """Context for the reviewer. These observations never reach the evaluator."""
    signals = s.get("signals", [])
    away = [x for x in signals if x["kind"] == "hidden"]
    return dict(
        away=len(away),
        away_seconds=round(sum(x["ms"] for x in away) / 1000),
        reloads=sum(x["kind"] == "reload" for x in signals),
        captions=bool(s.get("captions")),
        pastes=sum(x["kind"] == "paste" for x in signals),
        delay=spread([t["delay"] for t in turns if t.get("delay") is not None]),
        events=signals,
    )

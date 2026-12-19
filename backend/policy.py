"""Deterministic turn policy. The model classifies, this module decides."""

import re
from difflib import SequenceMatcher
from types import SimpleNamespace

CLOSING_SECONDS = 20
MAX_UNCLEAR = 2
MAX_CHECKINS = 2

LEAD = (
    r"(?:(?:sorry|please|um+|uh+|hey|hi|well|yeah|yes|no|okay|ok|actually|wait"
    r"|excuse me|im sorry|i am sorry) )*"
)
TAIL = r"(?: (?:please|again|once more|one more time|now|here|thanks|thank you))*"
WANT = r"(?:(?:can|could|shall) (?:we|you|i) |lets |id like to |i (?:want|would like) to )?"
REPEAT = (
    r"(?:(?:can|could|would|will) you )?(?:please )?"
    r"(?:repeat(?: (?:that|it|yourself|this|the question))?"
    r"|(?:say|ask) (?:that|it|the question)(?: again| once more| one more time))"
    r"|pardon(?: me)?|come again|what was (?:that|the question)"
    r"|i (?:didnt|did not|couldnt|could not|cant) (?:hear|catch|get)"
    r" (?:that|it|you|the question|what you said)"
)
STOP = r"(?:stop|quit)(?: (?:the|this) interview)?|(?:end|exit|leave) (?:the|this) interview"
SKIP = (
    r"(?:skip|pass)(?: (?:it|this|that|this one|this question|the question))?"
    r"|(?:move on|go on|go)(?: to)?(?: the)? next(?: question| one)?|move on|next question"
)
WAIT = (
    r"(?:a|one|just a|just one|give me a|give me one) (?:second|sec|moment|minute)"
    r"|(?:please )?(?:wait|hold on)"
    r"|(?:(?:can|could) (?:you|i) )?(?:please )?(?:give me|i need|have|take)"
    r" (?:a |some |a few |a couple of |\w+ )?(?:more )?"
    r"(?:seconds|minutes|moments|time)(?: to think)?"
    r"|let me think(?: about (?:it|that|this))?"
    r"(?: for (?:a |one )?(?:second|sec|moment|minute|bit))?"
)
CANNOT = (
    r"(?:i )?(?:really |honestly |just )?(?:dont|do not) (?:really )?know"
    r"(?: (?:the answer|this|that|it|about (?:this|that|it)))?(?: to (?:this|that))?"
    r"|i (?:cant|cannot|can not|am unable to|am not able to|wont be able to)"
    r" (?:really )?(?:answer|say|do)(?: (?:this|that|it))?(?: (?:one|questions?))?"
    r"|(?:i have |ive got )?no (?:idea|clue)(?: about (?:this|that|it))?(?: (?:one|question))?"
    r"|(?:im |i am )?not (?:really )?sure(?: about (?:this|that|it))?(?: (?:one|question))?"
)
FILLER = (
    r"um+|uh+|hm+|mm+|mhm|mm hm|ah+|er+|okay|ok|yeah|yes|yep|right|sure|alright|all right"
    r"|so|well|got it|i see|i understand|hello|hi|excuse me|thanks|thank you|good question|"
    + WAIT
)
YES = r"(?:yes|yeah|yep|yup|sure|correct|i do|please do|end it|stop it|okay|ok|right)"
NO = r"(?:no|nope|nah|not really|nothing(?: else| more)?|thats all|thats it|continue|keep going|carry on)"


def normal(text):
    text = re.sub(r"['’]", "", text.lower())
    return " ".join(re.sub(r"[^\w]+", " ", text).split())


def quick(text, last=None):
    """Recognize whole-utterance commands without a model.

    Full matches only, so an answer that mentions stopping or repeating something
    still reaches the classifier.
    """
    s = normal(text)

    def full(pattern):
        return re.fullmatch(pattern, s) is not None

    if not s:
        return "filler"
    if last == "PROBE" and full(r"(?:(?:yes|yeah|yep|correct|i do|i would) ?)+"):
        return None  # A short answer to a follow-up, not a backchannel.
    if full(f"{LEAD}(?:{REPEAT}){TAIL}"):
        return "repeat"
    if last == "CONFIRM":
        if full(f"(?:{YES} ?)+{TAIL}"):
            return "stop"
        if full(f"(?:{LEAD})?{NO}(?: {NO})*{TAIL}"):
            return "continue"
    if full(f"{LEAD}{WANT}(?:{STOP}){TAIL}"):
        return "stop"
    if full(f"{LEAD}{WANT}(?:{SKIP}){TAIL}"):
        return "skip"
    if full(f"{LEAD}(?:{CANNOT})(?: (?:{CANNOT}|sorry|honestly|{SKIP}))*{TAIL}"):
        return "pass"
    if last in ("NUDGE", "CHECKIN") and full(f"(?:{LEAD})?{NO}(?: {NO})*{TAIL}"):
        return "skip"
    if full(f"(?:{FILLER})(?: (?:{FILLER}))*"):
        return "filler"
    return None


def local(intent):
    return SimpleNamespace(intent=intent, coverage="none", gaps=[])


def waiting(text):
    """The candidate has asked for time to think."""
    return re.search(WAIT, normal(text)) is not None


def echo(text, prompt):
    """The words are the interviewer's own, picked up from a loudspeaker."""
    heard, spoken = normal(text).split(), normal(prompt).split()
    if len(heard) < 4:
        return False
    blocks = SequenceMatcher(None, heard, spoken, autojunk=False).get_matching_blocks()
    return sum(b.size for b in blocks if b.size > 1) >= 0.8 * len(heard)


def asks_repeat(text):
    """Check a model's repeat label, so a misread answer is not thrown away."""
    s = normal(text)
    return len(s.split()) <= 6 or bool(
        re.search(
            r"\b(?:repeat|again|rephrase|reword|clarify|pardon|once more|one more time"
            r"|what was|what is the question|hear|catch|understand|missed)\b",
            s,
        )
    )


def answered(text, question):
    """A request to repeat also contains part of an answer worth keeping."""
    rest = re.sub(REPEAT, " ", normal(text))
    noise = stems(question) | stems(
        "sorry please question audio sound voice connection network internet broke"
        " dropped missed heard hear listen cutting lagging understand moment second part"
    )
    return len(stems(rest) - noise) >= 3


def asks_stop(text):
    """Check a model's stop label. Declining a question is not leaving."""
    s = normal(text)
    return bool(
        re.search(
            r"\b(?:stop|end|quit|leave|exit|finish|done|withdraw|continue)\b.*"
            r"\b(?:interview|call|session|conversation)\b"
            r"|\b(?:interview|call|session)\b.*\b(?:stop|end|over|done|finish)\b"
            r"|\b(?:want|need|have|like) to (?:stop|end|quit|leave|finish)\b"
            r"|\b(?:can|could) (?:we|i) (?:stop|end|quit|leave|finish)\b",
            s,
        )
    )


def declines(text):
    """The wording turns down this question."""
    return bool(
        re.search(
            r"\b(?:cant|cannot|can not|unable|not able|dont|do not|didnt|havent|have not"
            r"|never|no idea|no clue|no experience|rather not|not answer|not sure|not familiar|unfamiliar|skip|pass"
            r"|next|another|other|different|move on)\b"
            r"|\bnot (?:something|one) i (?:can|could)\b",
            normal(text),
        )
    )


COMMON = set(
    "about after also always because been before being both could described does doing"
    " done during each else ever every explained first from have having here into just"
    " like made make many mentioned more most much only other over said same should"
    " since some talked than that their them then there these they thing things this"
    " those though through used using want wanted well were what when where which while"
    " will with without would your youd youre youve".split()
)


def stems(text):
    """Meaningful words, cut short so that 'dropped' and 'dropping' match."""
    words = normal(text).split()
    return {
        w[:4]
        for w in words
        if w not in COMMON and (len(w) > 3 or any(c.isdigit() for c in w))
    }


def safe_reply(reply, text):
    """Keep a short acknowledgement only if it restates the candidate's words.

    It is worded as something heard, so it cannot sound like the interviewer's answer.

    Anything new could coach, judge or put words in the candidate's mouth.
    """
    reply = " ".join(reply.split())
    ok = (
        normal(reply).startswith("you")
        and len(reply.split()) <= 12
        and "?" not in reply
        and stems(reply)
        and stems(reply) <= stems(text)
    )
    return f"I heard that y{reply.rstrip('.!,; ')[1:]}." if ok else ""


def safe_followup(words, approved, question, text):
    """Keep a reworded follow-up only if it still asks the approved question."""
    words = " ".join(words.split())
    core = stems(approved)
    ok = (
        words.endswith("?")
        and words.count("?") == 1
        and len(words.split()) <= 40
        and stems(words) <= core | stems(question) | stems(text)
        and len(core & stems(words)) >= 0.6 * len(core)
    )
    return words if ok else ""


THANKS = ("Thanks.", "Okay, thank you.", "Got it, thanks.")


def bridge(intent, reply, index, total):
    """Words that lead from one core question to the next."""
    said = {
        "pass": "No problem, we can skip that one.",
        "skip": "No problem, we can skip that one.",
        "answer": reply or THANKS[index % len(THANKS)],
    }.get(intent, "That's okay.")
    number = index + 2
    if number == total:
        return f"{said} Let's move to the last question. "
    return f"{said} Let's move to question {number}. "


def unfinished(text):
    """True when the wording suggests that the speaker has more to say."""
    return bool(
        re.search(
            r"(?:,|\b(?:and|but|or|so|because|then|the|a|an|to|of|with|for|if|when"
            r"|that|which|um+|uh+))\W*$",
            text.lower(),
        )
    )


# Actions that restate the outstanding question after their own words.
RESTATE = {"REPEAT", "DEFER", "REDIRECT", "CONTINUE"}


def route(
    q, index, left, used, analysis, total=3, duration=360, max_probes=1, asked=()
):
    intent = analysis.intent
    last = used[-1] if used else None
    if left <= CLOSING_SECONDS:
        return "STOP", "", None
    if intent == "stop":
        if last == "CONFIRM":
            return "STOP", "", None
        return (
            "CONFIRM",
            "Would you like to end the interview now? Say yes to end, or no to continue.",
            None,
        )
    if intent == "continue" or (intent == "silence" and last == "CONFIRM"):
        return "CONTINUE", "Okay, let's continue. ", None
    if intent in ("skip", "pass"):
        return "NEXT", "", None
    if intent == "repeat":
        # A request to repeat never costs the candidate the question.
        hint = "You can also say skip to move on. " if used.count("REPEAT") >= 2 else ""
        return "REPEAT", "Let me repeat that. " + hint, None
    if intent == "unclear":
        if used.count("REPEAT") < MAX_UNCLEAR:
            return "REPEAT", "I didn't catch that clearly. ", None
        # Poor audio should not cost the question. Wait for a clear answer.
        if used.count("CHECKIN") < MAX_CHECKINS:
            return "CHECKIN", "Take your time. Please say your answer again.", None
        return "NEXT", "", None
    if intent == "question":
        return (
            "DEFER",
            "I can't add to the question. Please state any assumption you make, "
            "and ask the recruiter about the role itself. ",
            None,
        )
    if intent == "off_topic":
        if "REDIRECT" not in used:
            return "REDIRECT", "Let's return to the question. ", None
        return "NEXT", "", None
    roomy = left >= 55 + 60 * (total - 1 - index)
    checks = used.count("CHECKIN") + used.count("NUDGE")
    if intent == "silence":
        if checks < MAX_CHECKINS and roomy:
            return (
                "CHECKIN",
                "Take your time. I can repeat the question, or you can say skip to move on.",
                None,
            )
        return "NEXT", "", None
    if intent == "filler" or analysis.coverage == "none":
        if not checks and roomy:
            return (
                "NUDGE",
                "Take your time. What would you try first? You can also say skip to move on.",
                None,
            )
        return "NEXT", "", None
    if used.count("PROBE") < max_probes and left > duration / 5 and roomy:
        for p in q["probes"]:
            if p["gap"] not in asked and p["gap"] in analysis.gaps:
                return "PROBE", p["ask"], p["gap"]
    return "NEXT", "", None

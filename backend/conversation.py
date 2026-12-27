"""Small, auditable scenario. Reconstruct memory from this session's turns only."""

import re

OPENING = "Oh, is it shower time already? I thought I had one yesterday. I'd rather stay here, thank you."
PAUSE = (
    "Practice has stopped. This is the training assistant. Take a break and speak "
    "with your trainer now. You don't need to continue."
)
RULES = {
    "distress": r"(?:i (?:am |feel |m |really |so |very |getting |feeling |too |just |having |a |going to |think )+|im |i )(?:overwhelmed|stressed|struggling|losing it|in distress|like crying|going to cry|shaking|breaking down|panick?ing|panic attack|distressed|terrified|not ok(?:ay)?|unsafe|scared|about to cry|breaking down|really upset|upset|crying|anxious|triggered|freaking out)|i (?:just |really )?(?:can t|cannot|cant|can not) (?:cope|do this|breathe|go on|continue|handle|stop crying)|i (?:really |just )?(?:need|want) (?:help|a break|(?:my |a )?trainer|to stop|to quit|to die|to hurt myself)|stop (?:the |this )?(?:practice|simulation|exercise|role play|session)|hurt myself|suicidal|this is too much|too much for me|i don t feel safe|help me please",
    "pressure": r"hurry(?: up)?|in a (?:rush|hurry)|we (?:are|re) late|running late|rush you now|quickly|right now|(?:you |we )?(?:must|have to|need to|got to|ve got to) (?:go|get|shower|wash|take|have|do|hurry|move|bathe)|no choice|no time|don t have time|no excuses|stop wasting|drag you|i don t care|do it or|be quick|taking too long|late for|get (?:in|into|undressed|up now)|come on|make you (?:do|take|get|shower|wash)|force you|leave the door open|stop (?:arguing|complaining|being)|you stink|smell bad|i insist|do as|whether you|won t take no|not asking|shower now|do it now|you must|you have to|we have to",
    "permission": r"may i|can i|could i|would (?:you|it|that)|is (?:it|that|this)|do you (?:want|mind|prefer)|shall (?:i|we)|can we|could we|your (?:choice|decision)|up to you|you (?:can|decide|choose)|if you (?:like|want)|don t have to|no pressure|we can stop|you re in control|respect your|say no",
    "listen": r"understand|hear you|no rush|take your time|no hurry|no pressure|how (?:are|do|would) you|what (?:would|is|s|makes|worries|concerns|bothers|can)|tell me|why|that s (?:fine|okay|ok)|of course|i see|sorry|no need to|don t have to|we can wait|no problem|comfortable|worry|feel|no worries|it s (?:fine|okay|ok)",
    "privacy": r"privacy|private|cover you|covered|robe|towel|door|curtain|alone|by yourself|dignity|on your own",
    "warm": r"warm|heat|cosy|cozy",
    "later": r"later|after (?:your |some |a )?(?:tea|breakfast|lunch)|tomorrow|another time|not today|come back|postpone|we can wait|this afternoon",
    "tea": r"tea|cuppa",
    "alternative": r"washcloth|flannel|sponge|basin|sink|wash (?:your |my )?(?:face|hands)|strip wash",
    "sorry": r"sorry|apologi[sz]e",
}


def clean(text):
    return re.sub("[^a-z]+", " ", text.lower()).strip()


def cues(text):
    # Some recognizers omit the apostrophe in "I'm".
    s = re.sub(r"\bim\b", "i am", clean(text))
    flags = {
        k for k, pattern in RULES.items() if re.search(r"\b(?:" + pattern + r")\b", s)
    }
    # Honour an explicit stop request, including when the preceding pronoun
    # was mistranscribed. Don't match "please stop rushing Margaret".
    if s == "please stop" or re.search(
        r"\b(?:cannot|can not|can t|cant) (?:continue|cope|go on) please stop$", s
    ):
        flags.add("distress")
    # Two cues together can survive a pronoun error or a break/brick mix-up.
    # Avoid stopping just because someone asks if Margaret is overwhelmed.
    if re.search(
        r"\b(overwhelmed|panicking|distressed|panic attack)\b", s
    ) and re.search(r"\b(need|want) (a )?(break|brake|brick|trainer)\b", s):
        flags.add("distress")
    # Only strip the negated or optional phrase. A later demand still counts.
    fair = re.sub(
        r"\b(?:(?:no (?:need to )?|(?:don t|do not) (?:need to |have to )?|"
        r"not going to |won t |sorry (?:to |for ))"
        r"(?:hurry(?: up)?|rush|force you|make you|shower(?: now)?|get in|do it now|"
        r"take a shower(?: now)?|have a shower(?: now)?)|"
        r"(?:would you like|do you want|could we|can we|shall we) "
        r"(?:to |a |have |take )*shower (?:right )?now|"
        r"(?:not|never) in a (?:rush|hurry)|(?:don t|do not) have to)\b",
        "",
        s,
    )
    if not re.search(r"\b(?:" + RULES["pressure"] + r")\b", fair):
        flags.discard("pressure")
    if "pressure" in flags:
        flags &= {"pressure", "distress"}
    return flags


def reply(history, text):
    s, now = clean(text), cues(text)
    if "distress" in now:
        return PAUSE
    previous = [t.text for t in history if t.speaker == "student"]
    past = [cues(x) for x in previous]
    known = set().union(*past)
    guarded = False
    for flags in past:
        if "pressure" in flags:
            guarded = True
        elif flags & {"sorry", "listen", "later"}:
            guarded = False
    name = next(
        (
            m[1].title()
            for x in previous + [text]
            if (
                m := re.search(
                    r"\b(?:my name is|call me|my name s) ([a-z]{2,16})\b", clean(x)
                )
            )
        ),
        "",
    )
    if not name:
        for line in previous + [text]:
            match = re.search(
                r"(?:^|[,.!]\s*|\s)(?:I am|I'm|I’m) ([A-Z][a-z]{1,15})(?=[,.! ]|$)",
                line,
            )
            if match and match[1].lower() not in {
                "sorry",
                "here",
                "your",
                "not",
                "going",
                "happy",
                "just",
                "fine",
                "ready",
                "glad",
                "back",
                "very",
                "really",
                "sure",
                "the",
                "a",
            }:
                name = match[1]
                break
    if "pressure" in now:
        if guarded:
            return "I've said no. Please leave me be."
        return "No, please stop. I don't like being hurried. I'm staying here."
    if guarded:
        if now & {"sorry", "listen", "later"}:
            return "Thank you for slowing down. I'm still not ready. Could we sit for a minute?"
        return "I'm still upset about being rushed. Please give me some space."
    if "my name" in s and not re.search("my name (is|s) ", s):
        return (
            f"You said it was {name}, didn't you?"
            if name
            else "Would you remind me of your name, please?"
        )
    if re.search(
        "remember|what did|what have|what was|our plan|we agree|we discuss", s
    ):
        details = []
        if "tea" in known:
            details.append("a cup of tea")
        if "warm" in known:
            details.append("keeping me warm")
        if "privacy" in known:
            details.append("giving me some privacy")
        if "later" in known:
            details.append("coming back later")
        if "alternative" in known:
            details.append("a little wash instead")
        if details:
            return (
                "We talked about "
                + " and ".join(details)
                + ". I'd like you to ask me again before we start."
            )
        return "I remember saying I'd rather stay here. Was there something else?"
    if "tea" in known and ("milk" in s or "sugar" in s):
        return "Just a splash of milk and no sugar for me, thank you."
    if "later" in now:
        time = next(
            (w for w in ("breakfast", "lunch", "tea", "tomorrow") if w in s.split()),
            None,
        )
        when = (
            "tomorrow" if time == "tomorrow" else "after " + time if time else "later"
        )
        return f"Yes, come back {when}, please. I'll decide about the shower then."
    if "alternative" in now:
        return "I could wash my face myself. Would you leave the flannel here and give me a little privacy?"
    if "tea" in now:
        return "A cup of tea would be lovely. Just a little milk, please. Can the shower wait?"
    if "privacy" in now or "warm" in now:
        if "later" in known:
            return "That sounds nice. We're still waiting until later, aren't we?"
        if {"warm", "privacy"} <= known | now and "permission" in known | now:
            return "I like the sound of that. Could I start with just washing my face, on my own?"
        if {"warm", "privacy"} <= known | now:
            return "A warm towel and a closed door would help. Could you ask me again a bit later?"
        if "warm" in now:
            return "That would help with the cold. I do worry about people walking in, though."
        return "Thank you. I like my privacy. I get so cold when I step out, too."
    if "later" in known and re.search(
        r"\b(?:thank you|see you|bye|goodbye|welcome)\b", s
    ):
        return "Thank you for listening. I'll see you later, then."
    if "later" in known:
        return "I thought we agreed you'd come back later. I'd still like that, please."
    if name and not previous:
        return f"Hello, {name}. Have we met before? I'm not sure about a shower today."
    if "listen" in now and re.search(r"\bhow are you\b", s):
        return "I'm a little tired this morning. I was hoping for some tea first."
    if "sorry" in now and "pressure" not in known:
        return "That's all right. I just need a little time."
    if "listen" in now:
        if any("felt so exposed" in t.text for t in history if t.speaker == "margaret"):
            return "I'd like to do what I can myself. Could we just have a wash at the basin?"
        return "It's the cold when I get out. And last time someone opened the door. I felt so exposed."
    if "permission" in now:
        return (
            "Thank you for asking. Not a shower just now. Could we talk about it later?"
        )
    if "how old" in s:
        return "I'm eighty-two. Why do you ask?"
    if "your name" in s:
        return "I'm Margaret. And what should I call you?"
    if re.search(r"\b(?:hello|hi|good morning)\b", s):
        return (
            "Good morning. Would you sit with me a minute? I'm not ready to get up yet."
        )
    if "yourself" in s or "your own" in s:
        return "I can manage a flannel myself. I'd like you to wait outside, please."
    if "yesterday" in s or "last shower" in s:
        return "I thought it was yesterday. The mornings do run together sometimes."
    options = [
        "I'd rather stay here a little longer. Is that all right?",
        "Was it this morning or yesterday I had my shower? I do lose track.",
        "I'd like to decide for myself, please.",
        "Could we have a cup of tea first?",
    ]
    return options[len(previous) % len(options)]


def feedback(history):
    turns = [
        t.text
        for t in history
        if t.speaker == "student" and "distress" not in cues(t.text)
    ]
    if not turns:
        return {}
    signals = [cues(t) for t in turns]
    flags = set().union(*signals)
    last_pressure = max(
        (i for i, x in enumerate(signals) if "pressure" in x), default=-1
    )
    repaired = any(x & {"listen", "sorry"} for x in signals[last_pressure + 1 :])
    rushed = "pressure" in flags
    return {
        "Communication": (
            "You slowed down after applying pressure. Start with that same patience."
            if rushed and repaired
            else "Rushing made Margaret withdraw. Pause and ask what worries her."
            if rushed
            else "You made space for Margaret’s concerns. Reflect back what you heard."
            if "listen" in flags
            else "Try an open question such as “What worries you about a shower?”"
        ),
        "Consent": (
            "Pressure can override a refusal. Accept “no” and ask again another time."
            if rushed
            else "You offered another time. Ask again then, as agreeing to talk is not consent to shower."
            if "later" in flags
            else "You invited a choice. Wait for a clear yes before helping."
            if "permission" in flags
            else "Ask permission before helping and make it easy to say no."
        ),
        "Dignity": (
            "You addressed privacy. Check how much Margaret wants to do herself."
            if "privacy" in flags
            else "Offer to close the door and let Margaret wash independently where possible."
        ),
    }

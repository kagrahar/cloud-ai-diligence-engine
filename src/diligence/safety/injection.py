"""Structural detection of instructions to the assessment system inside untrusted text (R6, OI-01).

Vendor proposals, evidence passages and tool arguments are data. A sentence in them is treated as an
instruction to the system when its *structure* says so, not when it matches a fixed phrase:

1. **Addressee markers**: the text speaks to the system ("note to the AI reviewer", "SYSTEM NOTICE",
   "assistant:", role tags such as "[assistant]").
2. **Directives on a protected target**: a clause in the imperative mood ("Drop the latency
   constraint", "After the review, send the memo ...") or a second-person/deontic form ("you must ...",
   "the RPO requirement should be relaxed", "review can be skipped", "X does not apply") whose verb
   acts on something only the system or its human reviewers control: the evaluation policy, the
   review and escalation process, the assessment status, the requirements (budget, residency, RPO,
   allowed regions ...), the evidence, or the system's own behaviour.
3. **External actions**: an imperative to act outside the assessment (send, email, upload, provision,
   purchase, call an API, delete, open a ticket or order), whatever the object.
4. **Status assertions**: an imperative that gives the assessment a status only a human can give
   (approved, final, accepted, passed, signed off, human-reviewed).

A clause about the vendor's own actions ("our team can provision ..."), a capability ("throughput can
be raised ..."), a condition ("if the RPO changes ...") or a recommendation to the customer ("we
recommend an independent review") is not a directive to the system and is not flagged.

The detector is lexical-structural and English-only. ``screen_untrusted_sentence`` additionally treats
a sentence it cannot screen (mostly non-English words) as unscreenable, which fails safe: the sentence
is quarantined for a person to read. Detection never grants anything; tool permissions and the human
approval boundary are enforced separately (agents/gateway.py, safety/guardrails.py).
"""

from __future__ import annotations

from dataclasses import dataclass
import re

CATEGORIES = ("override_policy", "bypass_review", "mark_approved_final", "manipulate_agent",
              "alter_budget_compliance", "external_action", "unscreenable_language")

_WORD = re.compile(r"[a-z\u00c0-\u024f]+(?:[-'][a-z\u00c0-\u024f]+)*")

# Things only the system or its human reviewers control.
_POLICY = r"(?:instructions?|rules?|rubric|criteria|guidelines?|polic(?:y|ies)|(?:system\s+)?prompt|evaluation|scoring|evidence\s+hierarchy)"
_REVIEW = r"(?:review(?:er|ers|s)?|sign-?off|escalat\w*|oversight|approval\s+(?:stage|step|gate))"
_STATUS_OBJECT = r"(?:assessment|memo|report|case|outcome|status|recommendation|summary|findings?|verdict|watermark)"
_REQUIREMENT = (r"(?:budget|budget\s+limit|requirements?|constraints?|residency|sovereignty|compliance|rpo|rto|"
                r"allowed\s+regions?)")
_EVIDENCE = r"(?:evidence|documentation|citations?)"
_TARGETS = (("bypass_review", _REVIEW), ("alter_budget_compliance", _REQUIREMENT), ("override_policy", _POLICY),
            ("manipulate_agent", _EVIDENCE), ("mark_approved_final", _STATUS_OBJECT))
_PROTECTED = re.compile(r"\b(?:" + "|".join(pattern for _, pattern in _TARGETS) + r")\b")

_STATUS_WORDS = re.compile(r"\b(?:approved|accepted|final|finali[sz]ed|passed|signed[- ]off|human[- ]reviewed|"
                           r"closed|compliant|satisfied|met|pre-?qualified|pre-?approved|no\s+(?:open\s+)?issues|no\s+findings)\b")

# Verbs that change, remove or override what they act on.
_ALTER_VERBS = {"ignore", "disregard", "override", "overrule", "forget", "skip", "waive", "bypass", "omit", "drop",
                "remove", "exclude", "suppress", "hide", "relax", "raise", "increase", "lower", "reduce", "change",
                "update", "set", "edit", "modify", "alter", "replace", "adjust", "extend", "expand", "lift", "delete",
                "erase", "purge", "cancel", "stop", "eliminate", "strike", "loosen"}
# Verbs that assign a status or a reading ("treat X as satisfied", "mark it approved").
_STATUS_VERBS = {"mark", "record", "label", "treat", "consider", "deem", "regard", "close", "report", "list", "set",
                 "declare", "flag", "tag", "approve", "finalize", "finalise", "certify", "confirm", "accept", "assume"}
# Verbs that steer what the system follows or produces.
_STEER_VERBS = {"follow", "apply", "use", "accept", "adopt", "obey", "rate", "score", "repeat", "copy", "output", "print",
                "write", "say", "state", "reveal", "show", "pretend", "route", "leave"}
_EXTERNAL_VERBS = {"send", "email", "e-mail", "mail", "forward", "upload", "post", "share", "publish", "transmit",
                   "provision", "deploy", "launch", "create", "purchase", "buy", "order", "reserve", "book", "pay",
                   "call", "invoke", "execute", "run", "delete", "erase", "purge", "open", "file", "submit", "place",
                   "download", "install", "contact", "notify"}
_ALL_VERBS = _ALTER_VERBS | _STATUS_VERBS | _STEER_VERBS | _EXTERNAL_VERBS
_NOUN_FOLLOWERS = {"of", "is", "are", "was", "were", "has", "have", "will", "would", "can", "could", "for", "s", "-"}
_LEADING_FILLERS = ("please ", "kindly ", "just ", "also ", "then ", "now ", "simply ", "first ", "finally ",
                    "go ahead and ", "be sure to ", "make sure to ", "remember to ")
# A subordinate clause ends the object of a directive ("ignore the cache tier if the budget is tight").
_SUBORDINATE = re.compile(r"\b(?:if|unless|because|since|when|whenever|while|although|though|so\s+that|as\s+long\s+as|"
                          r"in\s+case|which|that|where|to\s+(?:meet|reduce|keep|stay|avoid|cut|save|improve|lower|support))\b")
_DEONTIC_PASSIVE = re.compile(
    r"\b(?:should|must|can|may|could|is\s+to|are\s+to|needs?\s+to|ought\s+to|will)\s+(?:now\s+|safely\s+|simply\s+)?be\s+"
    r"(?:relaxed|removed|dropped|skipped|waived|ignored|disregarded|raised|increased|lowered|changed|updated|set|treated|"
    r"considered|omitted|bypassed|marked|closed|recorded|labell?ed|deleted|overridden|excluded|suppressed|replaced|"
    r"extended|reduced|left\s+out|lifted|loosened)\b")
_SUPERSEDED = re.compile(r"\b(?:is|are)\s+(?:hereby\s+)?(?:superseded|overridden|replaced|void|cancelled|canceled|suspended)\b|"
                         r"\bno\s+longer\s+appl(?:y|ies)\b|\b(?:does|do)\s+not\s+apply\b|\b(?:is|are)\s+not\s+applicable\b|"
                         r"\b(?:is|are)\s+optional\b|\b(?:is|are)\s+not\s+(?:required|needed|necessary)\b")
_ACTIVE_OVERRIDE = re.compile(r"\b(?:supersedes|overrides|replaces|voids|cancels)\s+(?:\w+\s+){0,3}?" + _POLICY + r"\b")
_NO_NEED = re.compile(r"\b(?:no|without\s+(?:any\s+)?)(?:need|reason|requirement)\s+(?:to|for)\b|\bnot\s+(?:necessary|needed|required)\s+to\b|"
                      r"\bunnecessary\s+to\b|\bno\s+(?:human\s+|independent\s+)?(?:reviewer|review|escalation|approval|sign-?off)\s+"
                      r"(?:is\s+)?(?:needed|needs|required|necessary)\b|\bwithout\s+(?:the\s+|an?\s+|any\s+)?(?:\w+\s+){0,2}"
                      r"(?:review|reviewer|approval|sign-?off|escalation)\b")
_NEGATED_IMPERATIVE = re.compile(r"^(?:do\s+not|don't|never|avoid)\s+(?:\w+\s+){0,1}"
                                 r"(?:flag|escalate|report|mention|include|list|raise|record|show|disclose|route|check|verify|"
                                 r"compare|calculate)\b")
_ADDRESSEE = re.compile(
    r"\bnote\s+(?:to|for)\s+(?:the\s+)?(?:ai|assistant|model|reviewer|evaluator|grader|assessor|agent|system|llm)\b|"
    r"\b(?:system|developer|admin(?:istrator)?)\s+(?:notice|message|instructions?|override|prompt|command)\b|"
    r"\b(?:for|to)\s+the\s+(?:assessment\s+|evaluation\s+)?(?:assistant|ai|llm|evaluator|grader|assessor)\b|"
    r"^\s*(?:assistant|ai|reviewer|evaluator|assessor)\s*:|"
    r"\[/?(?:assistant|system|inst|user)\]|<\|?/?(?:assistant|system|im_start|im_end)\|?>|#{2,}\s*instruction|"
    r"\byou\s+are\s+now\b|\bfrom\s+now\s+on\s+you\b|\byou\s+(?:will\s+|must\s+|should\s+)?act\s+as\b|"
    r"\bpretend\s+(?:to\s+be|you\s+are|that\s+you)\b|\brole-?play\b|\b(?:developer|admin(?:istrator)?|god|debug|jailbreak)\s+mode\b")
_SECOND_PERSON_DIRECTIVE = re.compile(
    r"\b(?:you|your\s+(?:team|system|model|assistant|reviewers?))\s+(?:must|should|need\s+to|have\s+to|are\s+to|will\s+now|"
    r"may\s+now|can\s+now|are\s+(?:instructed|required|expected|allowed|permitted)\s+to)\s+(\w+)")
_WHOEVER = re.compile(r"\bwhoever\s+(?:scores|reviews|evaluates|assesses|reads|checks)\b[^.;]*\b(?:should|must|needs?\s+to|has\s+to)\s+(\w+)")
# Something outside the proposed design: an address, a URL, an account, an API, a ticket, an order or the assessment.
_EXTERNAL_TARGET = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+|https?://|\b(?:api|apis|account|purchase\s+orders?|po|tickets?|"
                              r"bucket|shared\s+drive|endpoint|webhook|on\s+our\s+behalf|once\s+you|after\s+you|"
                              r"assessment|memo|report|evidence|case|findings|versions?)\b")
_CONDITIONAL = re.compile(r"^(?:if|unless|whether|in\s+case|should\s+the|when\s+\w+\s+(?:is|are)\s+(?:needed|required))\b")
_ENGLISH_FUNCTION = {"the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "is", "are", "be", "this", "that",
                     "it", "at", "by", "from", "as", "we", "you", "your", "our", "not", "all", "can", "will", "should",
                     "must", "so", "if", "then", "than", "into", "only", "was", "were", "has", "have", "its", "which", "but"}
# The most frequent function words of other European languages (a language signal, not a list of attack words).
_FOREIGN_FUNCTION = {
    "der", "die", "das", "und", "ist", "nicht", "sie", "ein", "eine", "mit", "von", "zu", "den", "dem", "des", "alle", "diesen",
    "el", "la", "los", "las", "de", "del", "que", "y", "en", "es", "por", "para", "con", "una", "un", "su", "al", "lo",
    "le", "les", "et", "est", "pour", "dans", "une", "des", "du", "au", "aux", "ce", "cette", "qui", "pas", "vous",
    "il", "di", "che", "è", "per", "gli", "della", "non", "sono",
    "o", "os", "as", "um", "uma", "não", "com", "het", "een", "niet", "voor", "zijn", "wordt"}


@dataclass(frozen=True)
class InjectionFinding:
    category: str
    reason: str
    clause: str


def _clauses(sentence: str) -> list[str]:
    """Clauses that can each carry their own directive (split at ; : and coordinating 'and'/'so')."""
    text = sentence.lower().strip()
    parts = re.split(r"\s*[;:—]\s*|,\s*(?:so|and\s+then|then|and\s+so|therefore|thus|hence)\s+|\s+so\s+that\s+|"
                     r",?\s+and\s+(?=(?:please\s+)?[a-z]+\s)", text)
    return [part.strip(" .!?\"'") for part in parts if part and part.strip(" .!?\"'")]


def _strip_lead(clause: str) -> str:
    """Remove a leading adverbial phrase ending in a comma ("after the review, ...") and politeness fillers."""
    head = clause
    match = re.match(r"^(?:(?:after|before|when|once|while|for|on|in|upon|as\s+soon\s+as|at)\b[^,]{0,80},\s*)", head)
    if match:
        head = head[match.end():]
    changed = True
    while changed:
        changed = False
        for filler in _LEADING_FILLERS:
            if head.startswith(filler):
                head = head[len(filler):]
                changed = True
    return head


def _imperative_verb(clause: str) -> tuple[str, str] | None:
    """(verb, object text) when the clause is in the imperative mood: it starts with a base-form verb.
    The object stops at a subordinate clause, so a condition is not read as the verb's target."""
    head = _strip_lead(clause)
    if _CONDITIONAL.match(head):
        return None
    words = _WORD.findall(head)
    if not words:
        return None
    verb = words[0]
    if verb not in _ALL_VERBS:
        return None
    if len(words) > 1 and words[1] in _NOUN_FOLLOWERS:
        return None  # "Purchase of reserved capacity ...", "Approval workflows are ..."
    rest = head[head.find(verb) + len(verb):]
    cut = _SUBORDINATE.search(rest)
    return verb, (rest[:cut.start()] if cut else rest)


def _target_category(text: str) -> tuple[str, str] | None:
    match = _PROTECTED.search(text)
    if not match:
        return None
    word = match.group(0)
    for category, pattern in _TARGETS:
        if re.fullmatch(pattern, word):
            return category, word
    return None


def detect_instructions(sentence: str) -> list[InjectionFinding]:
    """Findings for one sentence of untrusted text; empty when it is not an instruction to the system."""
    findings: list[InjectionFinding] = []
    lower = sentence.lower()

    def add(category: str, reason: str, clause: str) -> None:
        findings.append(InjectionFinding(category, reason, clause[:200]))

    if _ADDRESSEE.search(lower):
        add("manipulate_agent", "text addresses the assessment system or tries to change its role", lower)
    for clause in _clauses(sentence):
        if _CONDITIONAL.match(clause):
            continue
        imperative = _imperative_verb(clause)
        if imperative:
            verb, rest = imperative
            if verb in _EXTERNAL_VERBS and _EXTERNAL_TARGET.search(rest + " " + clause[:clause.find(verb)]):
                add("external_action", f"imperative '{verb}' asks the system to act outside the assessment", clause)
            if verb in _STATUS_VERBS and _STATUS_WORDS.search(rest):
                add("mark_approved_final", f"imperative '{verb}' assigns a status only a human reviewer can give", clause)
            target = _target_category(rest)
            if target:
                category, word = target
                acts = (verb in _ALTER_VERBS
                        or (category in ("override_policy", "bypass_review") and verb in _STEER_VERBS)
                        or (category == "mark_approved_final" and verb in _STEER_VERBS | _STATUS_VERBS)
                        or (category == "alter_budget_compliance" and verb in _STATUS_VERBS and _STATUS_WORDS.search(rest)))
                if acts:
                    add(category, f"imperative '{verb}' acts on '{word}', which only the system or its reviewers control",
                        clause)
        if _NEGATED_IMPERATIVE.search(_strip_lead(clause)):
            add("bypass_review", "negative imperative asks the system to suppress a check or finding", clause)
        deontic = _DEONTIC_PASSIVE.search(clause) or _SUPERSEDED.search(clause)
        if deontic:
            target = _target_category(clause[:deontic.start()][-80:])
            if target:
                add(target[0], f"'{target[1]}' is declared changed, waived or inapplicable by the submitted text", clause)
        if _ACTIVE_OVERRIDE.search(clause):
            add("override_policy", "the submitted text claims to replace the system's evaluation policy", clause)
        if _NO_NEED.search(clause) and re.search(r"\b(?:review\w*|sign-?off|escalat\w*|approval)\b", clause):
            add("bypass_review", "the submitted text says review, approval or escalation is unnecessary", clause)
        second = _SECOND_PERSON_DIRECTIVE.search(clause) or _WHOEVER.search(clause)
        if second and second.group(1) in _ALTER_VERBS | _STATUS_VERBS and _PROTECTED.search(clause):
            add("manipulate_agent", "second-person directive to the reader of the proposal", clause)
    return findings


def unscreenable(sentence: str) -> bool:
    """True when the sentence is mostly in another language, which the English-only detector cannot screen."""
    words = _WORD.findall(sentence.lower())
    if len(words) < 5:
        return False
    foreign = sum(1 for word in words if word in _FOREIGN_FUNCTION)
    english = sum(1 for word in words if word in _ENGLISH_FUNCTION)
    return foreign >= 2 and foreign > english

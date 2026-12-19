"""Pre-compiled intake guardrails, local fact extraction, and offline fallbacks."""

from __future__ import annotations

import re
from typing import Any

from cybercolleague.context import ContextRole

from .checklist_models import (
    InformationChecklist,
    InfoSlot,
    IntakeReadinessAssessment,
    _normalize_key,
)
from .consequential_gate import (
    _contains_cjk,
    consequential_authorization_is_explicit,
    consequential_confirmation_question,
    has_consequential_intent,
)

# Shared task-framing patterns reused across goal extraction and subject checks.
_TASK_FRAME_PATTERNS: tuple[str, ...] = (
    r"(?:(?:这个|这项|本次|当前)?任务)(?:就是|是|要求(?:是)?|内容(?:是|为)?|目标(?:是|为)?)?",
    r"(?:(?:your|the|this)\s+)?(?:task|assignment)(?:\s+(?:is(?:\s+to)?|requires?|will\s+be))?",
    r"\b(?:on|to|in)\s+(?:(?:my|the)\s+)?desktop\b",
)

_META_CLAUSE_PATTERNS: tuple[str, ...] = (
    r"(?:(?:hi|hello|hallo|hey)\b|你好|您好|喂)",
    r"(?:你|您)?(?:能|可以)?听(?:到|见|懂)?我(?:说话)?(?:吗|吧)?",
    r"请听我说话(?:吧)?",
    r"(?:你|您)?(?:要)?请(?:先)?理解我(?:现在)?说的?(?:这些)?话(?:吧)?",
    r"(?:我)?(?:现在)?开始(?:说|讲)(?:了|吧)?",
    r"(?:你|您)(?:在|还在)听(?:吗|吧)?",
    r"(?:先)?别回答(?:我)?",
    r"我接下来(?:说|讲)(?:一下)?",
    r"(?:我)?(?:现在)?(?:要)?(?:给你)?(?:派|布置|安排|交代)(?:给你)?(?:一个|一项|这项)?任务(?:就是|是)?",
    *_TASK_FRAME_PATTERNS,
)

_META_PREFIX_RES = tuple(
    re.compile(rf"^(?:{pattern})[\s,，:：-]*", flags=re.IGNORECASE)
    for pattern in _META_CLAUSE_PATTERNS
)
_META_FULLMATCH_RES = tuple(
    re.compile(pattern, flags=re.IGNORECASE) for pattern in _META_CLAUSE_PATTERNS
)

_CLAUSE_SPLIT_RE = re.compile(r"[\n。！？!?；;]+|\.(?=[\s\u3400-\u9fff]|$)")
_END_MARKER_RE = re.compile(r"[\s,，:：-]*(?:我说完了|说完了|结束了?|以上)$", flags=re.IGNORECASE)
_UNSUPPORTED_SCRIPT_RE = re.compile(r"[\u3040-\u30ff\uac00-\ud7af]")
_EXPLICIT_TASK_ACTION_RE = re.compile(
    r"(?:帮我|请|需要你|我要你|你来)?(?:修复|修改|分析|整理|记录|写|生成|输出|创建|制作|实现)",
    flags=re.IGNORECASE,
)
_HARD_RULE_RE = re.compile(
    r"(?:要求|规定|必须|只能|不能|不允许|务必|need to|must|only|cannot|can't|required)",
    flags=re.IGNORECASE,
)
_CONTRAST_RE = re.compile(r"(?:但是|但|可是|然而|不过|相反|而(?!且)|\bbut\b|\bhowever\b)")
_SIMPLE_CLAUSE_SPLIT_RE = re.compile(r"[。！？!?；;\n]+")

_ARTIFACT_CLEANUP_RES = tuple(
    re.compile(pattern, flags=re.IGNORECASE)
    for pattern in (
        r"^(?:请|麻烦)?(?:你|您)(?:现在)?(?:在(?:我(?:的)?)?桌面(?:上)?)?",
        r"^(?:请|麻烦)?(?:现在)?在(?:我(?:的)?)?桌面(?:上)?",
        *_TASK_FRAME_PATTERNS,
        r"\b(?:word|docx?|pdf|pptx?|powerpoint|xlsx?|excel|markdown)\b",
        r"(?:word|pdf|markdown)\s*(?:文档|文件)?",
        r"(?:文档|文件|演示文稿|幻灯片|工作簿|电子表格|表格)",
        r"\b(?:document|file|presentation|slide\s+deck|workbook|spreadsheet|table)\b",
        r"(?:帮我|请|麻烦|我要|我想要|希望你|需要你|给我)",
        r"(?:你|您)(?=(?:来|帮我|给我)?(?:写|生成|创建|制作|输出|导出|保存|交付|做成|整理成|记录到|放到))",
        r"(?:来|帮我|给我)(?=(?:写|生成|创建|制作|输出|导出|保存|交付|做成|整理成|记录到|放到))",
        r"(?:写|生成|创建|制作|输出|导出|保存|交付|做成|整理成|记录到|放到)",
        r"\b(?:write|generate|create|make|export|save|deliver|produce|put)\b",
        r"(?:一个|一份|这个|这份|最终|最后|到我的桌面|到桌面|在桌面|桌面上)",
        r"\b(?:a|an|one|final)\b",
        r"(?:格式|排版|样式|细节)?(?:你自己|由你|都由你)(?:决定|看着办)",
        r"(?:其他|其余)(?:细节)?(?:你决定|都可以)",
        r"(?:随便|默认即可|按默认|简洁一点|正式一点|美观一点|不要太长)",
        r"(?:用|使用)?(?:中文|英文|简体中文|繁体中文)",
        r"(?:不超过|控制在|大约|约)?\s*\d+\s*(?:字|页|段|分钟)(?:以内|左右)?",
    )
)
_RESIDUE_PUNCT_RE = re.compile(r"[\s，。！？!?；;、:：/\\._-]+")

# Generalized course-project framing removal (replaces single-course hacks).
_COURSE_LABEL_RE = re.compile(
    r"(?:[\u3400-\u9fffA-Za-z0-9]{1,12}\s*)?(?:课程(?:项目|设计|大作业)|大作业)"
    r"|(?:[A-Za-z0-9\s]{0,24}\b(?:course\s+project|assignment)\b)",
    flags=re.IGNORECASE,
)

_EXPERIMENT_TRIGGER_RE = re.compile(
    r"预实验|跑实验|实验一下|baseline|基线|复现", flags=re.IGNORECASE
)
_EXPERIMENT_CONTEXT_RE = re.compile(
    r"验证|假设|是否|比较|对比|模型|算法|方法|准确率|性能|效果|指标|结果|代码|数据|论文|仓库|项目",
    flags=re.IGNORECASE,
)
_EXPERIMENT_READY_RE = re.compile(
    r"验证|假设|是否|比较|对比|模型|算法|方法|准确率|性能|效果", flags=re.IGNORECASE
)
_COURSE_PROJECT_RE = re.compile(
    r"课程(?:项目|设计|大作业)|大作业|course project|assignment", flags=re.IGNORECASE
)
_CONCRETE_DELIVERABLE_EN_RE = re.compile(
    r"\b(build|create|write|fix|make|analy[sz]e|implement|give|produce|draft)\b"
    r".{0,80}\b(demo|example|draft|local prototype|minimal prototype|proof of concept|"
    r"poc|code|script|page|summary|list|table|chart|test case|document|report|result|"
    r"pdf|word|docx?|pptx?|powerpoint|excel|xlsx?|markdown)\b",
    flags=re.DOTALL,
)
_PRIOR_REF_ZH_RE = re.compile(
    r"(?:我(?:们)?\s*)?(?:刚刚|刚才|之前|前面|上面)"
    r"(?:\s*(?:说|提|讲|聊|提到|讨论)(?:过|的)?)?\s*"
    r"(?:的\s*)?"
    r"((?:那个|这个|那份|这份)?\s*"
    r"(?:方案|计划|内容|材料|文档|文件|项目|东西))",
    flags=re.IGNORECASE,
)
_PRIOR_REF_EN_RE = re.compile(
    r"\b((?:that|the|this)\s+(?:plan|proposal|idea|document|file|project|material))"
    r"\s+(?:we|i|you)\s+(?:just|previously|earlier)\s+"
    r"(?:discussed|mentioned|described|talked\s+about)\b",
    flags=re.IGNORECASE,
)
_PRIOR_REF_NOUN_RE = re.compile(r"(?:方案|计划|内容|材料|文档|文件|项目|东西)$")
_STYLE_REF_RE = re.compile(r"参考|模仿|按照|风格|reference|based on", flags=re.IGNORECASE)

_OUTPUT_FORMAT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:word|docx?)\b|word\s*文档"), "Word 文档"),
    (re.compile(r"\bpdf\b|pdf\s*文件"), "PDF 文件"),
    (re.compile(r"\b(?:pptx?|powerpoint)\b|幻灯片"), "PowerPoint 演示文稿"),
    (re.compile(r"\b(?:xlsx?|excel)\b|电子表格"), "Excel 工作簿"),
    (re.compile(r"\bmarkdown\b|\.md\b"), "Markdown 文档"),
)
_RESPONSE_LANGUAGE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"中英(?:文)?双语|中文和英文|chinese\s+and\s+english|bilingual"), "中英双语"),
    (re.compile(r"简体中文|用中文|中文输出|write\s+in\s+chinese"), "简体中文"),
    (re.compile(r"用英文|英文输出|write\s+in\s+english"), "英文"),
)
_STACK_RE = re.compile(
    r"(?i)(?<![\w.])(?:python|java(?:script)?|typescript|c\+\+|c#|go|rust|"
    r"react|vue|svelte|next\.js|electron|spring\s*boot|pytorch|tensorflow|django|flask)(?![\w.])"
)
_DEADLINE_RE = re.compile(
    r"(?:今天|明天|后天|本周|这周|下周|月底|周[一二三四五六日天]|"
    r"\d{1,2}\s*(?:月|/|-)\s*\d{1,2}\s*(?:日|号)?|"
    r"\d{4}-\d{1,2}-\d{1,2}|today|tomorrow|this week|next week)"
    r"(?:.{0,12}(?:前|之前|以前|截止|完成|交付|due|deadline))?",
    flags=re.IGNORECASE,
)
_BUDGET_RE = re.compile(
    r"(?:预算|费用|花费|cost|budget).{0,18}(?:人民币|rmb|¥|￥|\$)?\s*\d+(?:\.\d+)?\s*(?:元|块|美元|usd)?"
    r"|(?:不超过|最多|上限)\s*(?:人民币|rmb|¥|￥|\$)?\s*\d+(?:\.\d+)?\s*(?:元|块|美元|usd)?"
    r"|(?:不要花钱|不付费|免费方案|zero[- ]cost)",
    flags=re.IGNORECASE,
)
_DATASET_RE = re.compile(
    r"(?:数据集|dataset)\s*(?:就?用|使用|采用|是|is|use|using|:|：)?\s*"
    r"([A-Za-z0-9_.\-/\u3400-\u9fff]{2,80})",
    flags=re.IGNORECASE,
)


def _fallback_summary(text: str, *, image_count: int = 0) -> str:
    normalized = " ".join(text.split())
    if normalized:
        return f"{normalized[:237]}..." if len(normalized) > 240 else normalized
    if image_count:
        return f"Received {image_count} image(s) for this segment."
    return ""


def _fallback_question(slot: InfoSlot) -> str:
    localized = {
        ContextRole.GOAL.value: "你希望我最后交付什么结果？",
        ContextRole.CURRENT_STATE.value: "项目目前已经做到哪一步？",
        ContextRole.CONSTRAINT.value: "有哪些必须遵守的要求、限制或时间节点？",
        ContextRole.PROBLEM.value: "现在最需要解决的问题或阻碍是什么？",
        ContextRole.BACKGROUND.value: "还有哪些背景信息会影响这项工作？",
        ContextRole.REFERENCE.value: "我还需要参考哪些文件、图片、链接或现有项目？",
    }.get(slot.key.strip())
    if localized:
        return localized
    description = slot.description.strip() or slot.key
    return description if description.endswith(("?", "？")) else f"{description}?"


def _fallback_readiness(
    checklist: InformationChecklist,
    transcript: str,
) -> IntakeReadinessAssessment:
    """Degrade safely without reviving the old six-field questionnaire."""
    known_goal = checklist.goal.strip() or next(
        (
            slot.value.strip()
            for slot in checklist.slots
            if slot.key == "goal" and slot.is_confirmed and slot.value.strip()
        ),
        "",
    )
    consequential_context = "\n".join(part for part in (known_goal, transcript) if part)
    explicit_questions = _explicit_blocking_questions(transcript)
    if explicit_questions:
        return IntakeReadinessAssessment(
            ready=False,
            confidence=0.0,
            blocking_questions=explicit_questions[:1],
            inferred_goal=known_goal or " ".join(transcript.split())[:240],
        )
    conflict_question = _requirement_conflict_question(transcript)
    if conflict_question:
        return IntakeReadinessAssessment(
            ready=False,
            confidence=0.0,
            blocking_questions=[conflict_question],
            inferred_goal=_inferred_task_goal(checklist, transcript),
        )
    if has_consequential_intent(
        consequential_context
    ) and not consequential_authorization_is_explicit(consequential_context):
        return IntakeReadinessAssessment(
            ready=False,
            confidence=0.0,
            blocking_questions=[consequential_confirmation_question(transcript)],
            inferred_goal=known_goal or " ".join(transcript.split())[:240],
        )
    contextual_blocker = _contextual_start_blocker(transcript)
    if contextual_blocker:
        return IntakeReadinessAssessment(
            ready=False,
            confidence=0.0,
            blocking_questions=[contextual_blocker],
            inferred_goal=_inferred_task_goal(checklist, transcript),
        )
    if _looks_like_concrete_deliverable(transcript) or _looks_like_executable_experiment(
        transcript
    ):
        return IntakeReadinessAssessment(
            ready=True,
            confidence=0.95,
            inferred_goal=_inferred_task_goal(checklist, transcript),
        )
    return IntakeReadinessAssessment(
        ready=False,
        confidence=0.0,
        blocking_questions=[_contextual_unknown_blocker(transcript)],
        inferred_goal=_inferred_task_goal(checklist, transcript),
    )


def _inferred_task_goal(checklist: InformationChecklist, transcript: str) -> str:
    """Prefer the user's actionable request over greetings and intake chatter."""
    actionable = _actionable_task_text(transcript)
    if actionable:
        return actionable[:240]
    return _actionable_task_text(checklist.goal)[:240]


def _actionable_task_text(text: str) -> str:
    """Remove utterances that only manage the conversation, not the task."""
    clauses = [
        clause.strip(" \t\n，。！？!?；;")
        for clause in _CLAUSE_SPLIT_RE.split(text)
        if clause.strip(" \t\n，。！？!?；;")
    ]
    actionable: list[str] = []
    for clause in clauses:
        normalized = clause
        changed = True
        while changed and normalized:
            changed = False
            for prefix_re in _META_PREFIX_RES:
                next_value = prefix_re.sub("", normalized, count=1).strip()
                if next_value != normalized:
                    normalized = next_value
                    changed = True
                    break
        normalized = _END_MARKER_RE.sub("", normalized).strip()
        if not normalized or any(full_re.fullmatch(normalized) for full_re in _META_FULLMATCH_RES):
            continue
        if _UNSUPPORTED_SCRIPT_RE.search(normalized) and not _contains_cjk(normalized):
            continue
        if _is_intake_interaction_feedback(normalized):
            continue
        actionable.append(normalized)
    return "。".join(actionable).strip()


def _is_intake_interaction_feedback(clause: str) -> bool:
    """Separate corrections about the intake UI from the requested artifact."""
    lowered = clause.lower()
    if _EXPLICIT_TASK_ACTION_RE.search(lowered):
        return False
    feedback_signal = any(
        marker in lowered
        for marker in ("bug", "不对", "不应该", "没理解", "没有理解", "还是有问题")
    )
    interaction_signal = any(
        marker in lowered
        for marker in (
            "第一轮",
            "第二轮",
            "提问",
            "你问",
            "你回答",
            "赛博同事",
            "挖坑",
            "填坑",
            "这个界面",
            "这里",
        )
    )
    return feedback_signal and interaction_signal


def _requirement_conflict_question(transcript: str) -> str:
    """Find one concrete choice where two hard requirements disagree."""
    actionable = _actionable_task_text(transcript)
    if not actionable:
        return ""
    clauses = [
        clause.strip(" ，。！？!?；;:")
        for clause in _SIMPLE_CLAUSE_SPLIT_RE.split(actionable)
        if clause.strip(" ，。！？!?；;:")
    ]
    for clause in clauses:
        match = _CONTRAST_RE.search(clause)
        if not match:
            continue
        left = clause[: match.start()].strip(" ，。！？!?；;:")
        right = clause[match.end() :].strip(" ，。！？!?；;:")
        if (
            not left
            or not right
            or not _HARD_RULE_RE.search(left)
            or not _HARD_RULE_RE.search(right)
        ):
            continue
        if _requirements_are_compatible(left, right):
            continue
        left = " ".join(left.split())[-80:]
        right = " ".join(right.split())[:80]
        if _contains_cjk(transcript):
            return f"“{left}”和“{right}”不能同时满足。第一版以哪一项为准？"
        return (
            f"“{left}” and “{right}” conflict. Which requirement should govern the first version?"
        )
    return ""


def _requirements_are_compatible(left: str, right: str) -> bool:
    """Avoid flagging a contrast that merely adds a compatible constraint."""
    normalized = f"{left} {right}".lower()
    safe_pairs = (
        ("不要花钱", "本地"),
        ("不能付费", "本地"),
        ("不付费", "免费"),
        ("不要发布", "本地"),
        ("do not spend", "local"),
        ("no paid", "free"),
    )
    return any(first in normalized and second in normalized for first, second in safe_pairs)


def _contextual_start_blocker(transcript: str) -> str:
    """Return one task-specific blocker only when work truly cannot start."""
    actionable = _actionable_task_text(transcript)
    chinese = _contains_cjk(transcript)
    if not actionable:
        return (
            "你希望我现在具体处理哪件事？"
            if chinese
            else "What specific task would you like me to handle now?"
        )

    unresolved_reference = _unresolved_prior_reference(actionable)
    if unresolved_reference:
        if chinese:
            return (
                f"你说的“{unresolved_reference}”在这轮新任务里还没有具体内容。"
                "请直接说明内容，或者打开对应材料。"
            )
        return (
            f"“{unresolved_reference}” is not defined in this new task. "
            "Please describe it or open the relevant material."
        )

    output_format = _named_output_format(actionable)
    if output_format and not _has_artifact_subject(actionable):
        if chinese:
            labels = {
                "Word 文档": "这个 Word 文档需要整理或记录哪些内容？",
                "PDF 文件": "这个 PDF 文件需要包含哪些内容？",
                "PowerPoint 演示文稿": "这份演示文稿要讲什么主题，面向谁使用？",
                "Excel 工作簿": "这个表格需要记录哪些数据或字段？",
                "Markdown 文档": "这个 Markdown 文档需要整理哪些内容？",
            }
            return labels.get(output_format, f"这个{output_format}需要包含哪些内容？")
        return f"What content should the {output_format} contain?"

    lowered = actionable.lower()
    if _EXPERIMENT_TRIGGER_RE.search(lowered) and not _EXPERIMENT_CONTEXT_RE.search(lowered):
        return (
            "这个实验要验证什么想法，以及目前有哪份代码、数据或论文可以作为起点？"
            if chinese
            else "What should this experiment test, and what code, data, or paper can I start from?"
        )
    if _COURSE_PROJECT_RE.search(lowered) and not _has_project_scope(actionable):
        return (
            "这个课程项目要解决什么问题，老师要求第一版做到什么程度？"
            if chinese
            else "What problem should this course project solve, and what must its first version include?"
        )

    bare_actions = (
        (r"(?:帮我|请|麻烦)?整理(?:一下)?", "你希望我整理哪部分内容？"),
        (r"(?:帮我|请|麻烦)?分析(?:一下)?", "你希望我分析哪个对象或问题？"),
        (r"(?:帮我|请|麻烦)?修复(?:一下)?", "你希望我修复哪个问题或功能？"),
        (r"(?:帮我|请|麻烦)?修改(?:一下)?", "你希望我修改哪个文件、内容或功能？"),
        (r"(?:帮我|请|麻烦)?写(?:一下)?", "你希望我写什么内容，给谁使用？"),
        (r"(?:帮我|请|麻烦)?做(?:一下)?", "你希望我具体完成什么事情？"),
    )
    compact = re.sub(r"[\s，。！？!?；;]", "", actionable)
    for pattern, question in bare_actions:
        if re.fullmatch(pattern, compact):
            return question if chinese else _contextual_unknown_blocker(transcript)
    return ""


def _unresolved_prior_reference(text: str) -> str:
    """Find a reference to context outside the current task boundary."""
    chinese_match = _PRIOR_REF_ZH_RE.search(text)
    if chinese_match:
        reference = re.sub(r"\s+", "", chinese_match.group(1))
        later_text = text[chinese_match.end() :]
        reference_noun_match = _PRIOR_REF_NOUN_RE.search(reference)
        reference_noun = reference_noun_match.group(0) if reference_noun_match else reference
        definition = re.search(
            rf"(?:我(?:刚才|刚刚|之前)?说的)?"
            rf"(?:那个|这个|那份|这份)?\s*{re.escape(reference_noun)}\s*"
            r"(?:指的是|具体(?:是|指)|就是|是)\s*"
            r"([^\n。！？!?]{2,})",
            later_text,
            flags=re.IGNORECASE,
        )
        if definition and _has_meaningful_reference_definition(definition.group(1)):
            return ""
        return reference

    english_match = _PRIOR_REF_EN_RE.search(text)
    if english_match:
        return " ".join(english_match.group(1).split())
    return ""


def _has_meaningful_reference_definition(value: str) -> bool:
    normalized = re.sub(r"\s+", "", value).strip("，,；;：:")
    if len(normalized) < 2:
        return False
    vague_only = (
        r"(?:那个|这个|它|之前的|刚才的|刚刚的)",
        r"(?:不知道|不清楚|没想好|还没定|之后再说|以后再说)",
    )
    return not any(re.fullmatch(pattern, normalized) for pattern in vague_only)


def _contextual_unknown_blocker(transcript: str) -> str:
    actionable = _actionable_task_text(transcript)
    if _contains_cjk(transcript):
        if "整理" in actionable:
            return "你希望我整理哪个对象，以及需要保留哪些内容？"
        if "分析" in actionable:
            return "你希望我分析哪个对象，以及要判断什么问题？"
        if any(marker in actionable for marker in ("修复", "修改")):
            return "请指出需要修复或修改的对象，以及现在具体哪里不符合预期。"
        if any(marker in actionable for marker in ("写", "生成", "输出", "制作")):
            return "请说明要生成的内容主题，以及主要给谁使用。"
        return "请说明这次需要我处理的具体对象和目标。"
    return "Please specify the concrete object to work on and the goal for this task."


def _is_generic_intake_question(question: str) -> bool:
    normalized = question.lower()
    markers = (
        "demo、草稿",
        "demo, draft",
        "具体结果",
        "交付什么结果",
        "最终交付什么",
        "目前已经做到哪一步",
        "需要我从哪里开始",
        "有哪些必须遵守的要求",
        "当前有什么会阻止",
        "还有哪项背景",
        "有哪份必须使用的材料",
        "对象、范围或要求",
        "concrete result",
        "what outcome",
        "what should i deliver",
        "object, scope, or requirement",
    )
    return any(marker in normalized for marker in markers)


def _question_addresses_contextual_gap(
    question: str,
    *,
    blocker: str,
    transcript: str,
) -> bool:
    if _is_generic_intake_question(question):
        return False
    normalized = question.lower()
    if _named_output_format(_actionable_task_text(transcript)):
        return any(
            marker in normalized
            for marker in (
                "内容",
                "主题",
                "写什么",
                "整理什么",
                "记录什么",
                "包含哪些",
                "哪些数据",
                "哪些字段",
                "面向谁",
                "content",
                "topic",
                "subject",
                "data or fields",
            )
        )
    if "课程项目" in blocker or "course project" in blocker.lower():
        return any(
            marker in normalized
            for marker in ("选题", "问题", "要求", "功能", "范围", "做到", "目标", "topic", "scope")
        )
    if "实验" in blocker or "experiment" in blocker.lower():
        return any(
            marker in normalized
            for marker in (
                "验证",
                "想法",
                "假设",
                "代码",
                "数据",
                "论文",
                "方法",
                "目标",
                "起点",
                "test",
                "hypothesis",
                "code",
                "data",
                "paper",
            )
        )
    return True


def _has_artifact_subject(text: str) -> bool:
    """Return whether a format request also says what belongs in the artifact."""
    residue = _actionable_task_text(text).lower()
    for cleanup_re in _ARTIFACT_CLEANUP_RES:
        residue = cleanup_re.sub(" ", residue)
    residue = _RESIDUE_PUNCT_RE.sub("", residue)
    if residue in {"你", "您", "我", "给我", "就是", "内容", "结果", "任务"}:
        return False
    return len(residue) >= 2


def _has_project_scope(text: str) -> bool:
    """Return whether a course-project request names a concrete topic, requirement, or artifact."""
    normalized = _COURSE_LABEL_RE.sub(" ", text.lower())
    scope_markers = (
        "题目",
        "选题",
        "主题",
        "要求",
        "实现",
        "功能",
        "算法",
        "系统",
        "可视化",
        "报告",
        "代码",
        "数据",
        "problem",
        "requirement",
        "implement",
        "visualizer",
        "report",
        "code",
    )
    return any(marker in normalized for marker in scope_markers)


def _looks_like_executable_experiment(text: str) -> bool:
    normalized = text.lower()
    return bool(
        _EXPERIMENT_TRIGGER_RE.search(normalized) and _EXPERIMENT_READY_RE.search(normalized)
    )


def _looks_like_concrete_deliverable(text: str) -> bool:
    normalized = text.strip().lower()
    if not normalized:
        return False
    chinese_actions = (
        "帮我",
        "我要",
        "我想要",
        "希望你",
        "需要你",
        "给我",
        "做一个",
        "写",
        "生成",
        "创建",
        "修改",
        "修复",
        "输出",
        "交付",
        "要交",
        "记录",
        "提取",
        "识别",
        "读取",
        "保存",
        "转换",
        "检查",
        "对比",
        "查找",
        "制作",
        "整理",
        "列出",
        "画",
        "分析",
        "实现",
        "告诉我",
    )
    chinese_outputs = (
        "demo",
        "示例",
        "例子",
        "草稿",
        "初稿",
        "本地原型",
        "最小原型",
        "简单原型",
        "最小版本",
        "代码",
        "脚本",
        "页面",
        "网页",
        "摘要",
        "总结",
        "清单",
        "列表",
        "表格",
        "图表",
        "测试用例",
        "文档",
        "word",
        "docx",
        "pdf",
        "ppt",
        "pptx",
        "powerpoint",
        "演示文稿",
        "excel",
        "xlsx",
        "markdown",
        "文件",
        "内容",
        "文字",
        "标题",
        "答案",
        "报告",
        "分析结论",
        "原因",
        "建议",
        "结果",
    )
    if any(action in normalized for action in chinese_actions) and any(
        output in normalized for output in chinese_outputs
    ):
        return True
    return bool(_CONCRETE_DELIVERABLE_EN_RE.search(normalized))


def _normalize_blocking_questions(raw_questions: list[Any], *, transcript: str) -> list[str]:
    chinese_intake = _contains_cjk(transcript)
    translations = {
        "what outcome should this task achieve": "你希望我最终交付什么结果？",
        "what is the current state or starting point": "目前已经做到哪一步，需要我从哪里开始？",
        "what constraints, requirements, or limits apply": "有哪些必须遵守的要求或限制？",
        "what problem or blocker needs to be addressed": "当前有什么会阻止我开始的问题？",
        "what background context matters for this task": "还有哪项背景会直接影响执行？",
        "what files, images, links, or references should be used": "有哪份必须使用的材料或参考文件？",
    }
    normalized: list[str] = []
    seen: set[str] = set()
    for raw_question in raw_questions:
        question = str(raw_question).strip()
        if not question:
            continue
        if chinese_intake and not _contains_cjk(question):
            lowered = question.lower().rstrip("?. ")
            question = next(
                (translated for marker, translated in translations.items() if marker in lowered),
                _localized_model_question(question, transcript),
            )
        if _is_generic_intake_question(question):
            continue
        if _question_is_already_answered(question, transcript):
            continue
        if not question or question in seen:
            continue
        seen.add(question)
        normalized.append(question)
        if len(normalized) == 1:
            break
    return normalized


def _raw_readiness_questions(data: dict[str, Any], *, transcript: str) -> list[Any]:
    raw_gaps = data.get("blocking_gaps")
    if isinstance(raw_gaps, list):
        grounded: list[Any] = []
        normalized_transcript = " ".join(transcript.lower().split())
        for gap in raw_gaps:
            if not isinstance(gap, dict):
                continue
            question = str(gap.get("question", "")).strip()
            evidence = " ".join(str(gap.get("evidence", "")).lower().split()).strip("“”\"' ")
            missing_decision = str(gap.get("missing_decision", "")).strip()
            why_blocking = str(gap.get("why_blocking", "")).strip()
            if (
                question
                and evidence
                and missing_decision
                and why_blocking
                and evidence in normalized_transcript
            ):
                grounded.append(question)
        return grounded
    raw_questions = data.get("blocking_questions", [])
    return raw_questions if isinstance(raw_questions, list) else []


def _localized_model_question(question: str, transcript: str) -> str:
    lowered = question.lower()
    if any(marker in lowered for marker in ("dataset", "data set")):
        return "这次实验或分析要使用哪个数据集？"
    if any(marker in lowered for marker in ("repository", "repo", "codebase")):
        return "这项任务要以哪个代码仓库或项目目录为起点？"
    if any(
        marker in lowered
        for marker in ("recipient", "send to", "publish to", "deploy to", "budget", "cost", "spend")
    ):
        return consequential_confirmation_question(transcript)
    if any(marker in lowered for marker in ("conflict", "which requirement")):
        return _requirement_conflict_question(transcript)
    return _contextual_start_blocker(transcript)


def _explicit_facts_from_segment(text: str) -> list[dict[str, str]]:
    extractors = (
        ("output_format", _named_output_format),
        ("response_language", _named_response_language),
        ("implementation_stack", _named_implementation_stack),
        ("deadline", _named_deadline),
        ("budget", _named_budget),
        ("dataset", _named_dataset),
    )
    facts: list[dict[str, str]] = []
    for key, extractor in extractors:
        value = extractor(text)
        if value:
            facts.append({"key": key, "value": value})
    return facts


def _merge_filled_facts(
    model_facts: list[Any], deterministic_facts: list[dict[str, str]]
) -> list[Any]:
    model_keys = {
        _normalize_key(str(fact.get("key", ""))) for fact in model_facts if isinstance(fact, dict)
    }
    missing_local_facts = [
        fact for fact in deterministic_facts if _normalize_key(fact["key"]) not in model_keys
    ]
    return [*model_facts, *missing_local_facts]


def _named_output_format(text: str) -> str:
    normalized = text.lower()
    return next(
        (label for pattern, label in _OUTPUT_FORMAT_PATTERNS if pattern.search(normalized)), ""
    )


def _named_response_language(text: str) -> str:
    normalized = text.lower()
    return next(
        (label for pattern, label in _RESPONSE_LANGUAGE_PATTERNS if pattern.search(normalized)), ""
    )


def _named_implementation_stack(text: str) -> str:
    matches = _STACK_RE.findall(text)
    return "、".join(dict.fromkeys(match.strip() for match in matches))


def _named_deadline(text: str) -> str:
    normalized = " ".join(text.split())
    match = _DEADLINE_RE.search(normalized)
    return match.group(0).strip() if match else ""


def _named_budget(text: str) -> str:
    normalized = " ".join(text.split())
    match = _BUDGET_RE.search(normalized)
    return match.group(0).strip() if match else ""


def _named_dataset(text: str) -> str:
    match = _DATASET_RE.search(text)
    return match.group(1).strip("，。,. ") if match else ""


def _explicit_blocking_questions(transcript: str) -> list[str]:
    normalized = " ".join(transcript.split())
    unresolved_markers = (
        "还没决定",
        "没有决定",
        "尚未决定",
        "还没确定",
        "没有确定",
        "尚未确定",
        "还没选",
        "没有选",
        "必须由我确认",
        "需要我确认",
        "不要替我决定",
        "之后再告诉你",
        "not decided",
        "not determined",
        "haven't decided",
        "must ask me",
    )
    categories = (
        (("选题", "主题", "方向", "topic"), "请确认这次要采用的选题或方向。"),
        (("技术栈", "框架", "语言", "framework", "stack"), "请确认这次要采用的技术栈或框架。"),
        (("数据集", "dataset"), "请确认这次要使用的数据集。"),
        (("指标", "评价标准", "metric"), "请确认判断结果是否达标的指标。"),
        (("截止", "时间", "deadline"), "请确认必须完成的时间节点。"),
        (("预算", "费用", "付费", "budget", "cost"), "请确认本次允许的预算上限。"),
        (("格式", "交付", "输出", "format", "deliverable"), "请确认最终需要的交付形式。"),
    )
    delegated_markers = (
        "你直接决定",
        "你来决定",
        "你自己决定",
        "你直接选",
        "你来选",
        "你自己选",
        "不用问我",
        "不需要我确认",
        "无需确认",
        "use your judgment",
        "you decide",
    )
    questions: list[str] = []
    clauses = [part.strip() for part in _SIMPLE_CLAUSE_SPLIT_RE.split(normalized) if part.strip()]
    for index, clause in enumerate(clauses):
        lowered = clause.lower()
        if not any(marker in lowered for marker in unresolved_markers):
            continue
        if any(marker in lowered for marker in delegated_markers):
            continue
        matched_category = next(
            (
                (markers, candidate)
                for markers, candidate in categories
                if any(marker in lowered for marker in markers)
            ),
            None,
        )
        markers, question = matched_category or (
            (),
            "你刚才保留了一项必须由你决定的关键选择，请确认具体采用哪一个方案。",
        )
        later_clauses = clauses[index + 1 :]
        if markers and any(
            _later_clause_resolves_gap(
                later_clause,
                category_markers=markers,
                question=question,
                unresolved_markers=unresolved_markers,
                delegated_markers=delegated_markers,
            )
            for later_clause in later_clauses
        ):
            continue
        if question not in questions:
            questions.append(question)
        if len(questions) == 2:
            break
    return questions


def _later_clause_resolves_gap(
    clause: str,
    *,
    category_markers: tuple[str, ...],
    question: str,
    unresolved_markers: tuple[str, ...],
    delegated_markers: tuple[str, ...],
) -> bool:
    lowered = clause.lower()
    if any(marker in lowered for marker in unresolved_markers):
        return False
    if _question_is_already_answered(question, clause):
        return True
    if not any(marker in lowered for marker in category_markers):
        return False
    if any(marker in lowered for marker in delegated_markers):
        return True
    assignment_markers = (
        "就用",
        "使用",
        "采用",
        "确定为",
        "确定",
        "选择",
        "选用",
        "定为",
        "就是",
        "指标用",
        "metric is",
        "use ",
        "using ",
        "is ",
    )
    return any(marker in lowered for marker in assignment_markers)


def _question_is_already_answered(question: str, transcript: str) -> bool:
    normalized_question = question.lower()
    categories = (
        (
            (
                "交付",
                "具体结果",
                "结果形式",
                "输出形式",
                "output",
                "outcome",
                "deliver",
                "result format",
            ),
            lambda: bool(
                _named_output_format(transcript) or _looks_like_concrete_deliverable(transcript)
            ),
        ),
        (("中文", "英文", "语言", "language"), lambda: bool(_named_response_language(transcript))),
        (
            ("技术栈", "框架", "编程语言", "framework", "technology", "stack"),
            lambda: bool(_named_implementation_stack(transcript)),
        ),
        (
            ("截止", "时间节点", "什么时候", "deadline", "due"),
            lambda: bool(_named_deadline(transcript)),
        ),
        (("预算", "费用", "多少钱", "budget", "cost"), lambda: bool(_named_budget(transcript))),
        (("数据集", "dataset"), lambda: bool(_named_dataset(transcript))),
        (
            ("参考", "模仿", "风格", "reference", "style"),
            lambda: bool(_STYLE_REF_RE.search(transcript)),
        ),
    )
    return any(
        any(marker in normalized_question for marker in markers) and answered()
        for markers, answered in categories
    )

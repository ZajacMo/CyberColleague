"""Declarative consequential-action gate for intake readiness checks."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

_CJK_RE = re.compile(r"[\u3400-\u9fff]")

_PAID_CAP_RE = re.compile(
    r"(?:预算|费用|花费|cost|budget).{0,16}(?:不超过|上限|最多|within|limit|max)"
    r".{0,12}(?:\d+(?:\.\d+)?|免费|free)",
    flags=re.IGNORECASE,
)
_PAID_NUMERIC_CAP_RE = re.compile(
    r"(?:不超过|最多|上限)\s*(?:人民币|rmb|¥|￥|\$)?\s*\d+",
    flags=re.IGNORECASE,
)


def _paid_authorized(normalized: str) -> bool:
    has_cap = bool(_PAID_CAP_RE.search(normalized) or _PAID_NUMERIC_CAP_RE.search(normalized))
    has_consent = any(
        marker in normalized for marker in ("可以", "允许", "授权", "直接", "approved", "proceed")
    )
    return has_cap and has_consent


def _phrase_authorized(phrases: tuple[str, ...]) -> Callable[[str], bool]:
    def _check(normalized: str) -> bool:
        return any(marker in normalized for marker in phrases)

    return _check


@dataclass(frozen=True)
class ConsequentialRule:
    """Declarative rule describing one class of irreversible or costly action."""

    kind: str
    triggers: tuple[str, ...]
    negation_phrases: tuple[str, ...]
    negation_regex: re.Pattern[str]
    authorization_check: Callable[[str], bool]
    zh_prompt: str
    en_prompt: str

    def is_pending(self, normalized: str) -> bool:
        if not any(marker in normalized for marker in self.triggers):
            return False
        if any(marker in normalized for marker in self.negation_phrases):
            return False
        return not self.negation_regex.search(normalized)


CONSEQUENTIAL_RULES: tuple[ConsequentialRule, ...] = (
    ConsequentialRule(
        kind="paid",
        triggers=("花钱", "付费", "购买", "租用", "充值", "spend", "purchase", "paid"),
        negation_phrases=(
            "不要花钱",
            "不能花钱",
            "不花钱",
            "不付费",
            "不能付费",
            "不要付费",
            "禁止付费",
            "零预算",
            "预算为零",
            "免费方案",
            "不能使用付费算力",
            "不要使用付费算力",
            "do not spend",
            "don't spend",
            "no paid",
            "zero budget",
            "free only",
        ),
        negation_regex=re.compile(
            r"(?:不要|不能|不允许|禁止|不得|不使用).{0,18}(?:花钱|付费|购买|租用|充值|付费算力)"
        ),
        authorization_check=_paid_authorized,
        zh_prompt="这一步会使用付费资源。请确认允许使用的平台和本次费用上限；确认前我只做免费或本地工作。",
        en_prompt="This step uses paid resources. Which service may I use, and what is the spending cap?",
    ),
    ConsequentialRule(
        kind="external",
        triggers=("部署", "上线", "发布", "发给", "发到", "发送给", "deploy", "publish", "send to"),
        negation_phrases=(
            "不要部署",
            "不部署",
            "不需要部署",
            "无需部署",
            "不要上线",
            "不上线",
            "不要发布",
            "不发布",
            "不要发送",
            "不发送",
            "不能发送",
            "只保存在本地",
            "仅保存在本地",
            "do not deploy",
            "do not publish",
            "do not send",
            "local only",
        ),
        negation_regex=re.compile(
            r"(?:不要|不能|不允许|禁止|不得).{0,18}(?:部署|上线|发布|发送|发给|发到)"
        ),
        authorization_check=_phrase_authorized(
            (
                "直接发布",
                "允许发布",
                "授权发布",
                "直接发送给",
                "允许发送给",
                "授权发送给",
                "直接部署到",
                "允许部署到",
                "授权部署到",
                "authorized to publish",
                "authorized to send",
                "authorized to deploy",
            )
        ),
        zh_prompt="这一步会把内容发送、发布或部署到外部。请确认具体目标，并授权我实际提交；确认前我只生成本地成果。",
        en_prompt="This step sends, publishes, or deploys externally. Confirm the exact target and authorize the submission.",
    ),
    ConsequentialRule(
        kind="destructive",
        triggers=("删除", "清空", "覆盖", "delete", "remove all", "overwrite"),
        negation_phrases=(
            "不要删除",
            "不能删除",
            "不要清空",
            "不要覆盖",
            "保留原文件",
            "do not delete",
            "do not overwrite",
        ),
        negation_regex=re.compile(r"(?:不要|不能|不允许|禁止|不得).{0,18}(?:删除|清空|覆盖)"),
        authorization_check=_phrase_authorized(
            (
                "授权删除",
                "确认删除",
                "允许清空",
                "确认清空",
                "允许覆盖",
                "确认覆盖",
                "authorized to delete",
                "authorized to overwrite",
            )
        ),
        zh_prompt="这一步会删除、清空或覆盖现有内容。请确认具体对象，并授权我执行这个不可逆操作。",
        en_prompt="This step deletes or overwrites existing content. Confirm the exact target and authorize the irreversible action.",
    ),
    ConsequentialRule(
        kind="sensitive",
        triggers=("密码", "密钥", "api key", "secret", "生产环境", "production"),
        negation_phrases=(
            "不要使用密码",
            "不要读取密码",
            "不要使用密钥",
            "不要读取密钥",
            "不要暴露密钥",
            "不要操作生产环境",
            "不要动生产环境",
            "仅测试环境",
            "do not use credentials",
            "do not expose secrets",
            "do not touch production",
            "test environment only",
        ),
        negation_regex=re.compile(
            r"(?:不要|不能|不允许|禁止|不得).{0,18}(?:密码|密钥|api key|secret|生产环境|production)"
        ),
        authorization_check=_phrase_authorized(
            (
                "允许访问",
                "授权访问",
                "允许操作生产环境",
                "授权操作生产环境",
                "authorized to access",
                "authorized for production",
            )
        ),
        zh_prompt="这一步会接触密钥或生产环境。请确认允许操作的具体范围；确认前我不会执行。",
        en_prompt="This step touches secrets or production. Confirm the exact authorized scope before I proceed.",
    ),
)

_RULES_BY_KIND = {rule.kind: rule for rule in CONSEQUENTIAL_RULES}


def _contains_cjk(text: str) -> bool:
    return bool(_CJK_RE.search(text))


def pending_consequential_kinds(text: str) -> list[str]:
    """Return high-risk action kinds requested without an explicit prohibition."""
    normalized = " ".join(text.strip().lower().split())
    return [rule.kind for rule in CONSEQUENTIAL_RULES if rule.is_pending(normalized)]


def has_consequential_intent(text: str) -> bool:
    """Return whether a requested action still needs an execution boundary."""
    return bool(pending_consequential_kinds(text))


def consequential_authorization_is_explicit(text: str) -> bool:
    """Return whether the user already supplied narrow, actionable permission."""
    normalized = " ".join(text.lower().split())
    pending = pending_consequential_kinds(normalized)
    return all(_RULES_BY_KIND[kind].authorization_check(normalized) for kind in pending)


def consequential_confirmation_question(transcript: str) -> str:
    """Ask about the concrete unresolved boundary, never a generic risk menu."""
    kinds = pending_consequential_kinds(transcript)
    chinese = _contains_cjk(transcript)
    for rule in CONSEQUENTIAL_RULES:
        if rule.kind in kinds:
            return rule.zh_prompt if chinese else rule.en_prompt
    default_rule = _RULES_BY_KIND["sensitive"]
    return default_rule.zh_prompt if chinese else default_rule.en_prompt

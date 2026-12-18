"""Safe, offline parsers for prompt packs and public GitHub Releases metadata."""

import json
import re
from hashlib import sha256
from urllib.parse import urlsplit
from library import current, entry, validate
from prompt_tools import parse

VERSION = "3.0.2"
MAX_PACK = 4 * 1024**2
MAX_EXE = 256 * 1024**2


FEATURED = {
    "创作 · 从选题到发布": [
        (
            "选题分镜",
            "针对【目标受众】的【真实困扰】，从三个互不重复的角度策划短视频。每个角度给出开场问题、可拍画面和一个能验证的结论。",
            "选题 视频",
        ),
        (
            "文案体检",
            "以【读者】的视角审阅下文，指出哪句难懂、哪处需要证据。按优先级列出修改建议，并给出一版保留原作者语气的改稿。\n【正文】",
            "编辑 审校",
        ),
        (
            "封面方案",
            "为【主题】设计三版【比例=3:4】封面方案，分别描述视觉焦点、色彩、留白和不超过十二字的标题。",
            "封面 设计",
        ),
    ],
    "办公 · 会议与决策": [
        (
            "会议行动项",
            "从会议记录提取明确承诺，整理任务、责任人、截止时间和依据原句。缺失信息写待确认，不要猜测。\n【会议记录】",
            "会议 纪要",
        ),
        (
            "方案比较",
            "围绕【目标】，用同一组标准比较【候选方案】。列出可逆性、资源投入、风险、缺失数据，并提出最低成本的验证方法。",
            "决策 对比",
        ),
        (
            "周报草稿",
            "将【一周记录】整理成给【读者】的周报，依次列出已有结果、证据、阻塞和下周行动。保留原始数字，不夸大贡献。",
            "周报 写作",
        ),
    ],
    "开发 · 从需求到验收": [
        (
            "梳理边界",
            "把【需求】拆成用户故事、非目标和待澄清问题。每个故事提供一个可验证的验收场景，明确失败时用户看到的反馈。",
            "需求 产品",
        ),
        (
            "排错路径",
            "根据【现象】和【已知日志】，按可能性列出故障原因。每项给出一个低风险验证步骤、预期结果和排除条件。",
            "排错 验证",
        ),
        (
            "回归设计",
            "针对【改动摘要】整理最小回归集。每项写清前置条件、输入、预期结果和覆盖风险。优先检查兼容性与数据完整性。",
            "测试 回归",
        ),
    ],
}


def featured(name):
    return [
        entry(t, b, "精选/" + name.split(" · ")[0], tags)
        for t, b, tags in FEATURED[name]
    ]


def pack_rows(data):
    if len(data) > MAX_PACK:
        raise ValueError("分享包不能超过 4 MB。")
    items = json.loads(data.decode("utf-8-sig"))
    if isinstance(items, dict):
        items = items.get("prompts")
    if not isinstance(items, list) or not 1 <= len(items) <= 2000:
        raise ValueError("需要含 1 至 2000 条模板的 JSON 数组或分享包。")
    rows = []
    for i, item in enumerate(items, 1):
        if not isinstance(item, dict):
            raise ValueError(f"第 {i} 条模板格式错误。")
        tags = item.get("tags", "")
        if isinstance(tags, list) and all(isinstance(t, str) for t in tags):
            tags = " ".join(tags)
        r = entry(
            item.get("title", ""), item.get("body", ""), item.get("cat", "未分类"), tags
        )
        validate(r)
        if len(r["cat"]) > 512 or not all(part.strip() for part in r["cat"].split("/")):
            raise ValueError(f"第 {i} 条分类路径无效或过长。")
        if any("\x00" in v for v in current(r).values()):
            raise ValueError("模板中含有无效字符。")
        parse(r["body"])
        rows.append(r)
    return rows


def serialize(rows):
    data = json.dumps(
        {"format": "PromptDesk-Pack-1", "prompts": [current(r) for r in rows]},
        ensure_ascii=False,
        indent=2,
    ).encode()
    pack_rows(data)
    return data


def merge(existing, selection):
    seen = {tuple(current(r).values()) for r in existing}
    additions = []
    for r in selection:
        fields = current(r)
        key = tuple(fields.values())
        if key not in seen:
            seen.add(key)
            additions.append(entry(**fields))
    return additions


def repo_slug(value):
    if not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}", value
    ) or value.split("/")[1] in (".", ".."):
        raise ValueError("请填入可信 GitHub 公开仓库的 owner/repo，不要填网址或密钥。")
    return value


def contents(repo, path):
    if len(path) > 256 or not re.fullmatch(
        r"(?:[\w-]+/)*[\w.-]+\.json", path, re.ASCII
    ):
        raise ValueError("请填写 .json 相对路径，可用英文字母、数字、下划线及短横线。")
    return f"https://api.github.com/repos/{repo_slug(repo)}/contents/{path}"


def release(repo, data):
    repo_slug(repo)
    tag = data.get("tag_name", "")
    if (
        data.get("draft")
        or data.get("prerelease")
        or not isinstance(tag, str)
        or not re.fullmatch(r"v?\d{1,5}\.\d{1,5}\.\d{1,5}", tag, re.ASCII)
    ):
        raise ValueError("仅支持正式版本，标签格式为 v3.0.2。")
    version = tag.removeprefix("v")
    if tuple(map(int, version.split("."))) <= tuple(map(int, VERSION.split("."))):
        return None
    name = f"PromptDesk-{version}-Windows-x64-Setup.exe"
    url = f"https://github.com/{repo}/releases/download/{tag}/{name}"
    for asset in data.get("assets", []):
        if asset.get("name") != name:
            continue
        size = asset.get("size", 0)
        digest = asset.get("digest")
        if (
            type(size) is not int
            or not 0 < size <= MAX_EXE
            or not isinstance(digest, str)
            or not re.fullmatch("sha256:[0-9a-f]{64}", digest)
        ):
            raise ValueError(
                "找到新版 "
                + version
                + "，缺少有效的 GitHub SHA-256 摘要或文件大小异常，已阻止下载。"
            )
        if str(asset.get("browser_download_url", "")).casefold() != url.casefold():
            raise ValueError("安装包链接与指定仓库不符，已阻止下载。")
        return dict(
            repo=repo,
            version=version,
            name=name,
            size=size,
            digest=digest[7:],
            url=asset["browser_download_url"],
        )
    raise ValueError(f"找到新版 {version}，尚未提供 {name}。")


def trusted_redirect(url):
    u = urlsplit(url)
    return (
        u.scheme == "https"
        and u.netloc
        in {"release-assets.githubusercontent.com", "objects.githubusercontent.com"}
        and u.path.startswith("/")
    )


def verify(asset, raw):
    if (
        len(raw) != asset["size"]
        or sha256(raw).hexdigest() != asset["digest"]
        or not raw.startswith(b"MZ")
    ):
        raise ValueError("安装包大小、格式或 SHA-256 不符，已阻止安装。")

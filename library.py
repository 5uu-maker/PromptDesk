"""Local library. All data and preferences are committed as one atomic document."""

import os
import re
import json
import copy
import tempfile
import uuid
from vault import Vault
from datetime import datetime

FIELDS = ("title", "cat", "tags", "body")


def current(r):
    return {k: r[k] for k in FIELDS}


def entry(title, body, cat="未分类", tags=""):
    return dict(id=uuid.uuid4().hex, title=title, body=body, cat=cat, tags=tags)


def empty():
    return dict(rows=[], cats=[], trash=[], stars=[], recent=[])


def categories(d):
    paths = {}
    for name in [*d["cats"], *(r["cat"] for r in d["rows"])]:
        parts = name.split("/")
        for i in range(1, len(parts) + 1):
            paths["/".join(parts[:i])] = None
    return list(paths)


def revise(row, changes):
    result = {**row, **changes}
    if current(row) != current(result):
        old = dict(at=datetime.now().isoformat(timespec="seconds"), row=current(row))
        result["history"] = [old, *row.get("history", [])[:29]]
    return result


def validate(r):
    if not all(isinstance(r.get(k), str) for k in FIELDS) or not all(
        r[k].strip() for k in ("body", "cat", "title")
    ):
        raise ValueError("请填写标题、分类和正文，所有字段均须为文本。")
    if any("\n" in r[k] or "\r" in r[k] for k in ("title", "cat", "tags")):
        raise ValueError("标题、分类和标签须为单行文字。")


def check(d):
    codes = set()
    for r in d["rows"]:
        code = r.get("code", "")
        if code != "":
            if not isinstance(code, str) or not re.fullmatch(
                r":[a-z][a-z0-9]{1,15}", code
            ):
                raise ValueError(
                    "快捷输入请用英文冒号和 2 至 16 位小写字母或数字，以字母开头，如 :xhs。"
                )
            if code in codes:
                raise ValueError("已有提示词使用这个短码，请换一个。")
            codes.add(code)
    seen = set()
    for k in empty():
        if not isinstance(d.get(k), list):
            raise ValueError("备份缺少字段 " + k)
    for r in d["rows"] + d["trash"]:
        validate(r)
        if not isinstance(r["id"], str) or not r["id"] or r["id"] in seen:
            raise ValueError("条目编号重复或缺失。")
        seen.add(r["id"])
        if (
            type(r.get("uses", 0)) is not int
            or r.get("uses", 0) < 0
            or not isinstance(r.get("pinned", False), bool)
        ):
            raise ValueError("使用次数或置顶标记无效。")
        images = r.get("images", [])
        if (
            not isinstance(images, list)
            or len(images) > 4
            or any(
                not isinstance(x, str) or len(x) > 2000000 or not x.startswith("/9j/")
                for x in images
            )
        ):
            raise ValueError("参考图格式或数量无效。")
        for v in r.get("history", []):
            validate(v["row"])
            datetime.fromisoformat(v["at"])
    if not all(isinstance(c, str) for c in d["cats"]):
        raise ValueError("分类格式错误。")
    active = {r["id"] for r in d["rows"]}
    for k in ["stars", "recent"]:
        if not set(d[k]) <= active or len(d[k]) != len(set(d[k])):
            raise ValueError("收藏或最近记录无效。")


def read_library(raw):
    doc = json.loads(raw.decode("utf-8-sig"))
    if doc.get("format") not in ("PromptDesk-2.4", "PromptDesk-3.0"):
        raise ValueError("请选择完整备份，普通文件请使用批量导入。")
    d = doc["data"]
    check(d)
    return d


def encode(d):
    check(d)
    return json.dumps(
        {"format": "PromptDesk-3.0", "data": d}, ensure_ascii=False, indent=2
    ).encode()


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.replace(name, path)
    finally:
        from pathlib import Path

        Path(name).unlink(missing_ok=True)


def filter_rows(d, group, query, prefs):
    rows = d["trash"] if group == "trash" else d["rows"]
    if group == "stars":
        rows = [r for r in rows if r["id"] in prefs["stars"]]
    if group == "recent":
        index = {r["id"]: r for r in rows}
        rows = [index[k] for k in prefs["recent"] if k in index]
    if group.startswith("cat/"):
        rows = [
            r
            for r in rows
            if r["cat"] == group[4:] or r["cat"].startswith(group[4:] + "/")
        ]
    if not query.strip():
        return rows
    return [
        r
        for r in rows
        if all(
            t in " ".join([*current(r).values(), r.get("code", "")]).casefold()
            for t in query.casefold().split()
        )
    ]


class Library:
    def __init__(self, home, password=None):
        self.vault = Vault(password)
        self.home = home
        self.backups = home / "backups"
        self.file = home / "library.json"
        if not self.file.exists():
            sample = empty()
            sample["rows"] = [
                entry(
                    "文章润色",
                    "请帮我润色以下文章，保留原意和事实，删除重复表达，并保持原作者的语气。",
                    "写作编辑",
                    "润色",
                ),
                entry(
                    "小红书笔记",
                    "围绕【主题】，为【读者】写一篇【字数=600】字的笔记，风格为【语气|轻松|专业|简洁】。",
                    "写作编辑",
                    "模板",
                ),
                entry(
                    "视频脚本",
                    "围绕【主题】写一分钟视频脚本。分镜列出画面、口播和字幕。",
                    "视频创作",
                ),
                entry(
                    "代码审查",
                    "请按风险从高到低列出缺陷、复现条件和最小修复建议。",
                    "程序开发",
                ),
            ]
            sample["rows"][1]["code"] = ":xhs"
            atomic(self.file, self.vault.seal(encode(sample)))
        self.reload()

    @property
    def prefs(self):
        return {k: self.d[k] for k in ("stars", "recent")}

    def reload(self):
        raw = self.file.read_bytes()
        self.d = self.open_data(raw)
        self.raw = raw

    def open_data(self, raw):
        return read_library(self.vault.open(raw))

    def protect(self, password):
        if password is not None and len(password) < 10:
            raise ValueError("请使用至少 10 个字符的密码。")
        new = Vault(password)
        raw = new.seal(encode(self.d))
        if read_library(new.open(raw)) != self.d or self.file.read_bytes() != self.raw:
            raise ValueError("数据发生变化，请刷新后再试。")
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        atomic(self.backups / (stamp + ".json"), self.raw if self.vault.key else raw)
        if self.file.read_bytes() != self.raw:
            raise ValueError("数据发生变化，请刷新后再试。")
        atomic(self.file, raw)
        self.vault, self.raw = new, raw

    def prefs_save(self, p):
        self.save({**self.d, **p}, False)

    def save(self, d, backup=True):
        raw = self.vault.seal(encode(d))
        if self.file.read_bytes() != self.raw:
            raise ValueError("文件有外部修改，请先保留草稿后按 F5 刷新。")
        if backup:
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            atomic(self.backups / (stamp + ".json"), self.raw)
        if self.file.read_bytes() != self.raw:
            raise ValueError("检测到外部修改，请刷新后重试。")
        atomic(self.file, raw)
        self.raw, self.d = raw, d

    def used(self, ident):
        d = self.d
        if not any(r["id"] == ident for r in d["rows"]):
            return
        rows = [
            dict(r, uses=r.get("uses", 0) + 1) if r["id"] == ident else r
            for r in d["rows"]
        ]
        self.save(
            dict(
                d,
                rows=rows,
                recent=[ident] + [k for k in d["recent"] if k != ident][:49],
            ),
            False,
        )

    def lookup(self, old, restore=False):
        r = next(
            (r for r in self.d["trash" if restore else "rows"] if r["id"] == old["id"]),
            None,
        )
        if r is None or any(
            old.get(k) != r.get(k) for k in old.keys() | r.keys() if k != "uses"
        ):
            raise ValueError("记录已变动，请刷新后再操作。")
        return r

    def change(self, row, old=None, restore=False):
        if old:
            old = self.lookup(old, restore)
        d = copy.deepcopy(self.d)
        code = row.get("code", (old or {}).get("code", "")).strip()
        images = row.get("images", (old or {}).get("images", []))
        row = (
            revise(old, current(row))
            if old
            else {**current(row), "id": uuid.uuid4().hex}
        )
        for k, v in [("code", code), ("images", images)]:
            if v:
                row[k] = v
            else:
                row.pop(k, None)
        if restore:
            d["trash"].remove(old)
        if old and not restore:
            d["rows"][d["rows"].index(old)] = row
        else:
            d["rows"].insert(0, row)
        self.save(d)
        return row["id"]

    def delete(self, row):
        row = self.lookup(row)
        d = copy.deepcopy(self.d)
        d["rows"].remove(row)
        d["trash"].insert(0, row)
        for k in ("recent", "stars"):
            d[k] = [v for v in d[k] if v != row["id"]]
        self.save(d)

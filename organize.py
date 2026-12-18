"""Pure operations for the organizer. Keep the user's library untouched until save."""

from collections import defaultdict
import re
from unicodedata import normalize

import library


def folder_name(value):
    parts = [x.strip() for x in value.split("/")]
    if not all(parts) or any(c in value for c in "\n\r\0"):
        raise ValueError("请输入有效的文件夹路径。用 / 分层，每层都要有名称。")
    return "/".join(parts)


def inside(path, folder):
    return not folder or path == folder or path.startswith(folder + "/")


def folders(data):
    result = set()
    for name in [*data["cats"], *(r["cat"] for r in data["rows"])]:
        while name and name not in result:
            result.add(name)
            name = name.rpartition("/")[0]
    return sorted(result)


def counts(data):
    found = defaultdict(int)
    for row in data["rows"]:
        found[""] += 1
        path = row["cat"]
        while path:
            found[path] += 1
            path = path.rpartition("/")[0]
    return found


def change_folder(data, source, target):
    """Create (no source), remove empty leaf (no target), or move an entire subtree."""
    names = folders(data)
    if source and source not in names:
        raise ValueError("文件夹已不存在。")
    if target is None:
        if (
            not source
            or any(inside(x, source) and x != source for x in names)
            or counts(data)[source]
        ):
            raise ValueError("只能删除没有子目录、没有提示词的空文件夹。")
        return dict(data, cats=[x for x in names if x != source])
    target = folder_name(target)
    if target == source:
        return data
    if target in names or (source and inside(target, source)):
        raise ValueError("请使用新路径，不能与现有文件夹重名或移入自身。")
    if not source:
        return dict(data, cats=names + [target])

    def rename(path):
        return target + path[len(source) :] if inside(path, source) else path

    rows = [
        library.revise(r, {"cat": rename(r["cat"])}) if inside(r["cat"], source) else r
        for r in data["rows"]
    ]
    return dict(data, cats=[rename(x) for x in names], rows=rows)


def reorder(data, ids, before):
    """Insert a stable block before a row id, or at the end if before is None."""
    selected = set(ids)
    if before in selected:
        return data
    moving = [r for r in data["rows"] if r["id"] in selected]
    rest = [r for r in data["rows"] if r["id"] not in selected]
    if before is None:
        index = len(rest)
    else:
        index = next(i for i, r in enumerate(rest) if r["id"] == before)
    return dict(data, rows=rest[:index] + moving + rest[index:])


def batch(data, ids, action, value=""):
    keys = set(ids)
    chosen = [r for r in data["rows"] if r["id"] in keys]
    if not keys or len(chosen) != len(keys):
        raise ValueError("请重新选择需要整理的提示词。")
    if action == "trash":
        return dict(
            data,
            cats=folders(data),
            rows=[r for r in data["rows"] if r["id"] not in keys],
            trash=chosen + data["trash"],
            stars=[k for k in data["stars"] if k not in keys],
            recent=[k for k in data["recent"] if k not in keys],
        )
    if action == "move":
        value = folder_name(value)
    elif action not in {"pin", "add", "remove", "replace"}:
        raise ValueError("未知操作。")

    def changed(row):
        if row["id"] not in keys:
            return row
        if action == "pin":
            return dict(row, pinned=bool(value))
        if action == "move":
            edits = {"cat": value}
        else:
            old = row["tags"].split()
            incoming = value.split()
            if action == "add":
                incoming = old + incoming
            elif action == "remove":
                incoming = [x for x in old if x not in incoming]
            edits = {"tags": " ".join(dict.fromkeys(incoming))}
        if all(row[k] == v for k, v in edits.items()):
            return row
        return library.revise(row, edits)

    return dict(
        data,
        cats=folders(data) if action == "move" else data["cats"],
        rows=[changed(r) for r in data["rows"]],
    )


def shingles(text):
    s = re.sub(r"\s+", "", normalize("NFKC", text).casefold())
    if len(s) < 3:
        return {s}
    return {s[i : i + 3] for i in range(len(s) - 2)}


def similar(rows, limit=300):
    """Return exact text and near matches by trigram Dice overlap (>=80%).

    A shared prefix in corpus-frequency order is necessary to meet the threshold.
    Bound the number of results for large groups of identical prompts.
    """
    signatures = [shingles(r["body"]) for r in rows]
    frequency = defaultdict(int)
    for sig in signatures:
        for token in sig:
            frequency[token] += 1
    posting = defaultdict(list)
    found = []
    for i, sig in enumerate(signatures):
        # Dice >= 4/5 implies at least ceil(2/3 * |sig|) shared trigrams.
        tokens = sorted(sig, key=lambda t: (frequency[t], t))[: len(sig) // 3 + 1]
        candidates = set()
        for token in tokens:
            candidates.update(posting[token])
            posting[token].append(i)
        for j in sorted(candidates):
            other = signatures[j]
            if 3 * min(len(sig), len(other)) < 2 * max(len(sig), len(other)):
                continue
            score = 2 * len(sig & other) / (len(sig) + len(other))
            if score >= 0.80:
                found.append((score, j, i))
                if len(found) >= limit:
                    return sorted(found, key=lambda v: -v[0])
    return sorted(found, key=lambda v: -v[0])


def compose(rows, separator="\n\n"):
    return separator.join(r["body"] for r in rows)

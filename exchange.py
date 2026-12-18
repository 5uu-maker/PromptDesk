"""Portable formats contain visible fields only, never preferences or revisions."""

from library import current, entry, validate, atomic, FIELDS
from prompt_tools import parse
from pathlib import Path
from zipfile import ZipFile
from io import BytesIO
import json
import re

HEADERS = ["标题", "分类", "标签", "正文"]
NAMES = dict(zip(HEADERS, FIELDS))
NAMES.update({x: x for x in FIELDS})
NAMES.update(
    category="cat",
    content="body",
    prompt="body",
    name="title",
    内容="body",
    提示词="body",
)
MARK = "<!-- PromptDesk 2.4 -->"


def markdown(rows):
    blocks = [MARK]
    for r in rows:
        fence = "~" * max([3] + [len(v) + 1 for v in re.findall("~+", r["body"])])
        blocks.append(
            f"## {r['title']}\n\n分类：{r['cat']}\n\n标签：{r['tags']}\n\n{fence}text\n{r['body']}\n{fence}"
        )
    return "\n\n".join(blocks) + "\n"


def md_rows(s, name):
    if s.startswith(MARK):
        pos = len(MARK)
        pattern = re.compile(
            r"\n\n## (.*?)\n\n分类：(.*?)\n\n标签：(.*?)\n\n(~{3,})text\n(.*?)\n\4(?=\n\n## |\n?\Z)",
            re.S,
        )
        while pos < len(s.rstrip()):
            m = pattern.match(s, pos)
            if not m:
                raise ValueError("Markdown 条目结构不完整，请检查标题和代码围栏。")
            yield dict(zip(FIELDS, m.group(1, 2, 3, 5)))
            pos = m.end()
    else:
        # Import ordinary Markdown as one complete document, including headings.
        yield dict(title=name, body=s)


def excel(rows):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    book = Workbook()
    ws = book.active
    ws.title = "提示词"
    ws.freeze_panes = "A2"
    ws.append(HEADERS)
    for c, w in zip(ws[1], [30, 22, 32, 90]):
        c.font = Font(name="Microsoft YaHei", color="FFFFFF", bold=True)
        c.fill = PatternFill("solid", fgColor="006C5B")
        ws.column_dimensions[c.column_letter].width = w
    for i, r in enumerate(rows, 2):
        for j, k in enumerate(FIELDS, 1):
            v = r[k]
            if len(v.encode("utf-16-le")) > 65534:
                raise ValueError(f"第 {i} 行超过 Excel 长度限制，请使用 JSON。")
            cell = ws.cell(i, j)
            cell.value = v
            cell.data_type = "s"
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        ws.row_dimensions[i].height = 65
    ws.auto_filter.ref = ws.dimensions
    out = BytesIO()
    book.save(out)
    book.close()
    return out.getvalue()


def sheet_rows(raw):
    from openpyxl import load_workbook

    with ZipFile(BytesIO(raw)) as z:
        if sum(x.file_size for x in z.infolist()) > 96 * 1024**2:
            raise ValueError("工作簿过大。")
    book = load_workbook(BytesIO(raw), read_only=True, keep_links=False)
    try:
        ws = book.worksheets[0]
        if (ws.max_column or 0) > 256 or (ws.max_row or 0) > 30000:
            raise ValueError("请将首张表限制在 256 列、30000 行以内。")
        it = ws.iter_rows()
        names = [NAMES.get(str(c.value).strip().lower()) for c in next(it, [])]
        keys = [n for n in names if n]
        if len(keys) != len(set(keys)) or not {"title", "body"} <= set(keys):
            raise ValueError("第一行须含唯一的标题、正文列，可选分类、标签。")
        for line in it:
            if any(c.data_type == "f" for c, k in zip(line, names) if k):
                yield None
            else:
                yield {
                    k: str(c.value) if c.value is not None else ""
                    for k, c in zip(names, line)
                    if k
                }
    finally:
        book.close()


def decode(raw, ext, name):
    if ext == ".xlsx":
        return list(sheet_rows(raw))
    text = raw.decode("utf-8-sig")
    if ext == ".md":
        return list(md_rows(text, name))
    if ext != ".json":
        raise ValueError("不支持此格式。")
    doc = json.loads(text)
    if isinstance(doc, dict):
        if "data" in doc and doc.get("format") == "PromptDesk-2.4":
            raise ValueError("完整备份请用「备份与还原」。")
        doc = doc.get("prompts", [doc])
    if not isinstance(doc, list):
        raise ValueError("JSON 需要提示词数组。")
    return doc


def export_file(path, rows):
    if not rows:
        raise ValueError("当前没有可导出的条目。")
    clean = [current(r) for r in rows]
    ext = path.suffix.lower()
    if ext == ".xlsx":
        data = excel(clean)
    elif ext == ".md":
        data = markdown(clean).encode()
    elif ext == ".json":
        data = json.dumps(clean, ensure_ascii=False, indent=2).encode()
    else:
        raise ValueError("请使用 .xlsx、.md 或 .json 后缀。")
    if decode(data, ext, path.stem) != clean:
        raise ValueError("导出回读与原文不同，请改用 JSON。")
    atomic(path, data)


def plan(files, existing):
    added = []
    errors = []
    skipped = 0
    known = {tuple(current(r).values()) for r in existing}
    for path in map(Path, files):
        ext = path.suffix.lower()
        try:
            if path.stat().st_size > 32 * 1024**2:
                raise ValueError("文件过大，请拆分后导入。")
            items = decode(path.read_bytes(), ext, path.stem)
        except Exception as exc:
            errors.append(f"{path.name}：{str(exc)[:100]}")
            continue
        for i, r in enumerate(items, 2 if ext == ".xlsx" else 1):
            try:
                if not isinstance(r, dict):
                    raise ValueError("格式错误或包含公式，请粘贴为文本。")
                fields = {NAMES[k]: v for k, v in r.items() if k in NAMES}
                if ext == ".xlsx" and not any(fields.values()):
                    continue
                if isinstance(fields.get("tags"), list):
                    fields["tags"] = " ".join(fields["tags"])
                row = entry(
                    fields.get("title", ""),
                    fields.get("body", ""),
                    fields.get("cat") or "未分类",
                    fields.get("tags", ""),
                )
                validate(row)
                parse(row["body"])
                ident = tuple(current(row).values())
                if ident in known:
                    skipped += 1
                    continue
                known.add(ident)
                added.append(row)
            except (ValueError, TypeError) as exc:
                errors.append(f"{path.name} · {i}：{exc}")
    return added, skipped, errors

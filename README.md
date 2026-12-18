![PromptDesk](docs/header.svg)

# PromptDesk · Windows 提示词库

在输入框里敲 `::`，搜一条常用提示词，填好变量就能插入。也可以把常用模板绑到 `:note` 这样的短码上。插入后由你检查、发送。

**Windows 10/11 x64 · v3.0.2 · 本地保存 · 离线可用**

[下载安装版](https://github.com/5uu-maker/PromptDesk/releases/download/v3.0.2/PromptDesk-3.0.2-Windows-x64-Setup.exe) · [下载便携版](https://github.com/5uu-maker/PromptDesk/releases/download/v3.0.2/PromptDesk-3.0.2-Windows-x64-Portable.zip) · [更新记录与校验值](https://github.com/5uu-maker/PromptDesk/releases/tag/v3.0.2)

第一次使用建议先在记事本里试。快捷输入默认关闭，开启后会在本机匹配跨应用按键并临时使用剪贴板。请避开密码框、终端和敏感文档。只使用本地整理、搜索和复制功能无需开启快捷输入或登录账号。

[试用清单](docs/Trial.md) · [English quick start](docs/English.md) · [快捷输入](docs/Input.md) · [批量整理](docs/Manage.md) · [AI 助手](docs/AI.md) · [模板市场](docs/Market.md) · [设备同步](docs/Sync.md)

## 安装与升级

- 安装版运行 `PromptDesk-3.0.2-Windows-x64-Setup.exe`。当前安装包未签名，请核对下载来源并用 PowerShell 的 `Get-FileHash` 校验 SHA-256。桌面快捷方式名为「我的提示词库」。
- 便携版请完整解压到可写目录，保留 `portable.flag`，运行其中的 `PromptDesk.exe`。数据位于旁边的 `UserData`，初始为示例库。移动前先从托盘退出，分享时只分发原始压缩包。请勿同时启用两份快捷输入。
- 从 2.5 升级前先保存完整备份并退出旧程序。3.0 可以读取 2.4 和 2.5 的库，首次写入使用新格式。回退前请恢复升级前备份。安装版默认读取 `%LOCALAPPDATA%\PromptDesk\data\library.json`。

## 两分钟试用

1. 双击「我的提示词库」。新建提示词，短码填 `:note`，正文输入下方示例，按 Ctrl+S 保存。
2. 开启左下角「快捷输入」，在普通记事本空白处切换美式英文键位，输入 `:note`。填写参数并插入，检查结果后自行发送。
3. 再输入 `::`，等菜单出现，搜索标题或关键词。↑↓ 选择，Enter 插入，Esc 取消。菜单未能聚焦时可用 Ctrl+Alt+Space。
4. 选中一段允许收藏的文字，按 Ctrl+Alt+S 收集，检查正文后保存。若默认组合键被占用，程序会尝试加上 Shift。查看实际组合键请打开「设置与外观 → 快捷输入说明」。

```text
围绕【主题】，为【读者】写一篇【字数=600】字的笔记。
语气选择【风格|轻松|专业|简洁】。用一个真实场景开头，结尾回到【主题】。
```

同名参数只需填一次。等号设置默认值，竖线列出选项。短码支持共享前缀，停顿会显示候选。快捷输入不会自动发送。网页密码框、远程桌面、嵌入式终端和特殊编辑器可能无法识别，请先暂停快捷输入。快捷输入会临时读取并尝试恢复剪贴板，系统历史仍可能保留文本。

## 功能入口

| 操作 | 入口 |
|---|---|
| 全局唤起与退出 | 看底栏实际注册键，依次尝试 Ctrl+Alt+P、J、K。关闭窗口通常收起到托盘，右键可完全退出 |
| 新建、查找、编辑、保存 | Ctrl+N、Ctrl+F、Ctrl+E、Ctrl+S |
| 从剪贴板收集、复制 | 窗口内 Ctrl+Shift+V 收集，双击条目或 Ctrl+Enter 复制 |
| 文件夹、批量标签、移动、删除、拖动排序、相似检测、组合 | 「整理提示词」，使用 / 分层，Ctrl 或 Shift 多选 |
| 参考图、历史对比、统计 | 编辑器添加 4 张以内的压缩预览图。详情中查看使用次数，历史中选旧版对比正文。保留最近 30 个旧版本的标题、分类、标签和正文。附件改动请用完整备份恢复 |
| AI 优化、命名、分类、标签、反推、模型适配 | 编辑器「AI 助手」。顶部「AI 搜索」按自然语言查找。支持 Codex CLI、OpenAI、Gemini、DeepSeek、Ollama，发送前先核对数据和费用 |
| 分享、模板市场、版本检查 | 「导入与导出 → 模板市场、分享与更新」。附 9 条精选模板。配置可信公开仓库后可选择启动时检查更新。下载与安装分别确认 |
| 多设备同步 | 「导入与导出 → 多设备同步」，支持本地文件夹、OneDrive 本地目录、HTTPS WebDAV。手动预览并整库替换，不会自动合并 |
| 开机启动、外观与语言 | 「设置与外观」。登录启动仅安装版可选。可调字体、字号、强调色、不透明度和明暗模式，语言重启生效。英文版部分动态提示仍为中文 |
| 隐私保护 | 「外观与隐私」填写要排除的进程名。「启用加密」使用 AES-256-GCM 及 PBKDF2-HMAC-SHA256（60 万次），密码不落盘，遗失无法找回 |

加密保护当前库和后续完整备份。旧备份、分享文件、普通导出、同步前的历史副本和第三方剪贴板不会随之加密。关闭窗口到托盘仍是解锁状态，离开电脑前请退出或锁定 Windows。自动备份不主动清理，含图片的库会占用更多空间。

## 批量导入与导出

下载 [Excel](examples/PromptDesk.xlsx)、[Markdown](examples/PromptDesk.md) 或 [JSON](examples/PromptDesk.json) 示例。三份都含读书笔记、会议纪要和邮件改写，任选一份即可。

左下角「导入与导出」支持一次选中多个文件。导入前预览新增、重复跳过和异常明细。四个字段完全一致的记录只保留一次，同标题不同正文可以共存。确认后仅追加有效记录，并回读核对。

| 类型 | 输入规则 |
| --- | --- |
| Excel · .xlsx | 第一张表第一行为字段名。标题和正文必填，分类和标签可选。列顺序不限。含公式的映射行会标为异常，请先粘贴为值。超长正文宜使用 JSON |
| Markdown · .md | 本软件导出的文档按条目回读。普通文档按每个文件一条导入，文件名作标题，保留标题层级和正文 |
| JSON · .json | UTF-8 数组或单个对象。字段为 title、body、cat、tags，支持中文列名，标签支持文本或字符串数组 |

「导出当前列表」遵循搜索和分类筛选，回收站内容需先恢复。「导出全部提示词」只导出有效条目的标题、分类、标签和正文，不包含收藏、历史、回收站或内部编号。单个导入文件上限 32 MB。

**换电脑请选「保存完整备份」**。在新设备上用「备份与还原」选择这份 JSON。整库恢复会替换当前内容，恢复前会自动备份。完整备份包含已删除内容和历史记录，不适合发给别人。

## 本地开发

在 Windows PowerShell 中执行以下命令。推荐 Python 3.12 x64。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\pythonw.exe desk.pyw
```

构建 Windows 安装包需要 Inno Setup 6，确保 ISCC.exe 在 PATH 中。构建脚本仅处理源码和资源，不打包用户资料。请在专用项目目录运行，dist 中同名的旧构建结果会更新。

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller==6.17.0
$env:Path = (Resolve-Path .venv\Scripts).Path + ';' + $env:Path
.\build.ps1
```

安装版与便携包均生成在 dist。

## 反馈与贡献

欢迎通过 [Issues](https://github.com/5uu-maker/PromptDesk/issues) 反馈问题。请写明 Windows 版本、目标软件、输入法、复现步骤和实际结果。使用虚构提示词复现，别上传个人库、备份、密钥或带有隐私信息的截图。提交改动前请阅读 [贡献指南](CONTRIBUTING.md)。

PromptDesk 源码采用 [MIT 许可证](LICENSE)。第三方依赖按各自许可分发，详见 [NOTICE](licenses/NOTICE.txt)。


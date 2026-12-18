"""English interface labels. Keep prompt data, variable names and model IDs intact."""

english = False


def set_language(code):
    global english
    english = code == "en"


def tr(text):
    return EN.get(text, text) if english else text


EN = dict(
    pair.split("=", 1)
    for pair in """PromptDesk 3.0.2  ·  我的提示词库=PromptDesk 3.0.2  ·  Prompt Library
我的提示词库=Prompt library
全部提示词=All prompts
我的收藏=Favorites
最近复制=Recently used
回收站=Trash
分类=Folder
新建分类=New folder
＋ 新建分类=＋ New folder
分类名称=Folder path
此分类已存在。=Folder already exists.
未分类=Unfiled
提示词详情=Details
删除=Delete
历史 =History 
复制原文=Copy raw
填写并复制=Fill & copy
复制提示词=Copy
清空搜索=Clear search
没有匹配的结果=No matches
这个分类里还没有提示词=This folder is empty
点击星标，把常用提示词放在这里。=Star prompts to find them here.
通过本窗口复制的提示词会显示在这里。=Recently used prompts appear here.
移入回收站的提示词可以在这里恢复。=Restore deleted prompts here.
编辑=Edit
恢复=Restore
收藏=Star
取消收藏=Unstar
已更新收藏=Favorites updated
置顶=Pin
取消置顶=Unpin
剪贴板收集=From clipboard
新建提示词=New prompt
编辑提示词=Edit prompt
从剪贴板收集=Collect from clipboard
恢复提示词=Restore prompt
标题=Title
快捷输入 · 可选=Shortcut · optional
例如 :xhs，留空取消绑定=e.g. :xhs, blank to remove
分类，可输入新名称=Folder or new path
标签，用空格分隔=Tags separated by spaces
提示词正文=Prompt
插入变量=Variable
自定义变量…=Custom variable…
输入名称，例如 产品、字数=Name, such as Product or Length
试填=Try
AI 助手=AI assistant
贴入或输入提示词，使用【素材】标注要补充的内容…=Paste your prompt here. Add 【Input】 for a variable…
取消=Cancel
保存=Save
保存  Ctrl+S=Save  Ctrl+S
保存前自动备份=Auto-backup on save
放弃修改=Discard changes
关闭后将丢失未保存的内容。继续吗？=Discard unsaved changes?
编辑器=Editor
已保存到本地提示词库=Saved locally
已重新读取提示词库=Reloaded from disk
请先复制一段文字。=Copy text first.
搜索标题、正文、短码或标签     Ctrl+F=Search prompts, codes or tags     Ctrl+F
AI 搜索=AI search
AI 搜索结果=AI results
在全部有效提示词中查找，例如：帮我找一条写小红书标题的指令=Search all prompts using natural language
AI 搜索完成 · 按 Esc 返回列表=AI search complete · Esc to return
排序和刷新=Sort and refresh
手动顺序=Manual order
按标题排序=By title
按分类排序=By folder
按使用次数=By usage
刷新   F5=Refresh   F5
快捷输入 · 已暂停=Shortcuts · off
快捷输入 · =Shortcuts · 
已开启=on
已暂停=off
快捷输入=Shortcuts
快捷输入说明=Shortcut help
整理提示词=Organize
设置与外观=Settings
登录 Windows 后启动=Launch at sign-in
深色模式=Dark mode
浅色模式=Light mode
外观与隐私=Appearance & privacy
本地加密=Local encryption
启用加密=Enable encryption
关闭加密=Disable encryption
当前提示词库将改为明文。已有加密备份仍需原密码。确认继续？=Save this library unencrypted? Old encrypted backups still need the old password.
加密当前库和今后的完整备份。旧备份、常规导出及图片原件不会自动加密。密码无法找回，启动时需解锁。继续？=Encrypt the library and future backups? Old backups, exports and original images remain unprotected. The password is required at startup and cannot be recovered.
两次密码不一致。=Passwords do not match.
输入密码=Enter password
解锁 PromptDesk=Unlock PromptDesk
验证原密码=Verify password
设置密码（至少 10 个字符）=Set password (minimum 10 characters)
再次输入密码=Repeat password
备份密码=Backup password
已更新本地加密设置=Encryption updated
请输入进程名，例如 notepad.exe=Enter an application name such as notepad.exe
界面语言（重启生效）=Language (restart required)
界面字体=Interface font
基础字号（像素）=Base font size in pixels
强调色=Accent color
松绿=Pine
海蓝=Ocean
紫罗兰=Violet
陶红=Clay
主窗口不透明度=Window opacity
禁用快捷输入的进程（逗号分隔）=Exclude apps from shortcuts (comma separated)
备份与还原=Restore backup
导入与导出=Import & export
批量导入…=Import files…
导出当前列表…=Export current list…
导出全部提示词…=Export all…
保存完整备份…=Save full backup…
打开本地数据目录=Open data folder
批量导入提示词=Import prompts
导入预览=Import preview
确认导入=Import
只追加有效条目，同名但内容不同的条目会保留两份。=Append valid items only. Different prompts may share a title.
另存为=Save as
覆盖文件=Overwrite file
目标文件已经存在，确认覆盖？=Replace existing file?
选择要恢复的历史版本=Choose a full backup
恢复历史版本=Restore backup
版本历史=Versions
保留最近 30 个修改前的版本。选择旧版后可先编辑，保存后才会更新。=Up to 30 past versions. Restoring opens a draft for review.
当前版本=Current
对比当前正文=Compare to current
关闭=Close
复制此版本=Copy version
恢复到编辑器=Restore draft
正文没有行内容差异。=No line changes.
效果参考图=Reference images
最多 4 张，保存为白底 JPEG 预览，长边不超过 1440 像素。完整备份包含图片，常规导出不含图片。=Up to 4 JPEG previews, max 1440 px. Only full backups include images.
上一张=Prev
下一张=Next
移除=Remove
添加图片=Add image
应用到草稿=Apply
暂无图片=No images
添加生成效果或构图参考=Add example output or reference images
选择参考图=Select image
参考图=Images
填写参数=Fill variables
同名变量只需填写一次。填写内容只用于本次复制，不会修改原模板。=Each variable is filled once. Your template will remain unchanged.
实时预览=Preview
复制填好的正文=Copy result
已填写完整=Ready
搜索当前文件夹及子目录=Search this folder and subfolders
使用最多=Most used
置顶优先=Pinned first
查找相似=Find similar
文件夹=Folders
新建根目录=New folder
新建子目录=New subfolder
重命名或移动…=Rename or move…
删除空目录=Delete empty folder
移动=Move
标签=Tags
移入回收站=Move to trash
将选中提示词移入回收站？可在回收站恢复。=Move this prompt to trash? You can restore it later.
组合为新稿=Combine
提示词=Prompt
使用次数=Uses
Ctrl / Shift 多选 · 拖到左侧移动 · 在全部提示词的手动顺序下拖动排序 · 操作自动保存=Ctrl / Shift to select · Drop into a folder or reorder in All prompts · Auto-save
完成=Done
编辑文件夹=Edit folder
完整路径，例如 工作/策划。更改上级会一起移动子目录。=Full path, e.g. Work/Plans. Subfolders move with the parent.
移动提示词=Move prompts
选择文件夹或输入新路径=Select a folder or enter a path
追加标签=Add tags
移除指定标签=Remove tags
替换所有标签=Replace all tags
批量修改标签=Edit tags
操作=Action
多个标签用空格分隔=Separate tags with spaces
，留空将清除所有标签=, leave blank to clear all
上下拖动以调整组合顺序。正文将在新草稿中打开，原文不变。=Drag to reorder. Open a new draft without modifying the originals.
空行分隔=Blank line
换行分隔=New line
分隔线=Divider
打开新草稿=Open draft
对比相似正文=Compare prompts
在列表选中这两条=Select both
PromptDesk 快捷插入=PromptDesk Quick Insert
搜索提示词、分类、标签或短码=Search prompts, folders, tags or codes
没有匹配项，换个关键词试试。=No matches. Try another keyword.
    ↑↓ 选择    Enter 插入    Esc 取消=    ↑↓ Select    Enter Insert    Esc Cancel
打开提示词库    =Open library    
切换明暗主题=Toggle theme
退出 PromptDesk=Quit PromptDesk
暂停=Pause 
开启=Enable 
开启全局快捷输入？=Enable global shortcuts?
AI 提示词助手=AI assistant
模型 ID=Model ID
例如，找能把文章改成视频脚本的模板=Example: turn an article into a video script
附正文前 120 字=Include first 120 characters
附现有分类供参考=Include folder names
重新设置=Reset
确认发送并检索=Send & search
确认发送并生成=Send & generate
查看匹配项=Show results
带回编辑器=Apply to draft
结构化优化=Structure
精简去重=Simplify
补齐细节=Add detail
自动命名、分类和标签=Title, folder and tags
从成品反推模板=Infer template from output
适配 ChatGPT=Adapt for ChatGPT
适配 Codex=Adapt for Codex
适配 Gemini=Adapt for Gemini
适配 DeepSeek=Adapt for DeepSeek
正文=Body
正在等待模型响应…=Waiting for response…
勾选要带回草稿的内容，保存后才更新提示词库=Choose fields to apply. Save the draft to update the library.
模板市场、分享与更新=Templates, sharing & updates
模板市场与分享=Templates & sharing
查看精选=Featured
打开分享包=Open pack
分享我的提示词=Share prompts
社区公开仓库 · owner/repo=Public repository · owner/repo
JSON 相对路径=JSON path
联网读取社区包=Fetch pack
全选=Select all
清空选择=Clear selection
导入所选=Import selected
当前版本 =Version 
可信的应用发布仓库 · owner/repo=Trusted release source · owner/repo
联网检查更新=Check for updates
默认离线。社区仓库与更新仓库独立配置，仅访问公开内容。=Offline by default. Specify separate public repositories for packs and releases.
导出分享包=Export pack
我的提示词=My prompts
打开提示词分享包=Open pack
另存分享包=Save pack
所选内容均已存在。=All selected prompts already exist.
多设备同步=Device sync
手动同步完整提示词库=Manual full-library sync
当前库已加密，另一台设备需要相同密码。=Encrypted. Use the same password on both devices. 
当前库为明文，建议先启用加密。=Library is unencrypted. Consider encryption first. 
同步包含图片、历史及回收站。只选择你信任的私人目录。=Includes images, history and trash. Choose a trusted private folder.
本地同步目录=Local folder
选择目录=Browse
WebDAV 账号=WebDAV username
应用密码，仅本次使用=App password for this session
预览两端差异=Compare
上传本机库=Upload
下载到本机=Download
选择私有同步目录=Select private sync folder
选择同步目录=Select folder
确认整库同步=Confirm full sync
上传本机完整库，替换同步端=Replace remote library with local library
下载同步端完整库，替换本机=Replace local library with remote library
整库同步，不自动合并。替换前将在本机 backups 文件夹保留快照。=Replaces the entire library. A local snapshot is saved before replacement.
""".splitlines()
)

EN.update(
    {
        "填好并插入": "Insert",
        "启动时检查更新": "Check at startup",
        "发现新版 ": "Update available ",
        "共 {} 条": "{} items",
        "     Ctrl+N  新建     ·     Ctrl+E  编辑     ·     双击或 Ctrl+Enter  复制     ·     F5  刷新    ": "     Ctrl+N  New   ·   Ctrl+E  Edit   ·   Ctrl+Enter  Copy   ·   F5  Refresh   ",
        "·    唤起 ": "·   Open ",
        "开启后将在其他应用中本地匹配英文短码，如 :xhs。不会保存按键。\n选中收集与展开会临时读取、使用剪贴板并尝试恢复，不自动发送。请避开终端和密码框，并停用其他工具的同名短码。": "Match shortcuts across apps locally without saving keystrokes. The clipboard is used temporarily and restored when possible. Avoid passwords and terminals. Disable conflicting shortcuts.",
    }
)

EN.update(
    {
        "待发送 · ": "Review request · ",
        "已读取 ": "Loaded ",
        "临时密钥或 ": "Temporary key or ",
        "已登录的 Codex CLI，可能使用账号额度": "signed-in Codex CLI (may consume credits)",
        "本机 Ollama 服务，请使用本地模型": "local Ollama (use a local model)",
        " 官方接口，可能产生 API 费用": " API (charges may apply)",
        "发送到": "Send to ",
        "。请核对下方数据并移除敏感内容。取消无法撤回已发出的请求。": ". Remove private data before sending. Canceling cannot recall a request.",
        "请先输入提示词正文或要反推的成品。": "Enter a prompt or paste finished work to infer a template.",
        "输入 :: 等菜单出现，再输入关键词。输入 :xh 后停顿可查看匹配项。\n": "Type :: and wait for the menu. Pause after :xh for suggestions.\n",
        "开启快捷输入后可用。": "Enable shortcuts to see available keys.",
        "\n请使用英文键位，避开密码框和终端。会临时使用剪贴板，特殊格式可能无法恢复。": "\nUse a US keyboard. Avoid password fields and terminals. Clipboard restoration is best effort.",
        "图 ": "Images ",
        "快捷键被占用": "unavailable",
        "已复制「": "Copied “",
        "」 ·  在目标输入框按 Ctrl+V": "” · Paste with Ctrl+V",
        "已移入回收站，可在左侧恢复": "Moved to trash. You can restore this later.",
        "已恢复历史版本": "Backup restored",
        "已最小化到托盘。右键托盘图标可完全退出。": "Minimized to tray. Right-click the icon to exit.",
        "已完成": "Done",
        "（本机初筛）": " (local shortlist)",
        "确认导入": "Confirm import",
        "关闭后将丢失未保存的内容。继续吗？": "Discard unsaved changes?",
        "{} 字": "{} chars",
        "{} 字 · {} 次": "{} chars · {} uses",
        "快速菜单  {}\n收集选中文字  {}": "Quick menu  {}\nCapture selection  {}",
        "恢复 {} 条提示词及对应回收站？会先备份当前版本。": "Restore {} prompts and trash? A backup will be created first.",
        "还有 {} 项未填": "{} fields left",
        "已选 {} / {}": "Selected {} / {}",
        "新增 {}   ·   重复跳过 {}   ·   异常 {}": "New {}   ·   Duplicates {}   ·   Issues {}",
        "确认整库同步": "Confirm full-library sync",
        "\n不会合并，另一端独有的修改会被覆盖。": "\nChanges unique to the destination will be overwritten. No merge will occur.",
        "当前列表 {} 条   ·   累计使用 {} 次   ·   已选 {} 条": "{} prompts   ·   {} uses   ·   {} selected",
        "将已选 {} 条提示词移入回收站？": "Move {} prompts to trash?",
    }
)

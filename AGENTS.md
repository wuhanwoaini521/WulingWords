# AGENTS.md

> 本文件面向 AI 编码助手。若你第一次接触本项目，请先阅读本文件，再修改代码。
> 项目README（`README.md`）为人写，本文件为 AI 工作参考，二者互补。

## 项目概述

`self-word`（版本 `0.1.0`）是一个基于 **PySide6** 的 Windows 桌面背单词小工具。

- **核心功能**：启动后显示一个置顶、无边框、半透明背景的小窗口，随机展示 CET-4 单词、音标、释义和例句。
- **交互方式**：
  - 左键按住窗口空白处可拖动。
  - 按 **空格键** 切换下一个随机单词。
  - 按 **Esc** 退出程序。
  - 窗口每 **3 分钟** 自动切换一次单词（由 `QTimer` 控制）。
- **目标用户**：README 中戏称为“武陵人士专属背单词软件”。

项目非常简单，应用逻辑按模块组织在 `selfword/` 包中，`main.py` 仅为入口；数据全部来自本地 JSON，没有网络请求、没有持久化记忆、没有用户系统。

## 技术栈

- **语言**：Python >= 3.12（`.python-version` 锁定 3.12，但 `pyproject.toml` 允许 >=3.12）
- **包管理器**：[uv](https://docs.astral.sh/uv/)
- **GUI 框架**：PySide6 >= 6.11.1
- **打包工具**：PyInstaller >= 6.21.0（仅作为 dev 依赖）
- **运行平台**：当前主要在 Windows 上开发和打包

## 项目结构

```text
self-word/
├── main.py                 # 程序入口（创建 QApplication、展示主窗口）
├── selfword/               # 应用包
│   ├── __init__.py         # 包说明与版本号
│   ├── config.py           # 配置模型 AppConfig + ConfigManager（JSON 读写、校验、损坏回退）
│   ├── settings_dialog.py  # 设置对话框（脏状态检测、保存反馈）
│   ├── data_loader.py      # 词库 JSON 加载（load_random_word，带缓存）与字段解析（get_first_list_value）
│   ├── background.py       # 背景亮度分析（analyze_background）与字体颜色决策（decide_text_color）
│   └── window.py           # DragOverlay 拖动覆盖层 + FlocatingWordWindows 主窗口
├── tests/                  # stdlib unittest 测试（python -m unittest discover -s tests）
├── pyproject.toml          # uv/PEP 621 项目配置、依赖、dev 依赖
├── uv.lock                 # uv 生成的锁定文件，勿手动修改
├── .python-version         # 指定 Python 3.12
├── .gitignore              # 忽略 __pycache__、build、dist、.venv 等
├── MyApp.spec              # PyInstaller 规格文件（由 README 中的命令生成）
├── README.md               # 面向人类的使用说明
├── AGENTS.md               # 本文件
├── data/                   # 运行时实际使用的单词数据
│   └── CET4/
│       ├── CET4_1.json
│       ├── CET4_2.json
│       └── CET4_3.json
├── data2/                  # 另一份词库数据，当前 main.py 未引用
│   ├── JSON/               # 按字母分片的 JSON
│   ├── SQLServer/          # SQL Server 数据库文件 .mdf / .ldf
│   └── TXT/                # 按字母分片及总表的 txt
├── english-vocabulary/     # 第三方/引用词库仓库（子目录形式，非 git submodule）
│   ├── json/               # 7 个类别的顺序 JSON 词库
│   ├── json_original/      # 原库三种格式：json-full / json-simple / json-sentence
│   ├── *.txt               # 7 个类别的乱序 txt 词库
│   └── 乱序sql/            # 对应的 SQL 文件
├── build/MyApp/            # PyInstaller 构建中间产物
└── dist/MyApp/             # PyInstaller 输出目录（包含 MyApp.exe 及依赖）
```

## 运行时架构

- **单一入口**：`main.py` 中的 `if __name__ == "__main__":` 创建 `QApplication` 并展示 `FlocatingWordWindows`（定义于 `selfword/window.py`）。
- **数据加载**：
  - `load_random_word(data_dir=None)`（`selfword/data_loader.py`）从词库目录（默认内置 `data/CET4`，可配置）中随机选一个文件、再随机选一条记录；已解析文件按 (路径, mtime) 缓存，不重复解析。
  - JSON 预期格式见下节“数据格式”。
- **UI 组成**：`FlocatingWordWindows` 是一个 `QWidget`，内部包含若干 `QLabel`：
  - 单词（`word_label`）
  - 英音音标（`phonetic_label`）
  - 第一条释义（`meaning_label`）
  - 第一条例句（`sentences_label`）及翻译（`sentences_translation_label`）
- **定时器**：`init_timer()` 启动 3 分钟周期的 `QTimer`，超时调用 `show_next_word()`。
- **已知实现细节**：
  - `show_next_word()` 直接调用 `show_current_word()`，后者每次重新随机取词（不再有列表索引循环逻辑）。
  - 代码中创建了 `Know` / `UnKnow` / `Next` 三个按钮并连接了槽函数，但按钮布局最终没有被添加到主布局中（被注释掉了），因此界面上不可见。
  - 背景自适应由两个定时器驱动：自动切换单词（默认 3 分钟）；每 2 秒的 `auto_refresh()` 先根据背景调整字体颜色，再在背景杂乱时自动寻找更合适的位置。两个间隔均可在设置中调整。
- **配置系统**：`AppConfig`（`selfword/config.py`）是唯一配置定义处；JSON 存于 `%APPDATA%/WulingWords/config.json`。读取时做类型纠正与范围钳制，损坏时备份为 `.bak` 并回退默认值；保存为原子写入。设置对话框保存后发 `settings_saved` 信号，主窗口 `apply_settings()` 立即生效（重启定时器），无需重启程序。
- **右键菜单**：无边框窗口的主要操作入口（换词 / 换位置 / 设置… / 退出），快捷键 `Ctrl+,` 打开设置。
- **系统托盘**：`_init_tray()` 程序化绘制“W”图标（无二进制资源）；提供显示/隐藏、换词、设置、退出；系统无托盘时静默跳过。Qt.Tool 窗口无任务栏按钮，托盘是找回窗口的稳定入口。

## 数据格式

`data/CET4/*.json` 是**无换行压缩**的 JSON 数组，每个元素结构如下：

```json
{
  "word": "abruptly",
  "us": "ə'brʌptli",
  "uk": "ə'brʌptlɪ",
  "translations": [
    { "translation": "突然地", "type": "adv" }
  ],
  "phrases": [
    { "phrase": "absorb in", "translation": "集中精力做某事；全神贯注于" }
  ],
  "sentences": [
    { "sentence": "The path ends off abruptly.", "translation": "这条路突然到头了。" }
  ]
}
```

程序读取时会取：

- `word`：单词本身
- `uk`：英音音标（显示为 `/{uk}/`）
- `translations[0].translation`：第一条释义，缺省显示“暂无释义”
- `sentences[0].sentence` 与 `sentences[0].translation`：第一条例句及翻译

> `data2/` 与 `english-vocabulary/` 中的数据格式不同，当前主程序并未使用；如需扩展词库，建议先将其转换为上述 `data/CET4` 的格式，或修改 `main.py` 的解析逻辑。

## 构建与打包命令

所有命令均使用 `uv`：

```powershell
# 1. 安装/同步依赖（会根据 uv.lock 创建/更新 .venv）
uv sync

# 2. 本地运行
uv run python main.py

# 3. 使用 PyInstaller 打包（生成 dist/MyApp/ 目录，包含 MyApp.exe）
uv run pyinstaller main.py --windowed --name MyApp --add-data "data;data" --contents-directory "."
```

打包说明：

- `--windowed` 让 Windows 下不显示控制台窗口。
- `--add-data "data;data"` 将 `data/` 目录作为数据资源打包进产物，运行时基于 `sys._MEIPASS` 解析词库路径。
- `--contents-directory "."` 使 PyInstaller 不把依赖放进 `_internal` 子目录，而是直接放在 `dist/MyApp/` 下。
- 生成的 `MyApp.spec` 与上述命令等价，可直接用 `uv run pyinstaller MyApp.spec` 重新构建。
- 输出为**目录形式**（非单文件 exe），因为 spec 中设置了 `exclude_binaries=True` + `COLLECT`。

## 开发与测试

- **测试**：使用 stdlib unittest（无需额外依赖）：`uv run python -m unittest discover -s tests`。新增纯逻辑功能请在 `tests/` 补充用例。
- **代码风格**：未配置 `ruff`、`black`、`mypy` 等工具。当前代码风格不统一（如类名拼写 `FlocatingWordWindows`、中英文注释混用、部分注释掉的代码）。建议新增代码时遵循 PEP 8，并尽量保持与现有代码一致的缩进（4 空格）。
- **依赖管理**：
  - 直接运行依赖：`pyside6`
  - 仅开发依赖：`pyinstaller`
  - 修改依赖后应执行 `uv lock` 更新 `uv.lock`。

## 安全与注意事项

- **无网络通信**：程序只读取本地 JSON，不涉及网络请求、API 密钥或外部服务。
- **无持久化存储**：没有数据库、配置文件或用户数据保存，重启后单词记忆不保留。
- **数据文件较大**：`data2/SQLServer/` 包含二进制 `.mdf`/`.ldf` 文件，`english-vocabulary/` 包含大量 JSON/txt。提交前请确认是否需要将这些大文件纳入版本控制。
- **PyInstaller 产物**：`build/` 与 `dist/` 目录已被 `.gitignore` 忽略，避免把生成的二进制依赖提交到仓库。
- **输入校验**：`load_random_word()` 对空文件、非列表/字典结构做了基础校验并抛出异常；但不处理 JSON 内部字段缺失，若字段缺失可能导致 KeyError。扩展数据时应保证每条记录至少包含 `word`、`uk`、`translations`、`sentences` 键。
- **路径假设**：词库目录基于包所在目录解析（打包后为 `sys._MEIPASS`），不依赖工作目录；用户自定义词库目录存于配置中。

## 给 AI 助手的快速检查清单

- [ ] 修改 `selfword/` 包或 `main.py` 后先用 `uv run python main.py` 本地验证 UI。
- [ ] 若新增词库数据，优先保持 `data/CET4/*.json` 的现有格式。
- [ ] 若新增依赖，同步更新 `pyproject.toml` 并执行 `uv lock`。
- [ ] 不要提交 `build/`、`dist/`、`.venv/` 或临时数据。
- [ ] 如需打包，使用 README 中给出的 `uv run pyinstaller ...` 命令，或基于 `MyApp.spec`。

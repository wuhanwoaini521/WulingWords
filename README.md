# 武陵人士专属背单词软件

一个基于 **PySide6** 的 Windows 桌面背单词悬浮窗:置顶、无边框、半透明,随机展示 CET-4 单词、音标、释义和例句,并根据屏幕背景自动调整字体颜色与窗口位置。

- 词书:CET-4
- 顺序:随机生成
- 记忆:没有记忆
- 定时:3 分钟自动切换,空格键手动切换

## 功能特性

- **悬浮透明窗口**:置顶、无边框、半透明背景,放在白色背景下即只显示单词
- **背景自适应**:
  - 自动检测窗口背后屏幕的亮度,暗背景显示白字、亮背景显示黑字
  - 当窗口背后的背景过于杂乱时,自动平滑移动到屏幕上更干净的位置(按 `F` 可手动触发)
- **随机取词**:每次随机选择一个词库文件并随机抽取一条单词记录
- **拖动**:左键按住窗口任意位置(包括文字之间)即可拖动,带 8px 阈值防误触
- **系统托盘**:托盘图标可显示/隐藏窗口、快速换词、打开设置或退出;悬停可预览当前单词

### 示例

#### 示例1：
<img width="484" height="820" alt="image" src="https://github.com/user-attachments/assets/2b6e1f7b-2c5c-44ca-ad9f-ed616c5783d5" />

#### 示例2：
<img width="1499" height="746" alt="image" src="https://github.com/user-attachments/assets/a46051df-fc3c-4463-ac3b-d4db8b7c03c7" />

## 快捷键

| 按键 | 功能 |
| --- | --- |
| `Space` | 切换下一个随机单词 |
| `Esc` | 退出程序 |
| `F` | 手动触发“寻找更合适的位置” |
| `Ctrl+,` 或右键菜单 → 设置… | 打开设置 |
| 左键拖动 | 移动窗口 |
| 右键 | 菜单:换词 / 换位置 / 设置 / 退出 |
| 托盘图标单击 | 显示 / 隐藏单词窗口 |

## 设置

右键窗口选择“设置…”(或按 `Ctrl+,`)打开设置对话框,保存后立即生效,无需重启:

**基础设置**

| 配置项 | 说明 | 默认值 |
| --- | --- | --- |
| 自动换词间隔 | 定时切换单词的周期(1–120 分钟) | 3 分钟 |
| 自定义词库目录 | 留空使用内置 CET-4 词库;目录下需有格式一致的 `.json` 文件 | 空 |

**背景自适应**

| 配置项 | 说明 | 默认值 |
| --- | --- | --- |
| 背景检测间隔 | 字体颜色/位置检测的频率(1–60 秒) | 2 秒 |
| 自动移动窗口 | 背景杂乱时自动移到更干净的位置 | 开启 |
| 背景干净阈值 | 综合杂乱度低于该值视为干净;越大越容易触发移动(0–200) | 40 |

配置保存在 `%APPDATA%\WulingWords\config.json`,可直接备份或手动编辑;文件损坏时会自动备份为 `.bak` 并回退默认值。

## 快速开始

需要 [Python >= 3.12](https://www.python.org/) 和 [uv](https://docs.astral.sh/uv/)。

```powershell
# 1. 安装/同步依赖（根据 uv.lock 创建 .venv）
uv sync

# 2. 本地运行
uv run python main.py
```

## 项目结构

```text
self-word/
├── main.py                 # 程序入口
├── selfword/               # 应用包
│   ├── __init__.py
│   ├── config.py           # 配置模型与读写(ConfigManager)
│   ├── settings_dialog.py  # 设置对话框
│   ├── data_loader.py      # 词库 JSON 加载与字段解析
│   ├── background.py       # 屏幕背景分析、字体颜色决策
│   └── window.py           # 主窗口与拖动覆盖层
├── data/                   # 运行时使用的单词数据
│   └── CET4/
│       ├── CET4_1.json
│       ├── CET4_2.json
│       └── CET4_3.json
├── tests/                  # 单元测试(python -m unittest discover -s tests)
├── data2/                  # 备用词库（当前未引用，格式不同）
├── english-vocabulary/     # 第三方词库仓库（当前未引用）
├── pyproject.toml          # uv / PEP 621 项目配置
├── MyApp.spec              # PyInstaller 规格文件
└── README.md
```

## 数据格式

`data/CET4/*.json` 是**无换行压缩**的 JSON 数组,每个元素结构如下:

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

窗口展示:单词、英音音标 `/uk/`、第一条释义、第一条例句及翻译。扩展词库时请保持上述格式,并保证每条记录至少包含 `word`、`uk`、`translations`、`sentences` 键。

## 打包

使用 [PyInstaller](https://pyinstaller.org/)(dev 依赖,`uv sync` 已安装):

```powershell
uv run pyinstaller main.py --windowed --name MyApp --add-data "data;data" --contents-directory "."
```

说明:

- `--windowed`:Windows 下不显示控制台窗口。
- `--add-data "data;data"`:将 `data/` 目录作为数据资源打包进产物。
- `--contents-directory "."`:依赖直接放在 `dist/MyApp/` 下,不放进 `_internal` 子目录。
- 产物为**目录形式**(非单文件 exe),位于 `dist/MyApp/`,包含 `MyApp.exe`。
- 已生成的 `MyApp.spec` 与上述命令等价,可直接 `uv run pyinstaller MyApp.spec` 重新构建。

> 词库路径基于 exe 所在目录解析(`sys._MEIPASS`),不再依赖工作目录,可直接从任意位置启动。

## 注意事项

- 无网络请求、无持久化存储,重启后单词记忆不保留。
- `data2/` 与 `english-vocabulary/` 中的数据格式与 `data/CET4` 不同,当前未使用。

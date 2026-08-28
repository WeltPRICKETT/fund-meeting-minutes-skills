# Fund Meeting Minutes Skills

一个公开仓库，两套独立Skill：

- `private-fund-minutes`：私募基金管理人、策略、产品尽调纪要。
- `public-fund-minutes`：公募基金经理路演、调研和市场观点纪要。

它们把“逐字稿保真、先复制模板、专名核实、Q&A去重、PPT语义配图、独立内容审计、DOCX结构验证、逐页视觉复核”固化为可重复执行的工作流。

## 最重要的设计

仓库**不包含任何Word模板**。第一次使用某个Skill时，先导入你自己的DOCX模板；模板会复制到本机的持久数据目录，以后自动复用。

```text
用户模板.docx
  ↓ 首次导入（仅本机）
本机模板仓库 + SHA-256 + 小标题/OOXML结构契约
  ↓ 每次生成
不可覆盖的工作副本 → 写入纪要 → 内容/结构/视觉验证
```

默认本机目录：

- macOS：`~/Library/Application Support/fund-meeting-minutes-skills/`
- Windows：`%APPDATA%/fund-meeting-minutes-skills/`
- Linux：`${XDG_DATA_HOME:-~/.local/share}/fund-meeting-minutes-skills/`

可通过`FUND_MINUTES_TEMPLATE_HOME`覆盖。这个目录与Git仓库、Skill安装目录完全分离。

## 安装

两个Skill只使用这一个公开仓库：`https://github.com/WeltPRICKETT/fund-meeting-minutes-skills`。

```bash
git clone https://github.com/WeltPRICKETT/fund-meeting-minutes-skills.git
cd fund-meeting-minutes-skills
```

克隆后，把两个Skill一次安装到Codex/Claude兼容的Skills目录：

```bash
./scripts/install.sh
```

默认目标是`${CODEX_HOME:-~/.codex}/skills`。自定义目标：

```bash
./scripts/install.sh --target /absolute/path/to/skills
```

## 首次导入模板

私募：

```bash
python3 skills/private-fund-minutes/scripts/template_store.py import \
  --template "/absolute/path/to/private-template.docx" \
  --name "my-private-template" \
  --activate
```

公募：

```bash
python3 skills/public-fund-minutes/scripts/template_store.py import \
  --template "/absolute/path/to/public-template.docx" \
  --name "my-public-template" \
  --activate
```

模板如果使用标准Word标题样式，导入器会自动生成小标题契约。若模板用普通段落模拟小标题，按命令输出提示运行`configure --heading ...`。配置只做一次。

查看、切换和验证本机模板：

```bash
python3 skills/private-fund-minutes/scripts/template_store.py list
python3 skills/private-fund-minutes/scripts/template_store.py activate --name template-id
python3 skills/private-fund-minutes/scripts/template_store.py resolve
```

## 使用

安装后直接向Codex/Claude描述任务并提供本地材料，例如：

```text
把这个私募基金经理逐字稿整理成尽调纪要。沿用我已导入的模板，核实人名和产品名，PPT按语义插图，Q&A不要回填前文，最后逐页检查。
```

```text
把这次公募基金路演整理成会议纪要。保留全部实质观点，不要总结，用本机已注册模板，核实基金经理、基金和股票名称。
```

Skill会先检查模板注册状态；没有模板时不会生成空白Word，而是要求完成一次导入。

## 私募与公募的差异

| 项目 | 私募 | 公募 |
| --- | --- | --- |
| 任务中心 | 公司、团队、策略、产品与风控尽调 | 投资框架、市场观点、行业/公司与问答 |
| 模板结构 | 完全服从用户导入模板 | 完全服从用户导入模板 |
| PPT/PDF | 常用于专名核对和关键机制/业绩配图 | 有真实材料且用户需要时按语义配图 |
| 事实核对附件 | 有必要时输出 | 默认只保留内部核名记录，用户要求时输出附件 |
| 共同规则 | 逐字稿保真、Q&A不回填、正文无流程标签、模板副本编辑、独立审计、逐页渲染 | 同左 |

## “任意模板”的边界

当前支持任意合法的Word `.docx`模板。模板可包含自定义字体、主题、文本框、页眉页脚、水印、编号和分节。

导入器自动记录：

- 模板SHA-256与大小；
- 固定小标题及顺序；
- styles、numbering、theme、settings、fontTable、header/footer部件哈希；
- 分节、图片、文本框和relationship结构计数。

每次生成都从注册模板复制，验证器会检查固定标题和受保护OOXML部件是否被破坏。

## 隐私与开源安全

以下文件被`.gitignore`和发布前扫描双重阻断：

- `docx/docm/ppt/pptx/pdf`；
- `mp3/mp4/mov/m4a/wav`；
- 图片、逐字稿、runtime、模板注册表、环境变量文件；
- 常见Token、私钥和凭据格式。

运行：

```bash
python3 scripts/check_repo_safety.py
```

测试只在系统临时目录动态生成虚构DOCX，不在仓库保存二进制模板。

## 验证

```bash
python3 -m unittest discover -s tests -v
python3 scripts/check_repo_safety.py
```

## 许可证

[MIT](LICENSE)

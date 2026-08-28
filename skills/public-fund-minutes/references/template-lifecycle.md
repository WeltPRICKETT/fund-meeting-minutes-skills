# 模板生命周期

## 本地持久化

模板不随Skill分发。默认存储目录：

- macOS：`~/Library/Application Support/fund-meeting-minutes-skills/public-fund-minutes/`
- Windows：`%APPDATA%/fund-meeting-minutes-skills/public-fund-minutes/`
- Linux：`${XDG_DATA_HOME:-~/.local/share}/fund-meeting-minutes-skills/public-fund-minutes/`

环境变量`FUND_MINUTES_TEMPLATE_HOME`可覆盖共同根目录。

## 首次导入

```bash
python3 <skill_dir>/scripts/template_store.py import \
  --template "/absolute/path/to/public-template.docx" \
  --name "my-public-template" \
  --activate
```

导入器校验DOCX、计算SHA-256、复制到本地数据目录、识别标题样式，并保存页眉页脚、主题、样式、编号、分节、文本框和关系结构摘要。

自动识别不到固定小标题时，模板状态是`needs_configuration`，纪要生成仍会被拒绝。请显式配置：

```bash
python3 <skill_dir>/scripts/template_store.py configure \
  --heading "投资框架" \
  --heading "市场观点" \
  --heading "Q&A"
```

上面只是示例，真实命令必须使用用户模板中的实际标题。模板确实没有固定小标题时，使用：

```bash
python3 <skill_dir>/scripts/template_store.py configure --allow-no-headings
```

## 长期使用和切换

```bash
python3 <skill_dir>/scripts/template_store.py list
python3 <skill_dir>/scripts/template_store.py activate --name "template-id"
python3 <skill_dir>/scripts/template_store.py resolve
```

`resolve`会检查当前激活模板存在、SHA未变化、结构契约已配置。

## 每次复制

```bash
python3 <skill_dir>/scripts/template_store.py copy \
  --output "/absolute/project/output.docx" \
  --receipt "/absolute/project/.runtime/template_copy.json"
```

脚本拒绝覆盖已有文件。回执记录注册模板和工作副本初始SHA，验证器据此确认模板继承。

## 开源与隐私

模板、注册表和结构契约都只在本机数据目录。不要上传到Git、Release、CI缓存、Issue附件或Skill包。公开排错时只分享脱敏错误和结构计数。

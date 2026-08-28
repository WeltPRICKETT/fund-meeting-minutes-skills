# 模板生命周期

## 为什么先注册

Word模板不仅是字体集合，还包含文本框、页眉页脚、水印、分节、编号、主题和页面设置。把模板当作“参考样式”从空白文档重建，最容易丢失这些结构。模板注册器因此采用“本机保存原件副本、每次再复制工作副本”的模式。

## 本地存储位置

默认位置按操作系统选择：

- macOS：`~/Library/Application Support/fund-meeting-minutes-skills/<skill-id>/`
- Windows：`%APPDATA%/fund-meeting-minutes-skills/<skill-id>/`
- Linux：`${XDG_DATA_HOME:-~/.local/share}/fund-meeting-minutes-skills/<skill-id>/`

可用环境变量`FUND_MINUTES_TEMPLATE_HOME`覆盖根目录。这个目录在Skill和Git仓库之外。

## 首次导入

```bash
python3 <skill_dir>/scripts/template_store.py import \
  --template "/absolute/path/to/template.docx" \
  --name "my-private-template" \
  --activate
```

导入器会：

1. 校验DOCX ZIP和必要OOXML部件。
2. 计算模板SHA-256。
3. 复制模板到本机持久目录。
4. 自动识别Word Heading/标题样式及大纲级别。
5. 记录受保护OOXML部件哈希、分节、图片、文本框和关系数量。
6. 激活模板，供后续长期使用。

如果自动识别不到固定小标题，注册状态为`needs_configuration`，生成仍然被阻止。此时用：

```bash
python3 <skill_dir>/scripts/template_store.py configure \
  --heading "管理人简介" \
  --heading "公司介绍" \
  --heading "策略介绍" \
  --heading "产品介绍" \
  --heading "Q&A"
```

上面只是命令格式示例；真实命令必须使用用户模板中已存在的实际标题，不得把示例标题写入模板。

模板确实没有固定小标题时，显式运行：

```bash
python3 <skill_dir>/scripts/template_store.py configure --allow-no-headings
```

## 多模板与激活

```bash
python3 <skill_dir>/scripts/template_store.py list
python3 <skill_dir>/scripts/template_store.py activate --name "template-id"
python3 <skill_dir>/scripts/template_store.py resolve
```

`resolve`会重新计算已注册模板哈希。文件缺失、被修改、未配置小标题或未激活时均返回非零退出码。

## 每次创建工作副本

```bash
python3 <skill_dir>/scripts/template_store.py copy \
  --output "/absolute/project/output.docx" \
  --receipt "/absolute/project/.runtime/template_copy.json"
```

复制器拒绝覆盖已有输出，并在回执中记录模板ID、模板SHA、工作副本初始SHA、小标题契约和受保护结构。后续验证必须使用同一回执。

## 隐私边界

注册表和模板都只在本机数据目录。不要把它们复制到仓库、Skill目录、Release附件、CI缓存或问题报告。公开排错信息只应包含程序版本、错误类型和脱敏后的结构计数。

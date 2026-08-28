# AGENTS.md

## 项目目标

本仓库只开源两套基金会议纪要Skill：

- `skills/private-fund-minutes`：私募基金尽调/访谈纪要。
- `skills/public-fund-minutes`：公募基金调研/路演纪要。

两套Skill必须彼此独立安装、独立触发，但共享同一套安全原则：先导入用户自己的DOCX模板，后续始终复制模板副本再编辑。

## 最高优先级约束

1. 仓库和Git历史不得包含任何真实模板、逐字稿、PPT/PDF、录音录像、客户名称清单、事实核对附件或其他非公开业务材料。
2. 模板只能写入用户机器的持久数据目录；仓库只保存模板管理程序、结构契约和虚构测试数据。
3. 未导入并激活模板时，纪要生成必须失败并给出明确导入命令，不能退回空白Word。
4. 导入模板后记录SHA-256、标题契约、OOXML结构信息和导入时间；每次生成先复制，再编辑副本，禁止修改注册模板。
5. 私募与公募Skill不得互相路由错误；测试必须覆盖正确触发和近似误触发。
6. 任何事实缺口不得通过PPT、上下文或公开网络臆造；PPT只用于专名纠错和已有论述的图片佐证。
7. 正文保留全部实质内容和原顺序，只删除可证明的纯应和/会议控制语；Q&A只保留文字且不得回填到前文。
8. 发布前必须运行单元测试、Skill结构检查、仓库敏感材料扫描和打包内容审计。

## 目录规则

```text
skills/<skill-name>/
  SKILL.md
  scripts/
  references/
  evals/evals.json
scripts/                 # 仓库级安装、打包和安全检查
tests/                   # 仅使用运行时生成的虚构DOCX
dist/                    # 发布包，不提交Git
```

## 修改与验证

- 使用Python标准库实现模板注册；测试环境可选用`python-docx`创建虚构DOCX。
- 修改模板注册逻辑后，至少验证：未导入拒绝、导入持久化、激活、复制不覆盖、原模板哈希不变、结构契约可读、损坏模板拒绝。
- 修改Skill说明后，检查YAML frontmatter、相对引用、行数与触发边界。
- 发布前运行`python3 scripts/check_repo_safety.py`；任何阻断项都必须先修复。
- 采用MIT许可证；版本从`0.1.0`开始。

## Git与发布

- 只使用一个公开GitHub仓库承载两个Skill。
- 首次发布创建带注释的`v0.1.0`标签和GitHub Release；两个`.skill`包作为Release附件，不把真实模板打包。
- 提交信息使用Conventional Commits；不写`Co-Authored-By`。

# 高校与科研院所求职竞争力调研

[academic-hiring-benchmark](skills/academic-hiring-benchmark/SKILL.md) 是一个中文 Codex 技能，适合比较高校、科研院所和高职院校的教师或科研岗位。

它会逐岗核对准入条件，从拟聘公示和院系名录追溯同档人选，按个人应聘时间重建论文记录，再对照求职者的经历给出投递建议。公开记录只能反映可核实的成果下限，无法推算个人录取概率。

## 安装和调用

将仓库中的 `skills/academic-hiring-benchmark` 整个目录复制到 `$CODEX_HOME/skills/`，默认路径为 `~/.codex/skills/`。若已有同名目录，请先比较本地修改。打开新对话后可这样调用。

> 用 $academic-hiring-benchmark 逐一调查甲大学和乙研究所过去 24 个月的园艺科研岗，结合我的简历评估竞争力和首聘风险，给出逐家报告和跨单位对照。

## 本地报告

从仓库根目录运行以下命令，用虚构数据生成离线示例。需要 Python 3.9 或以上版本，仅使用标准库。输出目录须为新目录。

```bash
python3 skills/academic-hiring-benchmark/scripts/build_report.py \
  skills/academic-hiring-benchmark/assets/example.json \
  ../hiring-report-demo
```

打开 `../hiring-report-demo/index.html`，可以切换作者署名口径和个人比较日期。见[输入字段与统计说明](skills/academic-hiring-benchmark/references/report.md)。

在线调研由 Codex 完成，脚本只处理已核实的本地数据。生成的 HTML 内嵌输入内容，请将真实简历、调查台账和含个人信息的报告保存在仓库之外。

"""交付说明（Markdown）：告诉对方这五个文件怎么用、怎么验。"""
from __future__ import annotations

from pathlib import Path


def render_readme(s: dict) -> str:
    c = s["case"]
    d = s["diagnosis"]
    names = s["deliverables"]
    top = d["top_action"]
    pay = f"{top['payback_months']} 个月" if top.get("payback_months") else "—"
    data_line = (
        f"数据：{s['data']['status']}，{s['data']['stats']['rows_valid']}/"
        f"{s['data']['stats']['rows_total']} 行通过"
        if s["data"]["stats"] else "数据：未提供（本包只给接入要求）")
    return f"""# 诊断 sprint 交付说明 · {c['client_code']}

> 一句话：{d['headline']}。缺口 {d['gap_pcs']:,.0f} 件/班，年损失贡献
> {d['annual_lost_contribution_cny']:,.0f} 元；首选动作 {top['label']}，回收 {pay}。
> {data_line}。

## 一、包里有什么

| 文件 | 用途 | 看多久 |
| --- | --- | --- |
| `{names['conclusion_pdf']}` | 一页结论：三数、结论、四条杠杆、敏感性、30 天动作 | 3 分钟 |
| `{names['data_pdf']}` | 数据质量报告：六道门、拒绝行、需你确认的三件事 | 2 分钟 |
| `{names['trail_json']}` | 计算轨迹：全部中间值，任何一项都能对上 | 查数时看 |
| `{names['recompute_py']}` | 独立复算脚本：不依赖我方仓库，你自己跑 | 1 分钟 |
| `{names['readme_md']}` | 本说明 | 2 分钟 |

## 二、怎么验（建议顺序）

1. 先看结论页，确认三个输入是不是你给的那三个数。
2. 打开数据质量报告，看拒绝行和告警是不是你能接受的口径。
3. 跑复算脚本，确认数字一致：

```bash
python {names['recompute_py']}
```

脚本会打印“复算 / 记录 / 是否一致”；出现 MISMATCH 就不要引用结论，先对口径。

## 三、换成你的真实数据怎么跑

```bash
# 1) 填三个数（客户代号用匿名编号，不写公司真名）
python -m diagnostic_sprint --template my-case.json
# 2) 放数据（CSV：ts,asset_id,signal,value[,unit]）
python -m diagnostic_sprint --case my-case.json --csv my-telemetry.csv --out out/my
```

## 四、交付方式与验收

- 方式：{s['scope']['mode']}；不派人到场。
- 验收：{s['scope']['acceptance']}。
- 不含：{'、'.join(s['scope']['out_of_scope'])}。

## 五、边界（请一起看）

{chr(10).join('- ' + b for b in s['boundary'])}

## 六、下一步

- 需要把结论变成可执行模型、FAT 用例与差异清单：build sprint（2–4 周）。
- 需要上线后有人管：O&M 远程支持三档（见工业交付升级 v54 第 7 页）。

> 本包是诊断 sprint 的成品模板；演示客户 {c['client_code']} 为虚拟代号，
> 不代表任何真实企业，也不构成对任何真实产线的结论。
"""


def write_readme(s: dict, out_dir: str | Path) -> str:
    p = Path(out_dir) / s["deliverables"]["readme_md"]
    p.write_text(render_readme(s), encoding="utf-8")
    return str(p)

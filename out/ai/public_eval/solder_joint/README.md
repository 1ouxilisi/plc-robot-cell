# Solder Joint Dataset 域外评估

- 数据源：https://github.com/furkanulger/solder-joint-dataset
- 论文：F. Ulger et al., IEEE TIM 2023, DOI 10.1109/TIM.2023.3277935
- 图片不在本目录；用 `git clone --depth 1` 拉取原始仓库后，按 `labels.csv` 的 `path` 对齐。
- 评估命令：

```bash
python -m ai.aoi_field_eval \
  --images /path/to/solder-joint-dataset \
  --labels out/ai/public_eval/solder_joint/labels.csv \
  --dataset-name "Solder Joint Dataset (SMT solder joints, public)" \
  --out out/ai/public_eval/solder_joint
```

- 仓库没有显式 LICENSE；这里只做研究性评估，商用前向作者确认授权。

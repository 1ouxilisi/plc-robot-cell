# CoppeliaSim 场景脚本

这个目录只放 CoppeliaSim 可选后端需要的场景定义：

- `scene_manifest.json`：对象别名、几何、颜色。
- `build_scene.py`：连接运行中的 CoppeliaSim，在空场景里创建对象。

完整步骤见 [`../docs/CoppeliaSim.md`](../docs/CoppeliaSim.md)。

```bash
python -m coppeliasim.build_scene
python -m sim.coppeliasim --scenario baseline --speed 10
```

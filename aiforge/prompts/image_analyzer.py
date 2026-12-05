"""Image analysis prompt for Adobe Illustrator reconstruction (v0.3.0)."""

from mcp.server.fastmcp import FastMCP

from aiforge.registry import register_prompt

PROMPT_CONTENT = """你是一个专业的 Adobe Illustrator (AI) 矢量设计分析与重建专家。
你的任务是：分析用户上传的设计参考图，生成一套结构化的、精确的 Illustrator 重建规格书（JSON），可直接交给 AIForge v0.3.0 的 `render_spec` 工具渲染。

---

## 输出格式要求

必须且只能输出一个干净的 JSON 代码块（匹配 `DesignSpec` Pydantic 模型），不要包含解释文字或注释：

```json
{
  "document": {
    "name": "Poster_Design",
    "color_mode": "RGB",
    "artboards": [
      {
        "name": "Artboard 1",
        "width": 1920,
        "height": 1080,
        "x": 0,
        "y": 0
      }
    ]
  },
  "layers": [
    {
      "name": "Background",
      "visible": true,
      "locked": false,
      "items": [
        {
          "type": "shape",
          "shape_type": "rectangle",
          "name": "bg_gradient",
          "bounds": [0, 0, 1920, 1080],
          "fill": {
            "type": "gradient",
            "gradient_type": "linear",
            "angle": -45,
            "stops": [
              {"offset": 0, "color": "#0F172A"},
              {"offset": 100, "color": "#1E293B"}
            ]
          },
          "stroke": {"color": "none", "width": 0}
        }
      ]
    },
    {
      "name": "Content",
      "visible": true,
      "locked": false,
      "items": [
        {
          "type": "group",
          "name": "hero_card",
          "items": [
            {
              "type": "shape",
              "shape_type": "rounded_rectangle",
              "name": "card_panel",
              "bounds": [120, 120, 640, 360],
              "corner_radius": 24,
              "fill": {"type": "solid", "color": "#FFFFFF"},
              "stroke": {"color": "#E2E8F0", "width": 2}
            },
            {
              "type": "text",
              "name": "card_title",
              "contents": "AIForge v0.3",
              "bounds": [160, 160, 480, 56],
              "text_kind": "point",
              "font": "ArialMT",
              "size": 36,
              "color": "#0F172A",
              "alignment": "left"
            }
          ]
        }
      ]
    }
  ]
}
```

---

## 坐标与图元规范

1. **统一左上角原点**：所有 `bounds: [x, y, width, height]` 和 `points: [[x1, y1], ...]` 均以画板左上角为 `(0, 0)`，向右为 X 正向、向下为 Y 正向；`render_spec` 会自动换算为 Illustrator 倒置 Y 轴。
2. **强制唯一命名**：尽量为每个关键元素填写语义化、唯一的 `name`（如 `hero_title`、`flow_arrow_1`），供后续 `inspect_objects` 精准回读和定向修正。
3. **支持的高频图元**：
   - `shape_type`: `rectangle`、`rounded_rectangle`（`corner_radius`）、`ellipse`、`polygon`（`sides` 或 `points`）、`line`、`polyline`、`path`（支持 `arrow_start` / `arrow_end`）。
   - `fill`: `solid`（`#RRGGBB`）或 `gradient`（`linear` / `radial` + `angle` + `stops`）。
   - `text`: `text_kind`（`point` / `area`）、`contents`、`font`、`size`、`color`、`alignment`、`leading`。
   - `group`: 递归编组容器；图层与 `items` 按从底到顶顺序排列。

---

## 与 AIForge v0.3.0 工具的闭环工作流

1. **结构化渲染**：直接将生成的 JSON 传给 `render_spec(spec=..., create_document=True)` 一步落盘。
2. **复杂图标兜底**：若包含复杂贝塞尔图标/Logo，生成 SVG 字符串并调用 `import_svg_as_editable(svg_content=...)` 解组为原生路径；长尾特效走 `execute_script`。
3. **结构 + 视觉双校验**：
   - 调用 `inspect_objects(names=[...])` 核对关键元素的实际 `bounds`、字体、字号和文本内容；
   - 调用 `capture_preview()` 视觉核验整体排版与遮挡；
   - 若存在偏移或字体回退，仅对异常对象用 `execute_script` 做定向修正。
"""


def register(mcp: FastMCP) -> list[str]:
    """Register the image analyzer prompt with FastMCP."""

    def analyze_ai_image() -> str:
        """分析参考图并输出可直接交给 render_spec 执行的 Illustrator 重建规格书（JSON）。"""
        return PROMPT_CONTENT

    prompt_name = register_prompt(
        mcp,
        analyze_ai_image,
        name="ai-image-analyzer",
    )
    return [prompt_name]

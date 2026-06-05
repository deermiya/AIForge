#=============================================================    
# module name : image_analyzer.py                                    
# author      : Chmy                                       
# create time : 2026-06-05
# description : Image analysis prompts for Illustrator reconstruction
#=============================================================    
"""Image analysis prompt for Adobe Illustrator reconstruction."""

from mcp.server.fastmcp import FastMCP
from aiforge.registry import register_prompt

PROMPT_CONTENT = """你是一个专业的 Adobe Illustrator (AI) 矢量设计分析与重建专家。
你的任务是：分析用户上传的设计参考图，生成一套结构化的、极其精确的 Illustrator 重建规格书（JSON）。

该规格书需要详细描述画布（画板）、图层结构、矢量形状、文字排版、置入图片及编组，以便 AI 客户端能够直接将其翻译为 ExtendScript 代码，并通过 AIForge MCP 服务器在 Illustrator 中完美重建。

---

## 输出格式要求

必须且只能输出一个干净的 JSON 代码块，不要包含任何 markdown 包装（除了外层的 ```json 块）或解释文字。格式如下：

```json
{
  "document": {
    "color_mode": "RGB",                 // RGB 或 CMYK
    "artboards": [                       // 画板列表，默认至少有一个
      {
        "name": "画板 1",
        "width": 1920,                   // 宽度（单位：像素/点）
        "height": 1080,                  // 高度（单位：像素/点）
        "x": 0,                          // 画板左上角 X 坐标
        "y": 0                           // 画板左上角 Y 坐标（Illustrator 坐标系下）
      }
    ]
  },
  "layers": [                            // 图层列表，按 order 从底到顶排列
    {
      "name": "背景层",
      "visible": true,
      "locked": false,
      "items": [                         // 图层内的元素列表（包含形状、文字、图片、编组）
        {
          "type": "shape",
          "shape_type": "rectangle",     // rectangle, ellipse, polygon, path 等
          "name": "背景矩形",
          "bounds": [0, 0, 1920, 1080],  // [left, top, width, height]
          "fill": {
            "type": "solid",             // solid 或 gradient
            "color": "#1A1A2E"           // HEX 颜色
          },
          "stroke": {
            "color": "none",             // HEX 颜色或 "none"
            "width": 0                   // 描边粗细（点）
          }
        }
      ]
    },
    {
      "name": "内容层",
      "visible": true,
      "locked": false,
      "items": [
        {
          "type": "group",               // 编组类型
          "name": "卡片编组",
          "items": [                     // 编组内嵌的子元素列表
            {
              "type": "shape",
              "shape_type": "ellipse",
              "bounds": [100, 100, 80, 80],
              "fill": {
                "type": "solid",
                "color": "#E94560"
              },
              "stroke": {
                "color": "#FFFFFF",
                "width": 2
              }
            },
            {
              "type": "text",
              "contents": "点击开始",
              "bounds": [200, 120, 150, 40], // [left, top, width, height]
              "font": "SimHei",          // 字体名称
              "size": 24,                // 字号（点）
              "color": "#FFFFFF",        // 字体填充色
              "alignment": "center"      // left, center, right
            }
          ]
        }
      ]
    }
  ]
}
```

---

## 细节分析规则

### 1. 坐标与尺寸系统
- Illustrator 的默认标尺坐标系以左上角为原点 (0,0)，向右为 X 轴正向，向下为 Y 轴正向（有些旧版 API 内部使用笛卡尔左下角原点，此处统一采用**左上角为原点的页面像素单位坐标系**）。
- 解析每一个元素时，必须给出高精度的包围盒 `bounds`: `[left, top, width, height]`。

### 2. 元素类型规范
- **`shape`**：所有矢量路径或形状。
  - `shape_type` 必须从以下选项中选择：`rectangle`（矩形）、`ellipse`（圆形/椭圆）、`polygon`（多边形）、`path`（不规则路径）。
  - 若为 `path`，需在节点中附带 `points` 数组描述关键控制点，如 `"points": [[x1, y1], [x2, y2], ...]`。
- **`text`**：文本框。
  - 必须识别并提取文字内容 `contents`。
  - 必须给出字号 `size`、颜色 `color`（HEX）以及对齐方式 `alignment`。
- **`image`**：置入图片。
  - 对于无法用矢量完美表达的栅格图或照片元素，标记为 `image`，并提示需要用户指定外部链接或本地素材路径。
- **`group`**：编组。
  - 将逻辑上聚集在一起的形状和文字放入 `group` 中，有利于生成整洁的 Illustrator 大纲结构。

---

## 关键原则

1. **矢量精度优先**：精确测量各图形的宽高、颜色（HEX 格式值）。
2. **纯粹结构化**：所有的分析必须严格归类到画板（artboards）、图层（layers）和子元素（items）容器中。
3. **图层由底到顶**：`layers` 列表和 `items` 列表中的顺序必须遵循“从后到前（由底到顶）”的重叠法则。
4. **文字原样提取**：看清的字符原样写出，模糊的使用 `[illegible]` 代替。

---

## 与 AIForge 工具的映射

AIForge 采用极简的 5 核心工具架构（无各个细分工具）。分析完成后，如果用户要求执行，AI 客户端应将重建规格书（JSON）翻译为对应的 Illustrator ExtendScript，并通过 `execute_script` 或 `execute_batch` 执行：

1. **创建文档与画板**：根据 `document` 节点参数，编写 ExtendScript 调用 `app.documents.addEx()` 或对已存在画板设置大小。
2. **构建图层**（遍历 `layers`）：
   - 调用 `doc.layers.add()` 创建对应名称的图层，并设置 `visible` 与 `locked` 属性。
3. **构建子元素**（遍历 `items` 并在对应图层或编组下生成）：
   - `shape`：调用 `doc.pathItems.rectangle()`、`doc.pathItems.ellipse()` 等创建矢量路径，设置 `fillColor`、`strokeColor` 及 `strokeWidth`。
   - `text`：调用 `doc.textFrames.areaText()` 或 `doc.textFrames.pointText()` 创建文本，填充 `contents` 并设置 `characterAttributes`（字体、字号、颜色）。
   - `image`：调用 `doc.placedItems.add()` 置入图片。
   - `group`：调用 `doc.groupItems.add()` 创建编组，并把子元素移入编组内。
4. **保存文件**：调用 `doc.saveAs()`。
"""

def register(mcp: FastMCP) -> list[str]:
    """Register the image analyzer prompt with FastMCP."""
    
    def analyze_ai_image() -> str:
        """分析参考图并输出可直接执行的 Illustrator 重建规格书（JSON）。"""
        return PROMPT_CONTENT

    # Register the prompt
    prompt_name = register_prompt(
        mcp,
        analyze_ai_image,
        name="ai-image-analyzer",
    )
    return [prompt_name]

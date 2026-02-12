# DSL README

这个目录提供 Skill DSL，用 Python 装饰器定义技能与工具。

## 导出 API

- `@skill`
- `@tool`
- `@prompt`
- `@resource`
- `@guard`

导入方式：

```python
from dsl import skill, tool, prompt, resource, guard
```

## 当前 `@tool` 语义

支持：

- 模块级函数
- `@staticmethod` 方法
- `@classmethod` 方法

不支持：

- 实例方法（首参 `self`）

实例方法会在定义期直接抛错：

```text
TypeError: @tool does not support instance methods ...
```

## 装饰器顺序

推荐顺序（确保可预测）：

- `@staticmethod` 在上，`@tool` 在下
- `@classmethod` 在上，`@tool` 在下

示例：

```python
class MySkill:
    @staticmethod
    @tool
    def sum2(a: int, b: int) -> int:
        return a + b

    @classmethod
    @tool
    def ping(cls) -> str:
        return "pong"
```

## `@skill` 扫描行为

- `@skill` 在类装饰阶段扫描成员并注册 `tool/prompt/resource`
- 扫描时使用 descriptor 识别 `staticmethod/classmethod`
- `allowed_tools` 可传：
- 字符串工具名
- 本地 `@tool` 函数
- remote tool duck typing 对象（含 `server_name` + `tool_name`）

## 运行示例

完整示例文件：

- `dsl/examples/skill_definition_example.py`

运行：

```bash
uv run python -m dsl.examples.skill_definition_example
```

## 测试

DSL 测试使用真实 `fastmcp` client（不是 dummy）。

```bash
uv run --with pytest python -m pytest dsl/tests -q
```

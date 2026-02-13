
from __future__ import annotations

import inspect
import logging
from functools import wraps
from typing import TYPE_CHECKING, Any, Callable, Optional, Union

from services.manager import SkillRegistry
from loaders.models import SkillDefinition

if TYPE_CHECKING:
    from collections.abc import Awaitable

logger = logging.getLogger(__name__)


def guard(condition: str):
    def decorator(func: Callable) -> Callable:
        is_async = inspect.iscoroutinefunction(func)

        @wraps(func)
        async def wrapper(*args, **kwargs):
            # TODO: 实现安全的条件求值
            # 可以使用 restricted Python 或 CEL (Common Expression Language)
            logger.debug(f"Guard condition: {condition}")
            if is_async:
                return await func(*args, **kwargs)
            return func(*args, **kwargs)
        
        wrapper._guard_condition = condition  # type: ignore
        return wrapper
    return decorator


def _get_or_create_mcp_for_func(fn: Callable):
    from fastmcp import FastMCP
    from services.manager import MCPRegistry
    import sys
    
    module_name = fn.__module__
    qualname = fn.__qualname__
    
    # 只清理 qualname 部分：将 <locals> 替换为 _locals_，并将层级分隔符 . 替换为 __
    # module_name 保持原样（如 skill.dsl）
    clean_qualname = qualname.replace(".<locals>.", "_locals_").replace(".", "__")
    
    # 判断是否为类方法（clean_qualname 包含 '__'）
    if "__" in clean_qualname:
        # 类方法: ClassName__method_name
        class_name = clean_qualname.rsplit("__", 1)[0]
        # mcp_name 格式: module.name.ClassName (module 用点号，class 名已清理)
        mcp_name = f"{module_name}.{class_name}"
    else:
        # 模块级函数: module.mcp
        mcp_name = f"{module_name}.mcp"
    
    mcp = MCPRegistry.get(mcp_name)
    if mcp is None:
        mcp = FastMCP(mcp_name)
        MCPRegistry.register(mcp_name, mcp)
        
        # 注入到模块
        module = sys.modules[module_name]
        if '.' in qualname:
            # 类方法：注入为 {ClassName}_mcp
            class_name = qualname.rsplit('.', 1)[0]
            setattr(module, f"{class_name}_mcp", mcp)
        else:
            # 模块函数：注入为 mcp
            setattr(module, 'mcp', mcp)
        
        logger.info(f"Auto-created MCP: {mcp_name}")
    
    return mcp, mcp_name


def _get_or_create_mcp_for_class(cls: type, name_override: str | None = None):
    from fastmcp import FastMCP
    from services.manager import MCPRegistry
    
    module_name = cls.__module__
    class_name = cls.__name__
    # 注册表键值保持为 module.Class 格式，保证唯一性
    mcp_key = f"{module_name}.{class_name}"
    
    mcp = MCPRegistry.get(mcp_key)
    if mcp is None:
        # 如果提供了覆盖名称，用作 FastMCP 的显示名称，否则使用唯一键
        server_name = name_override or mcp_key
        mcp = FastMCP(server_name)
        MCPRegistry.register(mcp_key, mcp)
    
    return mcp, mcp_key


def _is_class_method(fn: Callable) -> bool:
    qualname = getattr(fn, "__qualname__", "")
    if "." not in qualname:
        return False
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return False
    params = list(sig.parameters.keys())
    return bool(params) and params[0] in {"self", "cls"}


def _is_class_scoped_definition(fn: Callable) -> bool:
    """
    Defer only module-level class-scoped definitions like `MyClass.method`.
    Local functions (`<locals>`) are not treated as class-scoped here.
    """
    qualname = getattr(fn, "__qualname__", "")
    return "." in qualname and "<locals>" not in qualname


def _validate_tool_target(fn: Callable) -> None:
    if not callable(fn):
        return
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return
    params = list(sig.parameters.keys())
    if not params:
        return
    first_param = params[0]
    qualname = getattr(fn, "__qualname__", "")
    if first_param == "self" and "." in qualname:
        raise TypeError(
            f"@tool does not support instance methods: '{qualname}'. "
            "Use @staticmethod/@classmethod or a module-level function."
        )


def _unwrap_descriptor_callable(fn: Any) -> Any:
    if isinstance(fn, (staticmethod, classmethod)):
        return fn.__func__
    return fn


def _resolve_class_attr(
    cls: type,
    instance: Any | None,
    attr_name: str,
) -> tuple[Callable | None, Callable | None]:
    """
    Resolve class attribute for decorator scanning.
    Returns (original_callable, callable_for_registration).
    - original_callable: function carrying decorator markers (_is_tool/_is_prompt/_is_resource)
    - callable_for_registration: callable to hand over to FastMCP (properly bound if needed)
    """
    raw_attr = inspect.getattr_static(cls, attr_name, None)
    if raw_attr is None:
        return None, None

    if isinstance(raw_attr, staticmethod):
        original = raw_attr.__func__
        return original, getattr(cls, attr_name)

    if isinstance(raw_attr, classmethod):
        original = raw_attr.__func__
        return original, getattr(cls, attr_name)

    if callable(raw_attr):
        # instance-bound methods require an instance to produce bound callables.
        if instance is not None:
            return raw_attr, getattr(instance, attr_name)
        return raw_attr, getattr(cls, attr_name)

    return None, None


def _wrap_if_method(fn: Callable) -> Callable:
    # 这个函数现在只用于全局注册（如果需要）或者作为辅助
    # 对于推迟注册的类方法，我们通常直接注册 bound method，FastMCP 会自动处理
    # 但为了保险，还是保留签名修正逻辑
    if _is_class_method(fn):
        sig = inspect.signature(fn)
        if "self" in sig.parameters:
            @wraps(fn)
            def wrapper(*args, **kwargs):
                return fn(*args, **kwargs)
            

            new_params = [p for name, p in sig.parameters.items() if name != "self"]
            wrapper.__signature__ = sig.replace(parameters=new_params)  # type: ignore
            return wrapper
    return fn


def tool(func: Callable | None = None) -> Callable:
    def decorator(fn: Callable) -> Callable:
        target = _unwrap_descriptor_callable(fn)
        _validate_tool_target(target)
        # 标记为工具
        target._is_tool = True  # type: ignore
        
        # Class-scoped definitions are deferred and registered in @skill scan.
        if _is_class_method(target) or _is_class_scoped_definition(target):
            return fn
            
        # 如果是全局函数，立即注册
        mcp, mcp_name = _get_or_create_mcp_for_func(target)
        mcp.tool()(target)
        logger.info(f"Registered tool '{target.__name__}' to {mcp_name}")
        return fn
    
    if func is None:
        return decorator
    return decorator(func)


def prompt(func: Callable | None = None, *, name: str | None = None) -> Callable:
    def decorator(fn: Callable) -> Callable:
        target = _unwrap_descriptor_callable(fn)
        target._is_prompt = True  # type: ignore
        target._prompt_name = name # type: ignore
        
        if _is_class_method(target) or _is_class_scoped_definition(target):
            return fn
            
        mcp, mcp_name = _get_or_create_mcp_for_func(target)
        mcp.prompt(name=name)(target)
        logger.info(f"Registered prompt '{name or target.__name__}' to {mcp_name}")
        return fn
    
    if func is None:
        return decorator
    return decorator(func)


def resource(uri: str | None = None, *, name: str | None = None) -> Callable:
    def decorator(fn: Callable) -> Callable:
        target = _unwrap_descriptor_callable(fn)
        target._is_resource = True  # type: ignore
        target._resource_uri = uri # type: ignore
        target._resource_name = name # type: ignore
        
        if _is_class_method(target) or _is_class_scoped_definition(target):
            return fn
            
        mcp, mcp_name = _get_or_create_mcp_for_func(target)
        # 包装以避开 FastMCP 的签名检查（尤其是 resource 对参数很敏感）
        wrapped_fn = _wrap_if_method(target)
        mcp.resource(uri=uri, name=name)(wrapped_fn)
        logger.info(f"Registered resource '{name or target.__name__}' to {mcp_name}")
        return fn
    
    return decorator


def _validate_allowed_tools(tools: list[Any]) -> list[Any]:
    validated_tools = []
    for tool_item in tools:
        # 0. 允许纯字符串工具名（与 SkillDefinition / Markdown 保持一致）
        if isinstance(tool_item, str):
            if not tool_item.strip():
                raise ValueError("allowed_tools contains an empty tool name")
            validated_tools.append(tool_item)
            continue

        # 1. 检查是否是本地 @tool 函数
        if callable(tool_item) and getattr(tool_item, '_is_tool', False):
            validated_tools.append(tool_item)
            continue
            
        # 2. 检查是否是 RemoteTool (duck typing)
        s_name = getattr(tool_item, "server_name", None)
        t_name = getattr(tool_item, "tool_name", None)
        
        if s_name and t_name:
            if s_name == "__unconfigured_server__":
                 raise ValueError(
                     f"Invalid MCP tool reference: '{tool_item}'. "
                     f"The server is not configured in mcp-manager. "
                     f"Please ensure the server exists in your JSON config."
                 )
            validated_tools.append(tool_item)
            continue
        
        # 3. 其他情况一律报错
        raise TypeError(
            f"Invalid item in allowed_tools: {tool_item} (type: {type(tool_item)}). "
            f"Only functions decorated with @tool or valid RemoteTool references are allowed."
        )
    return validated_tools


def skill(
    name: str | None = None,
    instruction: str = "",
    *,
    when_to_use: str = "",
    allowed_tools: Optional[list[Union[str, Callable[..., Any]]]] = None,
    params_override: Optional[dict[str, Any]] = None,
    ttl: int = -1,
    version: str = "1.0"
):
    from services.manager import MCPRegistry
    
    def decorator(cls: type) -> type:
        final_skill_name = name or cls.__name__
        
        # 1. 准备 MCP server (传入名称)
        mcp, mcp_name = _get_or_create_mcp_for_class(cls, name_override=final_skill_name)
        
        # 2. 仅在需要绑定 instance 方法时实例化。
        #    纯 @staticmethod/@classmethod 场景不应强制要求可无参实例化。
        needs_instance_binding = False
        for attr_name in dir(cls):
            if attr_name.startswith('__'):
                continue
            raw_attr = inspect.getattr_static(cls, attr_name, None)
            if raw_attr is None:
                continue
            if isinstance(raw_attr, (staticmethod, classmethod)):
                continue
            if callable(raw_attr) and (
                getattr(raw_attr, '_is_tool', False)
                or getattr(raw_attr, '_is_prompt', False)
                or getattr(raw_attr, '_is_resource', False)
            ):
                needs_instance_binding = True
                break

        instance: Any | None = None
        if needs_instance_binding:
            try:
                instance = cls()
            except TypeError as e:
                raise TypeError(
                    f"@skill class '{cls.__name__}' requires a no-arg constructor when using "
                    "instance-bound decorated methods (@tool/@prompt/@resource). "
                    "Use @staticmethod/@classmethod, or make __init__ callable without required args."
                ) from e
        
        # 3. 扫描并注册工具/提示词/资源 (绑定到 instance)
        # 收集所有的 tool方法，用于 SkillDefinition
        tool_refs = []

        for attr_name in dir(cls):
            if attr_name.startswith('__'):
                continue
            

            original_attr, register_callable = _resolve_class_attr(cls, instance, attr_name)
            if original_attr is None or register_callable is None:
                continue

            # 注册 @tool
            if getattr(original_attr, '_is_tool', False):
                mcp.tool()(register_callable)
                tool_refs.append(original_attr) # 保存原始函数用于 SkillDefinition 检查
                logger.info(f"Registered bound tool '{attr_name}' to {mcp_name}")
            
            # 注册 @prompt
            elif getattr(original_attr, '_is_prompt', False):
                p_name = getattr(original_attr, '_prompt_name', None)
                mcp.prompt(name=p_name)(register_callable)
                logger.info(f"Registered bound prompt '{p_name or attr_name}' to {mcp_name}")

            # 注册 @resource
            elif getattr(original_attr, '_is_resource', False):
                r_uri = getattr(original_attr, '_resource_uri', None)
                r_name = getattr(original_attr, '_resource_name', None)
                mcp.resource(uri=r_uri, name=r_name)(register_callable)
                logger.info(f"Registered bound resource '{r_name or attr_name}' to {mcp_name}")
        
        
        # 4. MCP 注入到模块
        import sys
        module_name = cls.__module__
        if module_name in sys.modules:
            module = sys.modules[module_name]
            setattr(module, f"{cls.__name__}_mcp", mcp)
            logger.info(f"Injected MCP instance into module {module_name} as {cls.__name__}_mcp")

        # 5. 注册 Skill 到 SkillRegistry (legacy support mainly)
        final_instruction = instruction or cls.__doc__ or f"Skill: {final_skill_name}"
        final_instruction = final_instruction.strip()

        if allowed_tools is not None:
            final_allowed_tools = _validate_allowed_tools(allowed_tools)
        else:
            final_allowed_tools = tool_refs

        skill_def = SkillDefinition(
            id=final_skill_name,
            namespace="default",
            name=final_skill_name.replace('_', ' ').title(),
            version=version,
            description=final_instruction[:100],
            when_to_use=when_to_use or final_skill_name,
            allowed_tools=final_allowed_tools,
            params_override=params_override or {},
            ttl=ttl,
            instruction=final_instruction,
            context="production",
            agent="default"
        )
        SkillRegistry.register(skill_def)
        logger.info(f"Registered skill definition: {final_skill_name}")

        return cls
    
    return decorator

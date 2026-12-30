"""Normalize OpenAI-compatible thinking controls before model-specific mapping."""


def _object(value, name):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be an object")
    return value


def thinking_kwargs(req, map_effort, default=None):
    """An explicit disable wins. Otherwise use the first supplied effort."""
    reasoning = _object(req.get("reasoning"), "reasoning")
    template = _object(req.get("chat_template_kwargs"), "chat_template_kwargs")
    controls = [req.get("enable_thinking"), template.get("enable_thinking")]
    if any(value is not None and not isinstance(value, bool) for value in controls):
        raise ValueError("enable_thinking must be a boolean")
    thinking = req.get("thinking")
    mode = None
    if isinstance(thinking, dict):
        mode = thinking.get("type")
        if mode not in ("enabled", "disabled", "adaptive"):
            raise ValueError("thinking.type must be enabled, disabled or adaptive")
    elif isinstance(thinking, bool):
        controls.append(thinking)
    elif isinstance(thinking, str):
        mode = thinking.strip().lower()
    elif thinking is not None:
        raise ValueError("thinking must be a boolean, a mode or an object")
    enabled_modes = ("enabled", "adaptive", "on", "true")
    levels = (req.get("reasoning_effort"), reasoning.get("effort"),
              template.get("reasoning_effort"), template.get("thinking_mode"),
              mode if mode not in enabled_modes else None)
    level = next((value for value in levels if value not in (None, "")), None)
    if any(value is False for value in controls) or mode in ("disabled", "off", "none", "false"):
        kwargs = map_effort(False)
    elif level is not None:
        kwargs = map_effort(level)
    elif any(value is True for value in controls) or mode in enabled_modes:
        kwargs = {"enable_thinking": True}
    else:
        kwargs = map_effort(default)
    if "preserve_thinking" in template:
        preserve = template["preserve_thinking"]
        if preserve is not None and not isinstance(preserve, bool):
            raise ValueError("preserve_thinking must be a boolean or null")
        if preserve is not None:
            kwargs["preserve_thinking"] = preserve
    return kwargs


def effective_effort(kwargs, thinking):
    return str(kwargs.get("reasoning_effort") or "high") if thinking else "off"

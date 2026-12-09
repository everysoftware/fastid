from dataclasses import dataclass


@dataclass
class EditorState:
    channel: str
    selected_id: str | None = None
    is_new: bool = False
    form_values: dict[str, str] | None = None
    error: str | None = None
    success: str | None = None

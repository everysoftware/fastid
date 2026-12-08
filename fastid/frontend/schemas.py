from fastid.core.schemas import BaseModel


class WebManifestIcon(BaseModel):
    """Single icon entry in a Web App Manifest."""

    src: str
    sizes: str
    type: str
    purpose: str = "any"


class WebAppManifest(BaseModel):
    """Web App Manifest payload for Progressive Web App installation."""

    id: str
    name: str
    short_name: str
    description: str
    start_url: str
    scope: str
    display: str
    background_color: str
    theme_color: str
    icons: list[WebManifestIcon]

from io import BytesIO
from urllib.parse import urlsplit

import anyio.to_thread
from fastapi import APIRouter, HTTPException, Request
from PIL import Image, ImageOps
from starlette.responses import Response

from fastid.auth.dependencies import UserDep
from fastid.auth.schemas import UserDTO
from fastid.core.dependencies import ServerURLDep
from fastid.database.dependencies import UOWDep

MAX_UPLOAD = 5 * 1024 * 1024
MAX_PIXELS = 16_000_000
AVATAR_SIZE = (256, 256)
ALLOWED_AVATAR_CONTENT_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
router = APIRouter(tags=["Users"])


def avatar_request(request: Request, server_url: str, *, mutation: bool = False) -> None:
    origin = request.headers.get("origin")
    server = urlsplit(server_url)
    expected_origin = f"{server.scheme}://{server.netloc}"
    if (origin and origin.rstrip("/") != expected_origin) or request.headers.get("sec-fetch-site") in {
        "cross-site",
        "same-site",
    }:
        raise HTTPException(403, "Avatar access requires the FastID origin")
    if mutation and request.headers.get("x-fastid-avatar") != "1":
        raise HTTPException(403, "Missing avatar request header")


def process_avatar_image(data: bytes) -> bytes:
    """Validate, crop, strip metadata, and re-encode a static avatar image as WebP."""
    try:
        with Image.open(BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > MAX_PIXELS or getattr(image, "is_animated", False):
                message = "Image is too large or animated"
                raise ValueError(message)  # noqa: TRY301
            image.load()
            picture = ImageOps.fit(
                ImageOps.exif_transpose(image).convert("RGB"), AVATAR_SIZE, method=Image.Resampling.LANCZOS
            )
            picture.info.clear()
            output = BytesIO()
            picture.save(output, "WEBP", quality=85, method=4)
            return output.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        message = "Use a valid static JPEG, PNG or WebP up to 16 megapixels"
        raise ValueError(message) from exc


def normalize_avatar(data: bytes) -> bytes:
    try:
        return process_avatar_image(data)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/users/me/avatar", response_model=UserDTO)
async def upload_avatar(request: Request, user: UserDep, uow: UOWDep, server_url: ServerURLDep) -> UserDTO:
    avatar_request(request, server_url, mutation=True)
    if request.headers.get("content-type", "").split(";")[0].strip().lower() not in ALLOWED_AVATAR_CONTENT_TYPES:
        raise HTTPException(400, "Use JPEG, PNG or WebP")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_UPLOAD:
            raise HTTPException(413, "Avatar must be no larger than 5 MB")
        data.extend(chunk)
    user.avatar_image = await anyio.to_thread.run_sync(normalize_avatar, bytes(data))
    await uow.commit()
    return UserDTO.model_validate(user)


@router.get("/users/me/avatar")
def get_avatar(request: Request, user: UserDep, server_url: ServerURLDep) -> Response:
    avatar_request(request, server_url)
    if user.avatar_image is None:
        raise HTTPException(404, "No avatar uploaded")
    return Response(
        user.avatar_image,
        media_type="image/webp",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/users/me/avatar", response_model=UserDTO)
async def delete_avatar(request: Request, user: UserDep, uow: UOWDep, server_url: ServerURLDep) -> UserDTO:
    avatar_request(request, server_url, mutation=True)
    user.avatar_image = None
    await uow.commit()
    return UserDTO.model_validate(user)

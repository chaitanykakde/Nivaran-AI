"""Canonical pixel fingerprints and bounded vision inputs."""
from hashlib import sha256
from io import BytesIO
from struct import pack


def _decode(data: bytes):
    from PIL import Image, ImageOps

    if len(data) > 5 * 1024 * 1024:
        raise ValueError("Image exceeds 5 MB")
    with Image.open(BytesIO(data)) as source:
        if source.width * source.height > 20_000_000:
            raise ValueError("Image has too many pixels")
        return ImageOps.exif_transpose(source).convert("RGB")


def fingerprints(data: bytes) -> tuple[str, str]:
    image = _decode(data)
    pixels = pack(">II", *image.size) + image.tobytes()
    return sha256(data).hexdigest(), sha256(pixels).hexdigest()


def jpeg_for_judge(data: bytes) -> bytes:
    image = _decode(data)
    image.thumbnail((1024, 1024))
    output = BytesIO()
    image.save(output, "JPEG", quality=82)
    return output.getvalue()


def visual_findings(before: bytes, after: bytes) -> tuple[str, ...]:
    """Conservative similarity/quality findings, never a fraud verdict."""
    from PIL import ImageChops, ImageStat
    first,second = _decode(before),_decode(after)
    gray=second.convert('L')
    if min(second.size)<96 or ImageStat.Stat(gray).stddev[0]<8:
        return ('PHOTO_UNCLEAR',)
    size=(32,32)
    target=gray.resize(size)
    for ratio in (1,.8,.6,.5):
        width,height=max(1,int(first.width*ratio)),max(1,int(first.height*ratio))
        for x in (0,(first.width-width)//2,first.width-width):
            for y in (0,(first.height-height)//2,first.height-height):
                sample=first.crop((x,y,x+width,y+height)).convert('L').resize(size)
                distance=ImageStat.Stat(ImageChops.difference(sample,target)).mean[0]
                if distance<8:
                    return ('POSSIBLE_RESIZE_OR_CROP',)
    return ()

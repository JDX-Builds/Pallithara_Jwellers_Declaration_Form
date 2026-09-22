import cv2
import numpy as np


def load_image_from_bytes(image_bytes: bytes) -> np.ndarray:
    """Converts raw uploaded bytes into an OpenCV image."""
    nparr = np.frombuffer(image_bytes, np.uint8)
    return cv2.imdecode(nparr, cv2.IMREAD_COLOR)


def deskew(image: np.ndarray) -> np.ndarray:
    """Straightens a slightly rotated/tilted photo of the card."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    gray = cv2.bitwise_not(gray)
    coords = np.column_stack(np.where(gray > 0))

    if len(coords) == 0:
        return image  # nothing to deskew

    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = -(90 + angle)
    else:
        angle = -angle

    (h, w) = image.shape[:2]
    center = (w // 2, h // 2)
    matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    rotated = cv2.warpAffine(image, matrix, (w, h), flags=cv2.INTER_CUBIC,
                              borderMode=cv2.BORDER_REPLICATE)
    return rotated


def denoise(image: np.ndarray) -> np.ndarray:
    """Reduces graininess/noise, common with phone camera photos."""
    return cv2.fastNlMeansDenoisingColored(image, None, 10, 10, 7, 21)


def preprocess_pipeline(image_bytes: bytes) -> np.ndarray:
    """Full preprocessing pipeline: bytes in, cleaned-up image out."""
    image = load_image_from_bytes(image_bytes)
    image = deskew(image)
    image = denoise(image)
    return image
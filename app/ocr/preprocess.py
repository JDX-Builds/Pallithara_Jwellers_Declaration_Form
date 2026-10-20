import cv2
import numpy as np

# --- Tunable limits ---
MAX_DETECT_SIDE = 1200
MAX_CARD_SIDE = 2200
MAX_FALLBACK_SIDE = 3000
MAX_FIRST_READ_SIDE = 4000

MIN_CARD_AREA_RATIO = 0.08
MAX_CARD_AREA_RATIO = 0.98
MIN_RECTANGULARITY = 0.82
CARD_ASPECT_RANGE = (1.25, 2.0)


class InvalidImageError(ValueError):
    """Raised when uploaded bytes are not a readable image."""


def load_image_from_bytes(image_bytes: bytes) -> np.ndarray:
    if not image_bytes:
        raise InvalidImageError("The uploaded file is empty.")

    image = cv2.imdecode(
        np.frombuffer(image_bytes, np.uint8),
        cv2.IMREAD_COLOR,
    )

    if image is None:
        raise InvalidImageError("The uploaded file is not a readable image.")

    return image


def _limit_size(image: np.ndarray, max_side: int) -> np.ndarray:
    h, w = image.shape[:2]
    longest = max(h, w)

    if longest <= max_side:
        return image

    scale = max_side / longest
    return cv2.resize(
        image,
        None,
        fx=scale,
        fy=scale,
        interpolation=cv2.INTER_AREA,
    )


def _order_points(pts: np.ndarray) -> np.ndarray:
    """Order points as top-left, top-right, bottom-right, bottom-left."""
    rect = np.zeros((4, 2), dtype="float32")

    s = pts.sum(axis=1)
    d = np.diff(pts, axis=1).ravel()

    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    rect[1] = pts[np.argmin(d)]
    rect[3] = pts[np.argmax(d)]

    return rect


def _dist(a, b) -> float:
    return float(np.hypot(a[0] - b[0], a[1] - b[1]))


def _quad_from_contour(contour, img_area: float):
    """Find a plausible four-corner ID card outline."""
    ratio = cv2.contourArea(contour) / img_area

    if not MIN_CARD_AREA_RATIO <= ratio <= MAX_CARD_AREA_RATIO:
        return None

    hull = cv2.convexHull(contour)
    perimeter = cv2.arcLength(hull, True)

    quad = None

    for eps in (0.015, 0.02, 0.03, 0.05, 0.08):
        approx = cv2.approxPolyDP(hull, eps * perimeter, True)

        if len(approx) == 4:
            quad = approx.reshape(4, 2).astype("float32")
            break

    if quad is None:
        quad = cv2.boxPoints(
            cv2.minAreaRect(hull)
        ).astype("float32")

    quad_area = cv2.contourArea(quad)

    if quad_area <= 0:
        return None

    rectangularity = cv2.contourArea(hull) / quad_area

    if rectangularity < MIN_RECTANGULARITY:
        return None

    quad = _order_points(quad)
    tl, tr, br, bl = quad

    width = (_dist(tl, tr) + _dist(bl, br)) / 2
    height = (_dist(tl, bl) + _dist(tr, br)) / 2

    if min(width, height) <= 0:
        return None

    aspect = max(width, height) / min(width, height)

    if not CARD_ASPECT_RANGE[0] <= aspect <= CARD_ASPECT_RANGE[1]:
        return None

    return quad


def _find_card_quad(image: np.ndarray):
    """Detect a card using edges and adaptive thresholding."""
    h, w = image.shape[:2]

    scale = min(1.0, MAX_DETECT_SIDE / max(h, w))

    small = (
        cv2.resize(
            image,
            None,
            fx=scale,
            fy=scale,
            interpolation=cv2.INTER_AREA,
        )
        if scale < 1.0
        else image
    )

    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)

    img_area = float(gray.shape[0] * gray.shape[1])

    masks = []

    # Edge-based detection
    edges = cv2.Canny(gray, 30, 100)
    edges = cv2.dilate(
        edges,
        np.ones((3, 3), np.uint8),
        iterations=2,
    )
    masks.append(
        cv2.morphologyEx(
            edges,
            cv2.MORPH_CLOSE,
            np.ones((7, 7), np.uint8),
        )
    )

    # Global thresholding, both polarities
    _, otsu = cv2.threshold(
        gray, 0, 255,
        cv2.THRESH_BINARY + cv2.THRESH_OTSU,
    )

    for mask in (otsu, cv2.bitwise_not(otsu)):
        masks.append(
            cv2.morphologyEx(
                mask,
                cv2.MORPH_CLOSE,
                np.ones((5, 5), np.uint8),
            )
        )

    # Adaptive thresholding helps when lighting is uneven
    adaptive = cv2.adaptiveThreshold(
        gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        31,
        7,
    )

    masks.append(
        cv2.morphologyEx(
            adaptive,
            cv2.MORPH_CLOSE,
            np.ones((5, 5), np.uint8),
        )
    )

    candidates = []

    for mask in masks:
        contours, _ = cv2.findContours(
            mask,
            cv2.RETR_EXTERNAL,
            cv2.CHAIN_APPROX_SIMPLE,
        )

        for contour in sorted(
            contours,
            key=cv2.contourArea,
            reverse=True,
        )[:10]:
            quad = _quad_from_contour(contour, img_area)

            if quad is not None:
                candidates.append(
                    (cv2.contourArea(quad), quad)
                )

    if not candidates:
        return None

    # Prefer the largest plausible card outline.
    candidates.sort(key=lambda item: item[0], reverse=True)

    return candidates[0][1] / scale


def _warp_to_flat(image: np.ndarray, quad: np.ndarray) -> np.ndarray:
    """Correct card rotation and perspective using its four corners."""
    tl, tr, br, bl = quad

    width = int(round(max(
        _dist(br, bl),
        _dist(tr, tl),
    )))

    height = int(round(max(
        _dist(tr, br),
        _dist(tl, bl),
    )))

    if width < 2 or height < 2:
        return image

    longest = max(width, height)

    if longest > MAX_CARD_SIDE:
        scale = MAX_CARD_SIDE / longest
        width = max(2, int(width * scale))
        height = max(2, int(height * scale))

    destination = np.array(
        [
            [0, 0],
            [width - 1, 0],
            [width - 1, height - 1],
            [0, height - 1],
        ],
        dtype="float32",
    )

    matrix = cv2.getPerspectiveTransform(
        quad.astype("float32"),
        destination,
    )

    return cv2.warpPerspective(
        image,
        matrix,
        (width, height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )


def _crop_card(image: np.ndarray):
    """Return a perspective-corrected card, or the original photo."""
    quad = _find_card_quad(image)

    if quad is None:
        return _limit_size(image, MAX_FALLBACK_SIDE), False

    return _warp_to_flat(image, quad), True


def deskew(image: np.ndarray) -> np.ndarray:
    """Correct card rotation and perspective when card corners are detected."""
    return _crop_card(image)[0]


def denoise(image: np.ndarray) -> np.ndarray:
    """Reduce image noise without aggressively smoothing text."""
    return cv2.fastNlMeansDenoisingColored(
        image,
        None,
        7,
        7,
        7,
        21,
    )


def _enhance_for_ocr(image: np.ndarray) -> np.ndarray:
    """Improve local contrast and mildly sharpen text."""
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    l_channel, a_channel, b_channel = cv2.split(lab)

    clahe = cv2.createCLAHE(
        clipLimit=2.0,
        tileGridSize=(8, 8),
    )

    l_channel = clahe.apply(l_channel)

    enhanced = cv2.cvtColor(
        cv2.merge((l_channel, a_channel, b_channel)),
        cv2.COLOR_LAB2BGR,
    )

    blurred = cv2.GaussianBlur(
        enhanced,
        (0, 0),
        sigmaX=1.0,
    )

    sharpened = cv2.addWeighted(
        enhanced,
        1.35,
        blurred,
        -0.35,
        0,
    )

    return sharpened


def _threshold_for_ocr(image: np.ndarray) -> np.ndarray:
    """Create a high-contrast grayscale variant."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    gray = cv2.createCLAHE(
        clipLimit=2.0,
        tileGridSize=(8, 8),
    ).apply(gray)

    return cv2.adaptiveThreshold(
        gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        31,
        11,
    )


def prepare_images(image_bytes: bytes):
    """
    Generate alternative images for OCR:
    1. Original denoised image
    2. Contrast-enhanced and sharpened image
    3. Thresholded image
    4. Perspective-corrected card
    5. Enhanced and thresholded corrected card
    """
    original = _limit_size(
        load_image_from_bytes(image_bytes),
        MAX_FIRST_READ_SIDE,
    )

    # Preserve the original text appearance as a baseline.
    yield denoise(original)

    # Help OCR with mild blur and low contrast.
    enhanced = _enhance_for_ocr(original)
    yield enhanced

    # High-contrast alternative.
    yield _threshold_for_ocr(enhanced)

    # Correct rotation and perspective if the card can be detected.
    straightened, was_cropped = _crop_card(original)

    if was_cropped:
        yield denoise(straightened)

        enhanced_card = _enhance_for_ocr(straightened)
        yield enhanced_card

        yield _threshold_for_ocr(enhanced_card)


def preprocess_pipeline(image_bytes: bytes) -> np.ndarray:
    """Return the first preprocessing variant for backward compatibility."""
    return next(prepare_images(image_bytes))

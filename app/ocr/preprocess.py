import cv2
import numpy as np

# --- Tunable limits ---
MAX_DETECT_SIDE = 800          # card detection runs on a small copy (fast)
MAX_CARD_SIDE = 1800           # long side of the cropped card sent to OCR
MAX_FALLBACK_SIDE = 2500       # long side when no card is found and the full photo is used
MAX_FIRST_READ_SIDE = 4000     # first read keeps the photo as-is; only giant (>12MP) photos are shrunk
MIN_CARD_AREA_RATIO = 0.15     # card must cover at least 15% of the photo
MAX_CARD_AREA_RATIO = 0.97     # above this the photo is already just the card
MIN_RECTANGULARITY = 0.88      # contour must fill at least 88% of its 4-corner box
CARD_ASPECT_RANGE = (1.25, 2.0)  # long side / short side (ID-1 card is about 1.59)


class InvalidImageError(ValueError):
    """Raised when uploaded bytes are not a readable image."""


def load_image_from_bytes(image_bytes: bytes) -> np.ndarray:
    """Converts raw uploaded bytes into an OpenCV image. Raises InvalidImageError if not an image."""
    if not image_bytes:
        raise InvalidImageError("The uploaded file is empty.")
    nparr = np.frombuffer(image_bytes, np.uint8)
    image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if image is None:
        raise InvalidImageError("The uploaded file is not a readable image.")
    return image


def _limit_size(image: np.ndarray, max_side: int) -> np.ndarray:
    h, w = image.shape[:2]
    longest = max(h, w)
    if longest <= max_side:
        return image
    scale = max_side / longest
    return cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)


def _order_points(pts: np.ndarray) -> np.ndarray:
    """Orders 4 corner points as: top-left, top-right, bottom-right, bottom-left."""
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    d = np.diff(pts, axis=1).ravel()
    rect[0] = pts[np.argmin(s)]     # top-left     (smallest x+y)
    rect[2] = pts[np.argmax(s)]     # bottom-right (largest x+y)
    rect[1] = pts[np.argmin(d)]     # top-right    (smallest y-x)
    rect[3] = pts[np.argmax(d)]     # bottom-left  (largest y-x)
    return rect


def _dist(a, b) -> float:
    return float(np.hypot(a[0] - b[0], a[1] - b[1]))


def _quad_from_contour(contour, img_area: float):
    """Turns a contour into a validated 4-corner card outline, or None if it doesn't look like a card."""
    ratio = cv2.contourArea(contour) / img_area
    if ratio < MIN_CARD_AREA_RATIO or ratio > MAX_CARD_AREA_RATIO:
        return None

    hull = cv2.convexHull(contour)
    peri = cv2.arcLength(hull, True)

    quad = None
    for eps in (0.02, 0.03, 0.05, 0.08):
        approx = cv2.approxPolyDP(hull, eps * peri, True)
        if len(approx) == 4:
            quad = approx.reshape(4, 2).astype("float32")
            break
    if quad is None:
        quad = cv2.boxPoints(cv2.minAreaRect(hull)).astype("float32")

    quad_area = cv2.contourArea(quad)
    if quad_area <= 0 or cv2.contourArea(hull) / quad_area < MIN_RECTANGULARITY:
        return None

    quad = _order_points(quad)
    tl, tr, br, bl = quad
    w = (_dist(tl, tr) + _dist(bl, br)) / 2
    h = (_dist(tl, bl) + _dist(tr, br)) / 2
    if min(w, h) <= 0:
        return None
    aspect = max(w, h) / min(w, h)
    if not (CARD_ASPECT_RANGE[0] <= aspect <= CARD_ASPECT_RANGE[1]):
        return None
    return quad


def _find_card_quad(image: np.ndarray):
    """
    Looks for a card-shaped outline in the photo (using two methods:
    edge detection and brightness thresholding). Returns 4 corner points in
    the ORIGINAL image's coordinates, or None if no card-like shape is found.
    """
    h, w = image.shape[:2]
    scale = min(1.0, MAX_DETECT_SIDE / max(h, w))
    small = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else image
    img_area = float(small.shape[0] * small.shape[1])

    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)

    masks = []
    # Method 1: edges, thickened so the card outline becomes one closed loop
    edges = cv2.Canny(gray, 40, 120)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=2)
    masks.append(cv2.morphologyEx(edges, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8)))
    # Method 2: brightness split (card vs. background), both polarities
    _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    for m in (otsu, cv2.bitwise_not(otsu)):
        masks.append(cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)))

    best_quad, best_area = None, 0.0
    for mask in masks:
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:5]:
            quad = _quad_from_contour(contour, img_area)
            if quad is not None:
                area = cv2.contourArea(quad)
                if area > best_area:
                    best_quad, best_area = quad, area
                break   # biggest valid card-like shape for this mask is enough
    if best_quad is None:
        return None
    return best_quad / scale


def _warp_to_flat(image: np.ndarray, quad: np.ndarray) -> np.ndarray:
    """Cuts the card out and flattens it (fixes tilt AND perspective)."""
    tl, tr, br, bl = quad
    width = int(round(max(_dist(br, bl), _dist(tr, tl))))
    height = int(round(max(_dist(tr, br), _dist(tl, bl))))

    longest = max(width, height)
    if longest > MAX_CARD_SIDE:
        s = MAX_CARD_SIDE / longest
        width, height = int(width * s), int(height * s)

    dst = np.array([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]], dtype="float32")
    matrix = cv2.getPerspectiveTransform(quad.astype("float32"), dst)
    return cv2.warpPerspective(image, matrix, (width, height), flags=cv2.INTER_CUBIC,
                               borderMode=cv2.BORDER_REPLICATE)


def _crop_card(image: np.ndarray):
    """Returns (image, was_cropped). If no card is found the photo is returned as-is."""
    quad = _find_card_quad(image)
    if quad is None:
        return _limit_size(image, MAX_FALLBACK_SIDE), False
    return _warp_to_flat(image, quad), True


def deskew(image: np.ndarray) -> np.ndarray:
    """
    Finds the card in the photo, cuts it out and straightens it (tilt and perspective).
    If no card-like shape is found, the photo is returned unchanged (never made worse).
    (Name kept from the old version so existing imports keep working.)
    """
    return _crop_card(image)[0]


def denoise(image: np.ndarray) -> np.ndarray:
    """Reduces graininess/noise, common with phone camera photos."""
    return cv2.fastNlMeansDenoisingColored(image, None, 10, 10, 7, 21)


def prepare_images(image_bytes: bytes):
    """
    Yields the images to try OCR on, in this order:
      1. the photo as taken + denoise  (exactly what the proven earlier pipeline read)
      2. the card cut out and flattened + denoise  (helps uncropped / tilted photos)
    The second image is only built if the caller asks for it, so a clean photo
    costs no extra time. Raises InvalidImageError if the bytes are not an image.
    """
    original = load_image_from_bytes(image_bytes)
    yield denoise(_limit_size(original, MAX_FIRST_READ_SIDE))

    straightened, was_cropped = _crop_card(original)
    if was_cropped:
        yield denoise(straightened)


def preprocess_pipeline(image_bytes: bytes) -> np.ndarray:
    """Preprocessing for a single read: bytes in, cleaned-up image out (the first image)."""
    return next(prepare_images(image_bytes))
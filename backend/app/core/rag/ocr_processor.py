"""OCR 处理器：为知识库提供图片文字提取能力（Phase 3）"""
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class OCRProcessor:
    """图片 OCR 处理器：从图片中提取文字

    支持 pytesseract（Tesseract OCR）和 PaddleOCR，按优先级自动选用。
    """

    def __init__(self, lang: str = "chi_sim+eng"):
        self.lang = lang
        self._pytesseract_available = False
        self._paddle_available = False
        self._init_engines()

    def _init_engines(self):
        """检测可用的 OCR 引擎"""
        # 检测 pytesseract
        try:
            import pytesseract
            # 尝试调用以验证可用性
            pytesseract.get_tesseract_version()
            self._pytesseract_available = True
            logger.info("OCR: pytesseract available")
        except (ImportError, Exception) as e:
            logger.info(f"OCR: pytesseract not available ({e})")

        # 检测 PaddleOCR
        try:
            from paddleocr import PaddleOCR
            self._paddle_available = True
            logger.info("OCR: PaddleOCR available")
        except ImportError:
            logger.info("OCR: PaddleOCR not available")

        if not self._pytesseract_available and not self._paddle_available:
            logger.warning(
                "No OCR engine available. Install one of:\n"
                "  - pip install pytesseract  (requires Tesseract-OCR)\n"
                "  - pip install paddleocr    (better Chinese support)\n"
                "OCR will be skipped."
            )

    def extract_text(self, image_path: str) -> str:
        """从图片中提取文字

        Args:
            image_path: 图片文件路径

        Returns:
            提取的文本内容
        """
        # 优先使用 PaddleOCR（中文支持更好）
        if self._paddle_available:
            return self._extract_with_paddle(image_path)

        # 其次使用 pytesseract
        if self._pytesseract_available:
            return self._extract_with_tesseract(image_path)

        logger.warning(f"No OCR engine available, skipping: {image_path}")
        return ""

    def _extract_with_tesseract(self, image_path: str) -> str:
        """使用 pytesseract 提取文字"""
        try:
            from PIL import Image
            import pytesseract

            img = Image.open(image_path)
            text = pytesseract.image_to_string(img, lang=self.lang)
            text = text.strip()
            logger.info(f"Tesseract OCR extracted {len(text)} chars from {image_path}")
            return text
        except Exception as e:
            logger.error(f"Tesseract OCR failed for {image_path}: {e}")
            return ""

    def _extract_with_paddle(self, image_path: str) -> str:
        """使用 PaddleOCR 提取文字"""
        try:
            from paddleocr import PaddleOCR

            ocr = PaddleOCR(
                use_angle_cls=True,
                lang="ch",
                show_log=False,
            )
            result = ocr.ocr(image_path, cls=True)

            if not result or not result[0]:
                return ""

            lines = [line[1][0] for line in result[0] if line and len(line) > 1]
            text = "\n".join(lines)
            logger.info(f"PaddleOCR extracted {len(text)} chars from {image_path}")
            return text
        except Exception as e:
            logger.error(f"PaddleOCR failed for {image_path}: {e}")
            return ""


# 全局单例
_ocr_processor: Optional[OCRProcessor] = None


def get_ocr_processor(lang: str = "chi_sim+eng") -> OCRProcessor:
    global _ocr_processor
    if _ocr_processor is None:
        _ocr_processor = OCRProcessor(lang=lang)
    return _ocr_processor

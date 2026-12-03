import type { ReceiptScanResult } from "@/types";
import { apiRequest, apiUpload, USE_MOCK_API } from "./api";

export interface OcrStatus {
  available: boolean;
  /** "paddleocr" (primary) or "tesseract" (fallback). */
  engine?: string | null;
  version?: string | null;
  languages: string[];
  models?: string[];
  modelsLoaded?: boolean | null;
  cacheDir?: string | null;
  reason?: string | null;
}

export const MOCK_MODE_OCR_MESSAGE =
  "Chế độ demo (không có backend) không thể đọc hóa đơn bằng OCR. Hãy kết nối backend (NEXT_PUBLIC_API_BASE_URL) hoặc nhập giao dịch thủ công bên dưới.";

/**
 * Smart Receipt Scanner. The image is uploaded to the FinPilot backend, where PaddleOCR
 * runs locally (Tesseract only as a fallback; no external AI service). The response holds
 * the complete OCR output (rawOcr) and the parsed fields (extractedData). Nothing is saved
 * by scanning: the user reviews the fields and saves through the regular transactions API.
 */
export const scannerService = {
  async scanReceipt(file: File): Promise<ReceiptScanResult> {
    if (USE_MOCK_API) {
      // There is no OCR engine in the browser demo; never fabricate a result.
      throw new Error(MOCK_MODE_OCR_MESSAGE);
    }
    const form = new FormData();
    form.append("file", file);
    return apiUpload<ReceiptScanResult>("/scanner/receipt", form);
  },

  async ocrStatus(): Promise<OcrStatus> {
    if (USE_MOCK_API) return { available: false, languages: [], reason: "mock_mode" };
    return apiRequest<OcrStatus>("/scanner/ocr-status");
  },
};

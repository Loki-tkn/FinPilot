import type { Product, ScanResult } from "@/types";
import { PRODUCT_CATALOG, SCAN_KEYWORDS } from "@/mocks/products";
import { apiUpload, mockDelay, USE_MOCK_API } from "./api";

export interface ScanInput {
  file?: File | null;
  name?: string;
  price?: number;
}

function findByKeywords(text: string): Product | null {
  const normalized = text.toLowerCase();
  for (const [productId, keywords] of Object.entries(SCAN_KEYWORDS)) {
    if (keywords.some((keyword) => normalized.includes(keyword))) {
      const product = PRODUCT_CATALOG.find((item) => item.id === productId);
      if (product) return product;
    }
  }
  return null;
}

function buildCustomProduct(name: string, price?: number): Product {
  return {
    id: `custom-${Date.now().toString(36)}`,
    name: name.trim(),
    brand: "Chưa xác định",
    category: "other",
    categoryLabel: "Sản phẩm khác",
    price: price && price > 0 ? price : 4_500_000,
    emoji: "📦",
    description: "Sản phẩm do bạn nhập thủ công, chưa có trong danh mục mẫu.",
    intent: "want",
    lifespanMonths: 36,
  };
}

/**
 * Mock mode simulates recognition locally. API mode uploads the image to the
 * FastAPI vision endpoint, where Gemini (or the server-side heuristic) extracts
 * the product. The purchase decision is always made separately.
 */
export const scannerService = {
  async scan({ file, name, price }: ScanInput): Promise<ScanResult> {
    if (!USE_MOCK_API) {
      const form = new FormData();
      if (file) form.append("file", file);
      if (name) form.append("name", name);
      if (price && price > 0) form.append("price", String(price));
      return apiUpload<ScanResult>("/scanner/scan", form);
    }

    const text = `${name ?? ""} ${file?.name ?? ""}`.trim();
    const matched = findByKeywords(text);

    let product: Product;
    let confidence: number;

    if (matched) {
      product = price && price > 0 ? { ...matched, price } : matched;
      confidence = name ? 0.97 : 0.89 + ((file?.size ?? 0) % 8) / 100;
    } else if (name?.trim()) {
      product = buildCustomProduct(name, price);
      confidence = 0.86;
    } else {
      const index = (file?.size ?? 0) % PRODUCT_CATALOG.length;
      product = PRODUCT_CATALOG[index];
      confidence = 0.82 + ((file?.size ?? 0) % 10) / 100;
    }

    const attributes = [
      { label: "Thương hiệu", value: product.brand },
      { label: "Danh mục", value: product.categoryLabel },
      { label: "Giá tham khảo", value: new Intl.NumberFormat("vi-VN").format(product.price) + " ₫" },
      { label: "Vòng đời ước tính", value: `${product.lifespanMonths} tháng` },
      { label: "Tình trạng", value: "Mới 100% – có bảo hành" },
      {
        label: "Nguồn nhận diện",
        value: name ? "Nhập thủ công" : "Hình ảnh sản phẩm",
      },
    ];

    return mockDelay<ScanResult>(
      {
        product,
        confidence: Math.min(0.99, Number(confidence.toFixed(2))),
        source: name ? "manual" : "image",
        scannedAt: new Date().toISOString(),
        attributes,
      },
      1_900,
    );
  },

  getCatalog(): Product[] {
    return PRODUCT_CATALOG;
  },
};

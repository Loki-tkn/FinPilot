import type {
  FinanceSnapshot,
  Product,
  ProductCategory,
  PurchaseAssessment,
  Transaction,
  TransactionCategory,
} from "@/types";
import { assessPurchase } from "@/lib/purchase-engine";
import { PRODUCT_CATALOG } from "@/mocks/products";
import { commitDb, createId } from "@/mocks/store";
import { todayISO } from "@/lib/format";
import { apiRequest, USE_MOCK_API } from "./api";

export interface PurchaseAssessmentResult {
  analysisId: string;
  assessment: PurchaseAssessment;
  product: Product;
}

interface ServerAnalysis {
  id: string;
  product: Product;
  price: number;
  assessment: PurchaseAssessment;
  createdAt: string;
}

const CATEGORY_TO_TRANSACTION: Record<ProductCategory, TransactionCategory> = {
  electronics: "shopping",
  audio: "shopping",
  home: "housing",
  fashion: "shopping",
  fitness: "health",
  education: "education",
  other: "other",
};

export const purchaseService = {
  getCatalog(): Product[] {
    return PRODUCT_CATALOG;
  },

  getProduct(productId: string): Product | undefined {
    return PRODUCT_CATALOG.find((product) => product.id === productId);
  },

  async assess(product: Product, price: number, snapshot: FinanceSnapshot): Promise<PurchaseAssessmentResult> {
    if (USE_MOCK_API) {
      return {
        analysisId: "",
        assessment: assessPurchase({
          product,
          price,
          profile: snapshot.profile,
          balance: snapshot.balance,
          transactions: snapshot.transactions,
          goals: snapshot.goals,
        }),
        product,
      };
    }

    const knownProduct = PRODUCT_CATALOG.some((item) => item.id === product.id);
    const analysis = await apiRequest<ServerAnalysis>("/purchase/analyses", {
      method: "POST",
      body: JSON.stringify({
        ...(knownProduct ? { productId: product.id } : {}),
        product,
        price,
      }),
    });

    return {
      analysisId: analysis.id,
      assessment: analysis.assessment,
      product: analysis.product,
    };
  },

  async record(analysisId: string, product: Product, price: number): Promise<FinanceSnapshot> {
    if (USE_MOCK_API) {
      return commitDb((db) => {
        if (price > db.balance) throw new Error("Số dư không đủ để ghi nhận giao dịch này.");
        const transaction: Transaction = {
          id: createId("txn"),
          title: `Mua ${product.name}`,
          amount: price,
          type: "expense",
          category: CATEGORY_TO_TRANSACTION[product.category],
          date: todayISO(),
          note: "Ghi nhận từ Purchase Coach",
          merchant: product.brand,
        };
        db.transactions.unshift(transaction);
        db.balance -= price;
      });
    }

    const response = await apiRequest<{ transactionId: string; snapshot: FinanceSnapshot }>(
      "/purchase/purchases",
      {
        method: "POST",
        body: JSON.stringify({ analysisId, confirm: true }),
      },
    );
    return response.snapshot;
  },
};

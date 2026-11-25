import type { FinanceSnapshot, Product, PurchaseAssessment } from "@/types";
import { assessPurchase } from "@/lib/purchase-engine";
import { PRODUCT_CATALOG } from "@/mocks/products";

export const purchaseService = {
  getCatalog(): Product[] {
    return PRODUCT_CATALOG;
  },

  getProduct(productId: string): Product | undefined {
    return PRODUCT_CATALOG.find((product) => product.id === productId);
  },

  assess(product: Product, price: number, snapshot: FinanceSnapshot): PurchaseAssessment {
    return assessPurchase({
      product,
      price,
      profile: snapshot.profile,
      balance: snapshot.balance,
      transactions: snapshot.transactions,
      goals: snapshot.goals,
    });
  },
};

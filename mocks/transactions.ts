import type { Transaction, TransactionInput } from "@/types";

type SeedTransaction = Omit<TransactionInput, "date"> & { monthOffset: number; day: number };

const today = new Date();

function toISO(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

/** Dates are generated relative to "today" so the demo always looks current. */
function dateFor(monthOffset: number, day: number): string {
  const base = new Date(today.getFullYear(), today.getMonth() - monthOffset, 1);
  const lastDay = new Date(base.getFullYear(), base.getMonth() + 1, 0).getDate();
  const safeDay =
    monthOffset === 0 ? Math.min(day, Math.max(today.getDate(), 1)) : Math.min(day, lastDay);
  return toISO(new Date(base.getFullYear(), base.getMonth(), safeDay));
}

const SEED_TRANSACTIONS: SeedTransaction[] = [
  // ── Current month ───────────────────────────────────────────────
  { monthOffset: 0, day: 5, title: "Lương tháng này", merchant: "Công ty TNHH Ánh Dương", amount: 32_000_000, type: "income", category: "salary", note: "Chuyển khoản lương" },
  { monthOffset: 0, day: 12, title: "Freelance thiết kế UI", merchant: "Startup Lumi", amount: 6_500_000, type: "income", category: "freelance", note: "Dự án landing page" },
  { monthOffset: 0, day: 3, title: "Tiền thuê căn hộ", merchant: "Chủ nhà", amount: 8_500_000, type: "expense", category: "housing", note: "Căn hộ Q.7" },
  { monthOffset: 0, day: 6, title: "Bách Hóa Xanh", merchant: "Bách Hóa Xanh", amount: 1_245_000, type: "expense", category: "food", note: "Đi chợ tuần 1" },
  { monthOffset: 0, day: 7, title: "Grab đi làm", merchant: "Grab", amount: 320_000, type: "expense", category: "transport" },
  { monthOffset: 0, day: 8, title: "Highlands Coffee", merchant: "Highlands Coffee", amount: 145_000, type: "expense", category: "food", note: "Cà phê với team" },
  { monthOffset: 0, day: 9, title: "Shopee – Áo khoác", merchant: "Shopee", amount: 890_000, type: "expense", category: "shopping" },
  { monthOffset: 0, day: 10, title: "Hóa đơn điện EVN", merchant: "EVN HCMC", amount: 1_180_000, type: "expense", category: "bills" },
  { monthOffset: 0, day: 10, title: "Vinaphone trả sau", merchant: "Vinaphone", amount: 250_000, type: "expense", category: "bills" },
  { monthOffset: 0, day: 11, title: "CGV Cinemas", merchant: "CGV", amount: 380_000, type: "expense", category: "entertainment", note: "Phim cuối tuần" },
  { monthOffset: 0, day: 13, title: "Nhà thuốc Long Châu", merchant: "Long Châu", amount: 465_000, type: "expense", category: "health" },
  { monthOffset: 0, day: 14, title: "Uniqlo – Quần áo công sở", merchant: "Uniqlo", amount: 1_290_000, type: "expense", category: "shopping" },
  { monthOffset: 0, day: 15, title: "Gogi House", merchant: "Gogi House", amount: 780_000, type: "expense", category: "food", note: "Ăn tối cùng bạn" },
  { monthOffset: 0, day: 16, title: "Học phí IELTS", merchant: "IELTS Fighter", amount: 2_500_000, type: "expense", category: "education" },
  { monthOffset: 0, day: 17, title: "Xăng xe", merchant: "Petrolimex", amount: 300_000, type: "expense", category: "transport" },
  { monthOffset: 0, day: 18, title: "Netflix", merchant: "Netflix", amount: 260_000, type: "expense", category: "entertainment" },
  { monthOffset: 0, day: 19, title: "Phúc Long", merchant: "Phúc Long", amount: 95_000, type: "expense", category: "food" },
  { monthOffset: 0, day: 20, title: "Fahasa – Sách kỹ năng", merchant: "Fahasa", amount: 420_000, type: "expense", category: "education" },
  { monthOffset: 0, day: 21, title: "Tiền nước + internet", merchant: "Viettel", amount: 420_000, type: "expense", category: "bills" },

  // ── Last month ──────────────────────────────────────────────────
  { monthOffset: 1, day: 5, title: "Lương tháng trước", merchant: "Công ty TNHH Ánh Dương", amount: 32_000_000, type: "income", category: "salary" },
  { monthOffset: 1, day: 18, title: "Freelance thiết kế logo", merchant: "Café Mộc", amount: 4_000_000, type: "income", category: "freelance" },
  { monthOffset: 1, day: 3, title: "Tiền thuê căn hộ", merchant: "Chủ nhà", amount: 8_500_000, type: "expense", category: "housing" },
  { monthOffset: 1, day: 8, title: "Siêu thị Co.opmart", merchant: "Co.opmart", amount: 2_100_000, type: "expense", category: "food" },
  { monthOffset: 1, day: 11, title: "Lazada – Đồ gia dụng", merchant: "Lazada", amount: 2_800_000, type: "expense", category: "shopping" },
  { monthOffset: 1, day: 12, title: "Hóa đơn điện + nước", merchant: "EVN HCMC", amount: 1_600_000, type: "expense", category: "bills" },
  { monthOffset: 1, day: 15, title: "Grab + Be tháng này", merchant: "Grab", amount: 800_000, type: "expense", category: "transport" },
  { monthOffset: 1, day: 20, title: "Ăn uống cuối tuần", merchant: "Various", amount: 1_400_000, type: "expense", category: "food" },
  { monthOffset: 1, day: 24, title: "Vé xem phim + bowling", merchant: "CGV", amount: 600_000, type: "expense", category: "entertainment" },
  { monthOffset: 1, day: 27, title: "Khám sức khỏe định kỳ", merchant: "Vinmec", amount: 500_000, type: "expense", category: "health" },

  // ── Two months ago ──────────────────────────────────────────────
  { monthOffset: 2, day: 5, title: "Lương tháng trước", merchant: "Công ty TNHH Ánh Dương", amount: 32_000_000, type: "income", category: "salary" },
  { monthOffset: 2, day: 20, title: "Freelance banner campaign", merchant: "Agency Sao Mai", amount: 2_000_000, type: "income", category: "freelance" },
  { monthOffset: 2, day: 3, title: "Tiền thuê căn hộ", merchant: "Chủ nhà", amount: 8_500_000, type: "expense", category: "housing" },
  { monthOffset: 2, day: 7, title: "Đi chợ cả tháng", merchant: "Bách Hóa Xanh", amount: 2_400_000, type: "expense", category: "food" },
  { monthOffset: 2, day: 10, title: "Shopee – Tai nghe", merchant: "Shopee", amount: 1_200_000, type: "expense", category: "shopping" },
  { monthOffset: 2, day: 12, title: "Hóa đơn điện + internet", merchant: "EVN HCMC", amount: 1_400_000, type: "expense", category: "bills" },
  { monthOffset: 2, day: 16, title: "Học phí IELTS", merchant: "IELTS Fighter", amount: 4_000_000, type: "expense", category: "education" },
  { monthOffset: 2, day: 21, title: "Xăng xe + gửi xe", merchant: "Petrolimex", amount: 600_000, type: "expense", category: "transport" },
  { monthOffset: 2, day: 25, title: "Xem phim", merchant: "Lotte Cinema", amount: 400_000, type: "expense", category: "entertainment" },
  { monthOffset: 2, day: 28, title: "Mua thuốc", merchant: "Pharmacity", amount: 300_000, type: "expense", category: "health" },

  // ── Three months ago (holiday month) ────────────────────────────
  { monthOffset: 3, day: 5, title: "Lương tháng trước", merchant: "Công ty TNHH Ánh Dương", amount: 32_000_000, type: "income", category: "salary" },
  { monthOffset: 3, day: 14, title: "Freelance website", merchant: "Nha Khoa An Nhiên", amount: 8_000_000, type: "income", category: "freelance" },
  { monthOffset: 3, day: 3, title: "Tiền thuê căn hộ", merchant: "Chủ nhà", amount: 8_500_000, type: "expense", category: "housing" },
  { monthOffset: 3, day: 9, title: "Du lịch Đà Nẵng", merchant: "Vietnam Airlines", amount: 6_000_000, type: "expense", category: "entertainment", note: "Vé + khách sạn 3 đêm" },
  { monthOffset: 3, day: 12, title: "Ăn uống tại Đà Nẵng", merchant: "Various", amount: 2_200_000, type: "expense", category: "food" },
  { monthOffset: 3, day: 16, title: "Quà lưu niệm", merchant: "Various", amount: 1_500_000, type: "expense", category: "shopping" },
  { monthOffset: 3, day: 18, title: "Hóa đơn điện + nước", merchant: "EVN HCMC", amount: 1_500_000, type: "expense", category: "bills" },
  { monthOffset: 3, day: 22, title: "Di chuyển trong chuyến đi", merchant: "Grab", amount: 900_000, type: "expense", category: "transport" },

  // ── Four months ago ─────────────────────────────────────────────
  { monthOffset: 4, day: 5, title: "Lương tháng trước", merchant: "Công ty TNHH Ánh Dương", amount: 30_000_000, type: "income", category: "salary" },
  { monthOffset: 4, day: 22, title: "Freelance thiết kế app", merchant: "Fintech Vimo", amount: 3_500_000, type: "income", category: "freelance" },
  { monthOffset: 4, day: 3, title: "Tiền thuê căn hộ", merchant: "Chủ nhà", amount: 8_500_000, type: "expense", category: "housing" },
  { monthOffset: 4, day: 8, title: "Đi chợ cả tháng", merchant: "Bách Hóa Xanh", amount: 2_000_000, type: "expense", category: "food" },
  { monthOffset: 4, day: 11, title: "Shopee – Đồ bếp", merchant: "Shopee", amount: 1_100_000, type: "expense", category: "shopping" },
  { monthOffset: 4, day: 14, title: "Hóa đơn điện + internet", merchant: "EVN HCMC", amount: 1_600_000, type: "expense", category: "bills" },
  { monthOffset: 4, day: 19, title: "Di chuyển", merchant: "Grab", amount: 600_000, type: "expense", category: "transport" },
  { monthOffset: 4, day: 23, title: "Cà phê + ăn ngoài", merchant: "Various", amount: 1_000_000, type: "expense", category: "food" },
  { monthOffset: 4, day: 26, title: "Concerts", merchant: "Ticketbox", amount: 500_000, type: "expense", category: "entertainment" },
  { monthOffset: 4, day: 28, title: "Pharmacy", merchant: "Pharmacity", amount: 400_000, type: "expense", category: "health" },

  // ── Five months ago ─────────────────────────────────────────────
  { monthOffset: 5, day: 5, title: "Lương tháng trước", merchant: "Công ty TNHH Ánh Dương", amount: 30_000_000, type: "income", category: "salary" },
  { monthOffset: 5, day: 25, title: "Freelance bài viết", merchant: "Tạp chí Sống", amount: 1_500_000, type: "income", category: "freelance" },
  { monthOffset: 5, day: 3, title: "Tiền thuê căn hộ", merchant: "Chủ nhà", amount: 8_500_000, type: "expense", category: "housing" },
  { monthOffset: 5, day: 7, title: "Đi chợ cả tháng", merchant: "Co.opmart", amount: 1_900_000, type: "expense", category: "food" },
  { monthOffset: 5, day: 10, title: "Mua sắm online", merchant: "Tiki", amount: 900_000, type: "expense", category: "shopping" },
  { monthOffset: 5, day: 13, title: "Hóa đơn điện + nước", merchant: "EVN HCMC", amount: 1_400_000, type: "expense", category: "bills" },
  { monthOffset: 5, day: 18, title: "Di chuyển", merchant: "Be", amount: 500_000, type: "expense", category: "transport" },
  { monthOffset: 5, day: 24, title: "Xem phim", merchant: "Galaxy Cinema", amount: 400_000, type: "expense", category: "entertainment" },
  { monthOffset: 5, day: 27, title: "Khám răng", merchant: "Nha Khoa An Nhiên", amount: 300_000, type: "expense", category: "health" },
];

export const SEED_TRANSACTIONS_MAPPED: Transaction[] = SEED_TRANSACTIONS.map(
  (transaction, index) => ({
    id: `txn-${transaction.monthOffset}-${index}`,
    title: transaction.title,
    merchant: transaction.merchant,
    amount: transaction.amount,
    type: transaction.type,
    category: transaction.category,
    date: dateFor(transaction.monthOffset, transaction.day),
    note: transaction.note,
  }),
);

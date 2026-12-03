export interface CoachIntent {
  id: string;
  keywords: string[];
  reply: string;
  suggestions: string[];
}

export const COACH_STARTERS: string[] = [
  "Tháng này tôi chi tiêu thế nào?",
  "Làm sao để tiết kiệm 30% thu nhập?",
  "Tôi có nên mua iPhone 16 Pro Max?",
  "Mục tiêu du lịch Nhật Bản của tôi ổn không?",
  "Phân bổ thu nhập thế nào là hợp lý?",
];

export const COACH_GREETING_NAME = "FinPilot Coach";

export const COACH_INTENTS: CoachIntent[] = [
  {
    id: "greeting",
    keywords: ["xin chào", "chào", "hello", "hi ", "hey"],
    reply:
      "Chào {name} 👋 Mình là FinPilot Coach, trợ lý tài chính cá nhân của bạn.\n\nTóm tắt nhanh tháng này:\n• Số dư: {balance}\n• Thu nhập: {monthlyIncome}\n• Chi tiêu: {monthlyExpense}\n• Tiết kiệm: {monthlyNet} ({savingsRate})\n\nBạn muốn mình phân tích khoản chi nào trước?",
    suggestions: [
      "Chi tiêu tháng này có gì bất thường?",
      "Tôi đang tiến độ mục tiêu thế nào?",
      "Gợi ý cách phân bổ thu nhập",
    ],
  },
  {
    id: "purchase",
    keywords: ["có nên mua", "nên mua", "mua iphone", "mua macbook", "mua điện thoại", "mua laptop", "sắm", "mua gì"],
    reply:
      "Trước khi chốt một món đồ, mình luôn chạy 3 bước trong Purchase Coach:\n\n1. **Khả năng chi trả** – Sau khi mua, số dư còn lại phải giữ được quỹ an toàn {bufMonths} tháng chi phí, tương đương khoảng {safetyBuffer}.\n2. **Tác động mục tiêu** – Mỗi đồng chi cho món đồ là một đồng không đi vào mục tiêu. Hiện tại mục tiêu gần nhất của bạn còn thiếu {goalRemaining}.\n3. **Thời điểm** – Nếu chưa đủ an toàn, chờ thêm 1–2 tháng thường rẻ hơn rất nhiều so với việc phải vay hoặc rút quỹ khẩn cấp.\n\nBạn hãy mở **Purchase Coach** và nhập món đồ cùng giá, mình sẽ đưa ra kết luận BUY / WAIT / AVOID kèm con số cụ thể.",
    suggestions: [
      "Tôi có nên mua iPhone 16 Pro Max?",
      "Quỹ an toàn của tôi nên là bao nhiêu?",
      "Mở Purchase Coach giúp tôi",
    ],
  },
  {
    id: "spending",
    keywords: ["chi tiêu", "chi nhiều", "tiêu nhiều", "ăn uống", "mua sắm", "bất thường", "ngân sách tháng"],
    reply:
      "Tháng này bạn đã chi **{monthlyExpense}**, tương đương {expenseRatio} thu nhập.\n\nDanh mục lớn nhất là **{topCategory}** với {topCategoryAmount} ({topCategoryShare} tổng chi tiêu).\n\nĐiểm mình chú ý:\n• Tỷ lệ tiết kiệm hiện tại là {savingsRate}, {savingsComment}\n• Chi tiêu cố định (nhà ở, hóa đơn) nên giữ dưới 50% thu nhập\n• Bạn còn khoảng **{safeToSpend}** có thể chi tiêu an toàn đến cuối tháng\n\nGợi ý: giảm 15% chi tiêu không thiết yếu trong 2 tháng sẽ tăng quỹ dự phòng thêm khoảng {savingSuggestion}.",
    suggestions: [
      "Làm sao giảm chi tiêu ăn uống?",
      "Tỷ lệ tiết kiệm của tôi ổn chưa?",
      "Tôi nên đặt hạn mức cho danh mục nào?",
    ],
  },
  {
    id: "savings",
    keywords: ["tiết kiệm", "để dành", "tỷ lệ tiết kiệm", "quỹ an toàn", "khẩn cấp"],
    reply:
      "Mục tiêu tiết kiệm của bạn là **{savingsTarget}** thu nhập, hiện tại đạt **{savingsRate}**.\n\n• Thu nhập tháng: {monthlyIncome}\n• Chi tiêu tháng: {monthlyExpense}\n• Còn lại: {monthlyNet}\n\nQuỹ an toàn khuyến nghị là {bufMonths} tháng chi phí, khoảng **{safetyBuffer}**. Số dư hiện tại {balance} {bufferStatus}.\n\nBa việc nên làm ngay:\n1. Trích {monthlyNet} sang tài khoản tiết kiệm ngay khi nhận lương.\n2. Giữ quỹ khẩn cấp tách riêng, không dùng cho mua sắm.\n3. Tự động góp {goalMonthly} mỗi tháng cho mục tiêu ưu tiên nhất.\n\nĐều đặn quan trọng hơn số tiền lớn.",
    suggestions: [
      "Tôi nên góp bao nhiêu cho mục tiêu?",
      "Quỹ khẩn cấp nên để ở đâu?",
      "Tôi có nên đầu tư phần tiết kiệm?",
    ],
  },
  {
    id: "goals",
    keywords: ["mục tiêu", "quỹ", "du lịch", "nhật bản", "macbook", "đặt cọc", "ielts", "tiến độ"],
    reply:
      "Mục tiêu gần nhất của bạn là **{goalName}**: đã tích luỹ {goalSaved}/{goalTarget} ({goalProgress}), còn thiếu {goalRemaining} và {goalMonths} tháng nữa tới hạn.\n\nVới mức góp hiện tại {goalMonthly}/tháng, bạn {goalOutlook}.\n\nMẹo tăng tốc:\n• Tăng mức góp thêm 20% – mục tiêu về đích sớm hơn khoảng 1–2 tháng\n• Dùng tiền thưởng/freelance để góp bổ sung thay vì chi tiêu\n• Khi đạt 50% và 75%, đánh dấu cột mốc để giữ động lực\n\nBạn có muốn mình mô phỏng tác động của một lần mua sắm lên tiến độ này không?",
    suggestions: [
      "Tôi có nên mua iPhone 16 Pro Max?",
      "Tăng mức góp mục tiêu thêm bao nhiêu?",
      "Mục tiêu nào nên ưu tiên trước?",
    ],
  },
  {
    id: "allocation",
    keywords: ["phân bổ", "50/30/20", "chia thu nhập", "hợp lý", "ngân sách"],
    reply:
      "Với thu nhập trung bình khoảng {monthlyIncome}/tháng, mình gợi ý phân bổ linh hoạt theo mô hình 50 – 30 – 20:\n\n• **50% – Nhu cầu thiết yếu:** {needBudget} (nhà ở, ăn uống, hóa đơn, di chuyển)\n• **30% – Mong muốn:** {wantBudget} (mua sắm, giải trí, du lịch)\n• **20% – Tương lai:** {futureBudget} (tiết kiệm, quỹ khẩn cấp, đầu tư)\n\nHiện tại bạn đang tiết kiệm {savingsRate} – {savingsComment}\n\nMình khuyên ưu tiên lấp đầy quỹ khẩn cấp trước, sau đó tăng dần tỷ lệ đầu tư. Đừng cắt hết phần \"mong muốn\" vì kế hoạch quá khắt khe thường không bền.",
    suggestions: [
      "Chi tiêu cố định của tôi có cao quá không?",
      "Tôi nên tăng tỷ lệ tiết kiệm thế nào?",
      "Mục tiêu nào nên ưu tiên trước?",
    ],
  },
  {
    id: "income",
    keywords: ["tăng thu nhập", "lương", "freelance", "thu nhập thêm", "kiếm thêm"],
    reply:
      "Thu nhập tháng này của bạn là **{monthlyIncome}**, trong đó phần freelance đóng góp đáng kể. Đây là điểm mạnh vì bạn có nhiều nguồn thu.\n\nĐể tăng thu nhập bền vững:\n1. Chuẩn hoá portfolio và bảng giá freelance – tăng 10–15% cho khách hàng mới.\n2. Giữ 1–2 khách hàng retainer thay vì dự án lẻ để dòng tiền ổn định.\n3. Dành 5% thu nhập cho kỹ năng (khóa học, chứng chỉ) – ví dụ mục tiêu IELTS của bạn.\n\nQuan trọng: khi thu nhập tăng, hãy nâng mức tiết kiệm trước khi nâng mức chi tiêu. Bạn hiện còn {safeToSpend} an toàn cho đến cuối tháng.",
    suggestions: [
      "Tôi nên đầu tư vào kỹ năng gì?",
      "Phân bổ thu nhập thế nào là hợp lý?",
      "Tôi đang tiến độ mục tiêu thế nào?",
    ],
  },
];

export const COACH_FALLBACK = {
  reply:
    "Mình chưa chắc đã hiểu đúng câu hỏi, nhưng đây là bức tranh tài chính hiện tại của bạn:\n\n• Số dư: {balance}\n• Thu nhập tháng: {monthlyIncome}\n• Chi tiêu tháng: {monthlyExpense}\n• Tiết kiệm: {monthlyNet} ({savingsRate})\n• Có thể chi tiêu an toàn: {safeToSpend}\n\nBạn có thể hỏi mình về chi tiêu, tiết kiệm, mục tiêu hoặc một món đồ cụ thể trước khi mua. Mình sẽ trả lời dựa trên dữ liệu của bạn.",
  suggestions: [
    "Chi tiêu tháng này có gì bất thường?",
    "Làm sao để tiết kiệm 30% thu nhập?",
    "Tôi có nên mua iPhone 16 Pro Max?",
  ],
};

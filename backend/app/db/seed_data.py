"""Reference data and the Vietnamese demo persona.

Mirrors ``mocks/categories.ts``, ``mocks/products.ts``, ``mocks/goals.ts`` and
``mocks/transactions.ts`` on the frontend so mock mode and API mode show the
same numbers.
"""

from __future__ import annotations

import datetime as dt

DEFAULT_SETTINGS: dict[str, object] = {
    "currency": "VND",
    "locale": "vi-VN",
    "safetyBufferMonths": 3,
    "savingsTargetPercent": 30,
    "notifyBudgetAlerts": True,
    "notifyWeeklyDigest": True,
    "notifyGoalMilestones": False,
    "hiddenBalance": False,
}

SEED_BALANCE = 84_500_000
SEED_PROFILE = {
    "name": "Nguyễn Minh Anh",
    "phone": "0901 234 567",
    "city": "TP. Hồ Chí Minh",
    "job_title": "Product Designer",
    "monthly_income": 32_000_000,
    "plan": "Plus",
    "settings": dict(DEFAULT_SETTINGS),
}

CATEGORIES = [
    ("salary", "Lương", "#2563eb", "Briefcase", "income"),
    ("freelance", "Freelance", "#0ea5e9", "Laptop", "income"),
    ("investment", "Đầu tư", "#14b8a6", "TrendingUp", "income"),
    ("food", "Ăn uống", "#f59e0b", "UtensilsCrossed", "expense"),
    ("shopping", "Mua sắm", "#ec4899", "ShoppingBag", "expense"),
    ("transport", "Di chuyển", "#8b5cf6", "Car", "expense"),
    ("bills", "Hóa đơn", "#64748b", "ReceiptText", "expense"),
    ("entertainment", "Giải trí", "#f97316", "Clapperboard", "expense"),
    ("health", "Sức khỏe", "#10b981", "HeartPulse", "expense"),
    ("education", "Giáo dục", "#6366f1", "GraduationCap", "expense"),
    ("housing", "Nhà ở", "#0f766e", "Home", "expense"),
    ("other", "Khác", "#94a3b8", "CircleEllipsis", "expense"),
]

PRODUCTS = [
    {
        "id": "prod-iphone-16-pro",
        "name": "iPhone 16 Pro Max 256GB",
        "brand": "Apple",
        "category": "electronics",
        "category_label": "Điện thoại",
        "price": 34_990_000,
        "emoji": "📱",
        "description": "Chip A18 Pro, camera 48MP, màn hình 6.9 inch ProMotion.",
        "intent": "want",
        "lifespan_months": 42,
    },
    {
        "id": "prod-macbook-air-m3",
        "name": 'MacBook Air 13" M3 256GB',
        "brand": "Apple",
        "category": "electronics",
        "category_label": "Laptop",
        "price": 27_990_000,
        "emoji": "💻",
        "description": "Mỏng nhẹ, pin 18 giờ, phù hợp công việc thiết kế và di chuyển.",
        "intent": "want",
        "lifespan_months": 60,
    },
    {
        "id": "prod-sony-xm5",
        "name": "Tai nghe Sony WH-1000XM5",
        "brand": "Sony",
        "category": "audio",
        "category_label": "Tai nghe",
        "price": 6_990_000,
        "emoji": "🎧",
        "description": "Chống ồn chủ động hàng đầu, pin 30 giờ, đàm thoại rõ.",
        "intent": "want",
        "lifespan_months": 36,
    },
    {
        "id": "prod-apple-watch-10",
        "name": "Apple Watch Series 10 GPS 46mm",
        "brand": "Apple",
        "category": "electronics",
        "category_label": "Đồng hồ thông minh",
        "price": 10_990_000,
        "emoji": "⌚",
        "description": "Theo dõi sức khỏe, màn hình lớn hơn, sạc nhanh.",
        "intent": "want",
        "lifespan_months": 36,
    },
    {
        "id": "prod-air-purifier",
        "name": "Máy lọc không khí Xiaomi 4 Lite",
        "brand": "Xiaomi",
        "category": "home",
        "category_label": "Gia dụng",
        "price": 3_990_000,
        "emoji": "🌬️",
        "description": "Lọc bụi mịn PM2.5 cho phòng 48m², vận hành êm.",
        "intent": "need",
        "lifespan_months": 60,
    },
    {
        "id": "prod-airfryer",
        "name": "Nồi chiên không dầu Philips 6.2L",
        "brand": "Philips",
        "category": "home",
        "category_label": "Gia dụng",
        "price": 2_690_000,
        "emoji": "🍳",
        "description": "Dung tích lớn cho gia đình 4 người, công nghệ Rapid Air.",
        "intent": "need",
        "lifespan_months": 48,
    },
    {
        "id": "prod-bike",
        "name": "Xe đạp thể thao Trek FX 2",
        "brand": "Trek",
        "category": "fitness",
        "category_label": "Thể thao",
        "price": 12_500_000,
        "emoji": "🚲",
        "description": "Khung nhôm nhẹ, 18 tốc độ, đi làm và tập luyện.",
        "intent": "want",
        "lifespan_months": 72,
    },
    {
        "id": "prod-ielts-course",
        "name": "Khóa học IELTS 7.5",
        "brand": "IELTS Fighter",
        "category": "education",
        "category_label": "Giáo dục",
        "price": 8_900_000,
        "emoji": "🎓",
        "description": "36 buổi học 1:1, cam kết đầu ra 7.5, bao gồm tài liệu.",
        "intent": "need",
        "lifespan_months": 12,
    },
    {
        "id": "prod-bag",
        "name": "Túi xách da Charles & Keith",
        "brand": "Charles & Keith",
        "category": "fashion",
        "category_label": "Thời trang",
        "price": 2_490_000,
        "emoji": "👜",
        "description": "Túi da tổng hợp, phù hợp đi làm và dự tiệc.",
        "intent": "want",
        "lifespan_months": 24,
    },
    {
        "id": "prod-camera",
        "name": "Máy ảnh Fujifilm X-S20",
        "brand": "Fujifilm",
        "category": "electronics",
        "category_label": "Máy ảnh",
        "price": 31_900_000,
        "emoji": "📷",
        "description": "Cảm biến APS-C 26MP, chống rung IBIS, quay 6K.",
        "intent": "want",
        "lifespan_months": 60,
    },
    {
        "id": "prod-desk",
        "name": "Bàn làm việc nâng hạ Ergogear",
        "brand": "Ergogear",
        "category": "home",
        "category_label": "Nội thất",
        "price": 5_490_000,
        "emoji": "🪑",
        "description": "Khung thép chắc chắn, nâng hạ điện, mặt bàn 140cm.",
        "intent": "need",
        "lifespan_months": 84,
    },
]

SCAN_KEYWORDS = {
    "prod-iphone-16-pro": ["iphone", "16 pro", "apple"],
    "prod-macbook-air-m3": ["macbook", "air", "laptop", "apple"],
    "prod-sony-xm5": ["sony", "wh-1000", "tai nghe", "headphone"],
    "prod-apple-watch-10": ["watch", "đồng hồ", "series 10"],
    "prod-air-purifier": ["lọc không khí", "xiaomi", "purifier"],
    "prod-airfryer": ["nồi chiên", "philips", "airfryer"],
    "prod-bike": ["xe đạp", "trek", "bike"],
    "prod-ielts-course": ["ielts", "khóa học", "course"],
    "prod-bag": ["túi", "bag", "charles"],
    "prod-camera": ["máy ảnh", "fujifilm", "camera"],
    "prod-desk": ["bàn", "desk", "ergogear"],
}

DEMO_GOALS = [
    {
        "name": "Quỹ khẩn cấp",
        "target_amount": 120_000_000,
        "saved_amount": 78_500_000,
        "deadline_months": 10,
        "category": "An toàn",
        "monthly_contribution": 2_500_000,
        "color": "blue",
        "icon": "ShieldCheck",
        "note": "Mục tiêu 6 tháng chi phí sinh hoạt",
    },
    {
        "name": "Du lịch Nhật Bản",
        "target_amount": 60_000_000,
        "saved_amount": 32_400_000,
        "deadline_months": 8,
        "category": "Du lịch",
        "monthly_contribution": 1_800_000,
        "color": "teal",
        "icon": "Plane",
        "note": "Tokyo – Kyoto – Osaka, 10 ngày",
    },
    {
        "name": "MacBook Pro 14 inch",
        "target_amount": 45_000_000,
        "saved_amount": 18_200_000,
        "deadline_months": 5,
        "category": "Thiết bị",
        "monthly_contribution": 1_500_000,
        "color": "violet",
        "icon": "Laptop",
        "note": "Nâng cấp máy phục vụ công việc thiết kế",
    },
    {
        "name": "Đặt cọc mua xe",
        "target_amount": 200_000_000,
        "saved_amount": 45_000_000,
        "deadline_months": 18,
        "category": "Phương tiện",
        "monthly_contribution": 2_000_000,
        "color": "amber",
        "icon": "Car",
        "note": "Xe hybrid tầm 700 – 800 triệu",
    },
    {
        "name": "Khóa học IELTS 7.5",
        "target_amount": 18_000_000,
        "saved_amount": 12_600_000,
        "deadline_months": 2,
        "category": "Học tập",
        "monthly_contribution": 1_000_000,
        "color": "emerald",
        "icon": "GraduationCap",
        "note": "Đăng ký khóa tháng tới",
    },
]

# (month_offset, day, title, merchant, amount, type, category, note)
DEMO_TRANSACTIONS = [
    (0, 5, "Lương tháng này", "Công ty TNHH Ánh Dương", 32_000_000, "income", "salary", "Chuyển khoản lương"),
    (0, 12, "Freelance thiết kế UI", "Startup Lumi", 6_500_000, "income", "freelance", "Dự án landing page"),
    (0, 3, "Tiền thuê căn hộ", "Chủ nhà", 8_500_000, "expense", "housing", "Căn hộ Q.7"),
    (0, 6, "Bách Hóa Xanh", "Bách Hóa Xanh", 1_245_000, "expense", "food", "Đi chợ tuần 1"),
    (0, 7, "Grab đi làm", "Grab", 320_000, "expense", "transport", None),
    (0, 8, "Highlands Coffee", "Highlands Coffee", 145_000, "expense", "food", "Cà phê với team"),
    (0, 9, "Shopee – Áo khoác", "Shopee", 890_000, "expense", "shopping", None),
    (0, 10, "Hóa đơn điện EVN", "EVN HCMC", 1_180_000, "expense", "bills", None),
    (0, 10, "Vinaphone trả sau", "Vinaphone", 250_000, "expense", "bills", None),
    (0, 11, "CGV Cinemas", "CGV", 380_000, "expense", "entertainment", "Phim cuối tuần"),
    (0, 13, "Nhà thuốc Long Châu", "Long Châu", 465_000, "expense", "health", None),
    (0, 14, "Uniqlo – Quần áo công sở", "Uniqlo", 1_290_000, "expense", "shopping", None),
    (0, 15, "Gogi House", "Gogi House", 780_000, "expense", "food", "Ăn tối cùng bạn"),
    (0, 16, "Học phí IELTS", "IELTS Fighter", 2_500_000, "expense", "education", None),
    (0, 17, "Xăng xe", "Petrolimex", 300_000, "expense", "transport", None),
    (0, 18, "Netflix", "Netflix", 260_000, "expense", "entertainment", None),
    (0, 19, "Phúc Long", "Phúc Long", 95_000, "expense", "food", None),
    (0, 20, "Fahasa – Sách kỹ năng", "Fahasa", 420_000, "expense", "education", None),
    (0, 21, "Tiền nước + internet", "Viettel", 420_000, "expense", "bills", None),
    (1, 5, "Lương tháng trước", "Công ty TNHH Ánh Dương", 32_000_000, "income", "salary", None),
    (1, 18, "Freelance thiết kế logo", "Café Mộc", 4_000_000, "income", "freelance", None),
    (1, 3, "Tiền thuê căn hộ", "Chủ nhà", 8_500_000, "expense", "housing", None),
    (1, 8, "Siêu thị Co.opmart", "Co.opmart", 2_100_000, "expense", "food", None),
    (1, 11, "Lazada – Đồ gia dụng", "Lazada", 2_800_000, "expense", "shopping", None),
    (1, 12, "Hóa đơn điện + nước", "EVN HCMC", 1_600_000, "expense", "bills", None),
    (1, 15, "Grab + Be tháng này", "Grab", 800_000, "expense", "transport", None),
    (1, 20, "Ăn uống cuối tuần", "Various", 1_400_000, "expense", "food", None),
    (1, 24, "Vé xem phim + bowling", "CGV", 600_000, "expense", "entertainment", None),
    (1, 27, "Khám sức khỏe định kỳ", "Vinmec", 500_000, "expense", "health", None),
    (2, 5, "Lương tháng trước", "Công ty TNHH Ánh Dương", 32_000_000, "income", "salary", None),
    (2, 20, "Freelance banner campaign", "Agency Sao Mai", 2_000_000, "income", "freelance", None),
    (2, 3, "Tiền thuê căn hộ", "Chủ nhà", 8_500_000, "expense", "housing", None),
    (2, 7, "Đi chợ cả tháng", "Bách Hóa Xanh", 2_400_000, "expense", "food", None),
    (2, 10, "Shopee – Tai nghe", "Shopee", 1_200_000, "expense", "shopping", None),
    (2, 12, "Hóa đơn điện + internet", "EVN HCMC", 1_400_000, "expense", "bills", None),
    (2, 16, "Học phí IELTS", "IELTS Fighter", 4_000_000, "expense", "education", None),
    (2, 21, "Xăng xe + gửi xe", "Petrolimex", 600_000, "expense", "transport", None),
    (2, 25, "Xem phim", "Lotte Cinema", 400_000, "expense", "entertainment", None),
    (2, 28, "Mua thuốc", "Pharmacity", 300_000, "expense", "health", None),
    (3, 5, "Lương tháng trước", "Công ty TNHH Ánh Dương", 32_000_000, "income", "salary", None),
    (3, 14, "Freelance website", "Nha Khoa An Nhiên", 8_000_000, "income", "freelance", None),
    (3, 3, "Tiền thuê căn hộ", "Chủ nhà", 8_500_000, "expense", "housing", None),
    (3, 9, "Du lịch Đà Nẵng", "Vietnam Airlines", 6_000_000, "expense", "entertainment", "Vé + khách sạn 3 đêm"),
    (3, 12, "Ăn uống tại Đà Nẵng", "Various", 2_200_000, "expense", "food", None),
    (3, 16, "Quà lưu niệm", "Various", 1_500_000, "expense", "shopping", None),
    (3, 18, "Hóa đơn điện + nước", "EVN HCMC", 1_500_000, "expense", "bills", None),
    (3, 22, "Di chuyển trong chuyến đi", "Grab", 900_000, "expense", "transport", None),
    (4, 5, "Lương tháng trước", "Công ty TNHH Ánh Dương", 30_000_000, "income", "salary", None),
    (4, 22, "Freelance thiết kế app", "Fintech Vimo", 3_500_000, "income", "freelance", None),
    (4, 3, "Tiền thuê căn hộ", "Chủ nhà", 8_500_000, "expense", "housing", None),
    (4, 8, "Đi chợ cả tháng", "Bách Hóa Xanh", 2_000_000, "expense", "food", None),
    (4, 11, "Shopee – Đồ bếp", "Shopee", 1_100_000, "expense", "shopping", None),
    (4, 14, "Hóa đơn điện + internet", "EVN HCMC", 1_600_000, "expense", "bills", None),
    (4, 19, "Di chuyển", "Grab", 600_000, "expense", "transport", None),
    (4, 23, "Cà phê + ăn ngoài", "Various", 1_000_000, "expense", "food", None),
    (4, 26, "Concerts", "Ticketbox", 500_000, "expense", "entertainment", None),
    (4, 28, "Pharmacy", "Pharmacity", 400_000, "expense", "health", None),
    (5, 5, "Lương tháng trước", "Công ty TNHH Ánh Dương", 30_000_000, "income", "salary", None),
    (5, 25, "Freelance bài viết", "Tạp chí Sống", 1_500_000, "income", "freelance", None),
    (5, 3, "Tiền thuê căn hộ", "Chủ nhà", 8_500_000, "expense", "housing", None),
    (5, 7, "Đi chợ cả tháng", "Co.opmart", 1_900_000, "expense", "food", None),
    (5, 10, "Mua sắm online", "Tiki", 900_000, "expense", "shopping", None),
    (5, 13, "Hóa đơn điện + nước", "EVN HCMC", 1_400_000, "expense", "bills", None),
    (5, 18, "Di chuyển", "Be", 500_000, "expense", "transport", None),
    (5, 24, "Xem phim", "Galaxy Cinema", 400_000, "expense", "entertainment", None),
    (5, 27, "Khám răng", "Nha Khoa An Nhiên", 300_000, "expense", "health", None),
]


def date_for(month_offset: int, day: int, today: dt.date | None = None) -> dt.date:
    today = today or dt.date.today()
    year = today.year
    month = today.month - month_offset
    while month <= 0:
        month += 12
        year -= 1
    if month_offset == 0:
        safe_day = min(day, max(today.day, 1))
    else:
        next_month = dt.date(year + (month // 12), (month % 12) + 1, 1)
        last_day = (next_month - dt.timedelta(days=1)).day
        safe_day = min(day, last_day)
    return dt.date(year, month, safe_day)


def goal_deadline(months: int, today: dt.date | None = None) -> dt.date:
    today = today or dt.date.today()
    year = today.year
    month = today.month + months
    while month > 12:
        month -= 12
        year += 1
    return dt.date(year, month, 15)

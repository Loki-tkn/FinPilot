"""Import every model so Alembic and ``Base.metadata`` see the full schema."""

from app.models.chat import ChatMessage, ChatSession, ToolCall
from app.models.finance import Category, FinancialProfile, Goal, Transaction
from app.models.product import Product, ProductScan, PurchaseAnalysis
from app.models.user import User

__all__ = [
    "ChatMessage",
    "ChatSession",
    "ToolCall",
    "Category",
    "FinancialProfile",
    "Goal",
    "Product",
    "ProductScan",
    "PurchaseAnalysis",
    "Transaction",
    "User",
]

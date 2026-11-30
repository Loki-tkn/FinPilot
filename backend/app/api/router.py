from fastapi import APIRouter

from app.api.routes import (
    auth,
    coach,
    finance,
    goals,
    methodology,
    products,
    profile,
    purchase,
    scanner,
    transactions,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(finance.router)
api_router.include_router(transactions.router)
api_router.include_router(goals.router)
api_router.include_router(profile.router)
api_router.include_router(products.router)
api_router.include_router(scanner.router)
api_router.include_router(purchase.router)
api_router.include_router(coach.router)
api_router.include_router(methodology.router)

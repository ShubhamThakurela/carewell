import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .catalog import router as catalog_router
from .carts import router as cart_router
from .database import initialize_database
from .auth import router as auth_router
from .fulfillment import router as fulfillment_router
from .invoices import router as invoices_router
from .orders import router as orders_router
from .payments import router as payments_router
from .payments import webhook_router as razorpay_webhook_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    yield


app = FastAPI(title="Pharmacy AI API", version="0.1.0", lifespan=lifespan)

allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "PHARMACY_CORS_ORIGINS",
        "http://localhost:8081,http://127.0.0.1:8081",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["DELETE", "GET", "PATCH", "POST", "PUT"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(catalog_router)
app.include_router(auth_router)
app.include_router(cart_router)
app.include_router(fulfillment_router)
app.include_router(orders_router)
app.include_router(payments_router)
app.include_router(razorpay_webhook_router)
app.include_router(invoices_router)


@app.get("/")
def root() -> dict[str, str]:
    return {
        "service": "pharmacy-ai-api",
        "status": "ok",
        "docs": "/docs",
        "health": "/health",
    }


class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    response: str


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "pharmacy-ai-api"}


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    return ChatResponse(
        response=(
            "AI pharmacy assistant is ready. Connect a LangChain model in "
            "backend/app/ai/chain.py to answer: " + request.message
        )
    )
